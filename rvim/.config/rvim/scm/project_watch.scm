;; Steel port of: nvim/.config/nvim/lua/project_watch.lua, narrowed for big repos.
;; - Watches only what is open, never a whole tree, one handle per directory: the directory of
;;   each loaded source buffer, the explorer's root and expanded directories (up to 64 per
;;   explorer, none under an ignored dir), and each visible project's git dir (HEAD and index).
;;   A recursive root watch made every build write (target/, build/, .git/objects) run Steel.
;; - Filters in the uv callback, before scheduling: ignored dir names and other .git files cost
;;   no Steel work beyond the name check.
;; - Coalesces events with a 150ms debounce and emits `User NopackExternalChange` with
;;   `{files = renamed paths, changed = every changed path, git = HEAD or index changed}`;
;;   starts after VimEnter so opening a file does not wait on it.
;; - Without native file watching (rvim before 0.13), an outside write to a loaded buffer's file
;;   runs a debounced (100ms) `:checktime <buf>` when `autoread` applies. This was file_watch.scm,
;;   which kept a second handle on the same directories.

(require-builtin rvim/api)
(require "rvim/opt")
(require "rvim/cmd")
(require "rvim/fn")
(require "rvim/fs")
(require-builtin rvim/uv)
(require "rvim/schedule")
(require "rvim/string")
(require "buffer_policy")
(require "explorer")
(require "state")

(define *watches* (box (hash)))
(define *created* (box (hash)))
(define *changed* (box (hash)))
(define *git-changed* (box #f))
(define *max-expanded* 64)
(define *flush-pending* (box #f))
(define *sync-pending* (box #f))
(define *started* (box #f))
(define *checktime?* (= (fn-call "has" "nvim-0.13") 0))
(define *buffer-files* (box (hash)))   ; real dir -> (hash buf -> file name)
(define *buffer-dirs* (box (hash)))    ; buf -> real dir
(define *checktime-pending* (box (hash)))

(define (real-dir dir)
  (define real (uv-fs-realpath dir))
  (if (string? real) real dir))

(define (ignored-name? name)
  (let loop ([xs (or (state-get 'ignored-dirs) '())])
    (cond
      [(null? xs) #f]
      [(string/match
         name
         (string-append "^" (vector-ref (string/gsub (vector-ref (string/gsub (car xs) "[%(%)%.%%%+%-%*%?%[%]%^%$]" "%%%0") 0) "%%%*" ".*") 0) "$"))
       #t]
      [else (loop (cdr xs))])))

(define (ignored-path? rel)
  (let loop ([parts (vector->list (string/gmatch rel "[^/]+"))])
    (and (not (null? parts)) (or (ignored-name? (car parts)) (loop (cdr parts))))))

(define (flush!)
  (set-box! *flush-pending* #f)
  (define data (hash "files" (unbox *created*) "changed" (unbox *changed*) "git" (unbox *git-changed*)))
  (set-box! *created* (hash))
  (set-box! *changed* (hash))
  (set-box! *git-changed* #f)
  (nvim_exec_autocmds "User" (hash "pattern" "NopackExternalChange" "modeline" #f "data" data)))

(define (on-changed! dir git? fname events)
  (define path (and fname (string-append dir "/" fname)))
  (cond
    [git? (set-box! *git-changed* #t)]
    [path (set-box! *changed* (hash-insert (unbox *changed*) path #t))])
  (when (and path (not git?) events (hash-try-get events "rename"))
    (set-box! *created* (hash-insert (unbox *created*) path #t)))
  (unless (unbox *flush-pending*)
    (set-box! *flush-pending* #t)
    (defer-fn flush! 150)))

;; ========== checktime for loaded buffers (was file_watch.scm) ==========

(define (detach! buf)
  (define dir (hash-try-get (unbox *buffer-dirs*) buf))
  (when dir
    (set-box! *buffer-dirs* (hash-remove (unbox *buffer-dirs*) buf))
    (define files (hash-remove (or (hash-try-get (unbox *buffer-files*) dir) (hash)) buf))
    (set-box! *buffer-files*
              (if (= (hash-length files) 0)
                  (hash-remove (unbox *buffer-files*) dir)
                  (hash-insert (unbox *buffer-files*) dir files)))))

(define (attach! buf)
  (define raw (nvim_buf_get_name buf))
  (detach! buf)
  (unless (or (not (is-source? buf)) (equal? raw "") (string/match raw "^%a[%w+.-]*://"))
    (define real (uv-fs-realpath raw))
    (define path (if (string? real) real raw))
    (define dir (real-dir (fs-dirname path)))
    (set-box! *buffer-dirs* (hash-insert (unbox *buffer-dirs*) buf dir))
    (set-box! *buffer-files*
              (hash-insert (unbox *buffer-files*) dir
                           (hash-insert (or (hash-try-get (unbox *buffer-files*) dir) (hash))
                                        buf (fs-basename path))))))

(define (checktime-files! dir fname)
  (define files (or (hash-try-get (unbox *buffer-files*) dir) (hash)))
  (for-each
    (lambda (buf)
      (define name (hash-ref files buf))
      (when (and (or (not fname) (equal? fname name))
                 (not (hash-contains? (unbox *checktime-pending*) buf)))
        (set-box! *checktime-pending* (hash-insert (unbox *checktime-pending*) buf #t))
        (defer-fn
          (lambda ()
            (set-box! *checktime-pending* (hash-remove (unbox *checktime-pending*) buf))
            (when (and (equal? (hash-try-get (or (hash-try-get (unbox *buffer-files*) dir) (hash)) buf) name)
                       (nvim_buf_is_loaded buf)
                       (not (bo-get buf "modified")))
              (define ar (bo-get buf "autoread"))
              (when (or ar (and (equal? ar 'unset) (go-get "autoread")))
                (cmd (string-append "checktime " (number->string buf))))))
          100)))
    (hash-keys->list files)))

(define (start-watch! dir git?)
  (define handle (uv-new-fs-event))
  (unless (or (not handle) (list? handle))
    (define started
      (uv-fs-event-start
        handle dir (hash)
        (lambda (err filename events)
          (define fname (and (string? filename) filename))
          (when (and (not (string? err))
                     (if git?
                         (or (equal? fname "HEAD") (equal? fname "index"))
                         (not (and fname (ignored-name? fname)))))
            (schedule (lambda ()
                        (unless git? (checktime-files! dir fname))
                        (on-changed! dir git? fname events)))))))
    (if (list? started)
        (unless (uv-is-closing handle) (uv-close handle))
        (set-box! *watches* (hash-insert (unbox *watches*) dir handle)))))

(define (git-dir root)
  (define dot (string-append root "/.git"))
  (define info (uv-fs-stat dot))
  (cond
    [(not (hash? info)) #f]
    [(equal? (hash-try-get info "type") "directory") dot]
    [else
     (define lines (with-handler (lambda (_e) '()) (vector->list (fn-call "readfile" dot "" 1))))
     (define gd (and (not (null? lines)) (string/match (car lines) "^gitdir: (.+)$")))
     (and gd (if (string/match gd "^/") gd (string-append root "/" gd)))]))

(define (sync-watches!)
  (set-box! *sync-pending* #f)
  (define wanted (box (hash)))
  (define (want! dir git?) (when dir (set-box! wanted (hash-insert (unbox wanted) dir git?))))
  (define (want-git! dir)
    (define root (state-call 'find-git-root dir))
    (when root (want! (git-dir root) #t)))
  (for-each
    (lambda (win)
      (define buf (nvim_win_get_buf win))
      (cond
        [(explorer-is-buffer? buf)
         (define top (explorer-root buf))
         (unless (equal? top "")
           (want! top #f)
           (want-git! top)
           (define prefix (string-length top))
           (let loop ([dirs (explorer-expanded-dirs buf)] [n 0])
             (unless (or (null? dirs) (>= n *max-expanded*))
               (define d (car dirs))
               (define rel (if (> (string-length d) prefix) (substring d (+ prefix 1) (string-length d)) ""))
               (if (ignored-path? rel)
                   (loop (cdr dirs) n)
                   (begin (want! d #f) (loop (cdr dirs) (+ n 1)))))))]
        [(and (is-source? buf) (not (equal? (nvim_buf_get_name buf) "")))
         (define dir (fs-dirname (nvim_buf_get_name buf)))
         (when (= (fn-call "isdirectory" dir) 1)
           (want! (real-dir dir) #f)
           (want-git! dir))]))
    (vector->list (nvim_list_wins)))
  (for-each (lambda (dir) (want! dir #f)) (hash-keys->list (unbox *buffer-files*)))
  (for-each
    (lambda (dir)
      (unless (hash-contains? (unbox wanted) dir)
        (define h (hash-ref (unbox *watches*) dir))
        (unless (uv-is-closing h) (uv-close h))
        (set-box! *watches* (hash-remove (unbox *watches*) dir))))
    (hash-keys->list (unbox *watches*)))
  (for-each
    (lambda (dir)
      (unless (hash-contains? (unbox *watches*) dir)
        (start-watch! dir (hash-ref (unbox wanted) dir))))
    (hash-keys->list (unbox wanted))))

(define *group* (nvim_create_augroup "nopack-project-watch" (hash "clear" #t)))

(define (queue-sync! (_args #f))
  (unless (or (not (unbox *started*)) (unbox *sync-pending*))
    (set-box! *sync-pending* #t)
    (schedule sync-watches!)))

(when *checktime?*
  (nvim_create_autocmd
    '("BufReadPost" "BufNewFile" "BufFilePost" "BufWritePost")
    (hash "group" *group* "callback" (lambda (args) (attach! (hash-ref args "buf")) (queue-sync!) #f)))
  (nvim_create_autocmd
    '("BufUnload" "BufFilePre" "BufWipeout")
    (hash "group" *group* "callback" (lambda (args) (detach! (hash-ref args "buf")) (queue-sync!) #f)))
  ;; Loaded after startup (defer.scm), buffers already read missed BufReadPost: attach them now.
  ;; At startup no buffer is loaded yet, so this is a no-op.
  (for-each (lambda (buf) (when (nvim_buf_is_loaded buf) (attach! buf))) (vector->list (nvim_list_bufs))))

(define (start!)
  (set-box! *started* #t)
  (nvim_create_autocmd '("BufWinEnter" "WinClosed" "FileType") (hash "group" *group* "callback" queue-sync!))
  ;; Expanding or collapsing a directory redraws the explorer.
  (nvim_create_autocmd "User" (hash "group" *group* "pattern" "NopackExplorerChanged" "callback" queue-sync!))
  (queue-sync!))

(if (= (fn-call "has" "vim_starting") 1)
    (nvim_create_autocmd "VimEnter" (hash "group" *group* "once" #t "callback" (lambda (_args) (start!))))
    (start!))
