;; Steel port of: nvim/.config/nvim/lua/project_watch.lua, narrowed for big repos.
;; - Watches only what is on screen, never a whole tree: the directory of each visible source
;;   buffer, the explorer's root directory, and each project's git dir (HEAD and index only).
;;   A recursive root watch made every build write (target/, build/, .git/objects) run Steel.
;; - Filters in the uv callback, before scheduling: ignored dir names and other .git files cost
;;   no Steel work beyond the name check.
;; - Coalesces events with a 150ms debounce and emits `User NopackExternalChange` with
;;   `{files = ...}`; starts after VimEnter so opening a file does not wait on it.

(require-builtin rvim/api)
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
(define *flush-pending* (box #f))
(define *sync-pending* (box #f))

(define (ignored-name? name)
  (let loop ([xs (or (state-get 'ignored-dirs) '())])
    (cond
      [(null? xs) #f]
      [(string/match
         name
         (string-append "^" (vector-ref (string/gsub (vector-ref (string/gsub (car xs) "[%(%)%.%%%+%-%*%?%[%]%^%$]" "%%%0") 0) "%%%*" ".*") 0) "$"))
       #t]
      [else (loop (cdr xs))])))

(define (flush!)
  (set-box! *flush-pending* #f)
  (define files (unbox *created*))
  (set-box! *created* (hash))
  (nvim_exec_autocmds "User" (hash "pattern" "NopackExternalChange" "modeline" #f "data" (hash "files" files))))

(define (on-changed! dir fname events)
  (when (and fname events (hash-try-get events "rename"))
    (set-box! *created* (hash-insert (unbox *created*) (string-append dir "/" fname) #t)))
  (unless (unbox *flush-pending*)
    (set-box! *flush-pending* #t)
    (defer-fn flush! 150)))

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
            (schedule (lambda () (on-changed! dir (and (not git?) fname) events)))))))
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
     (define lines (with-handler (lambda (_e) '()) (fn-call "readfile" dot "" 1)))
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
           (want-git! top))]
        [(and (is-source? buf) (not (equal? (nvim_buf_get_name buf) "")))
         (define dir (fs-dirname (nvim_buf_get_name buf)))
         (when (= (fn-call "isdirectory" dir) 1)
           (want! dir #f)
           (want-git! dir))]))
    (vector->list (nvim_list_wins)))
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
  (unless (unbox *sync-pending*)
    (set-box! *sync-pending* #t)
    (schedule sync-watches!)))

(define (start!)
  (nvim_create_autocmd '("BufWinEnter" "WinClosed" "FileType") (hash "group" *group* "callback" queue-sync!))
  (queue-sync!))

(if (= (fn-call "has" "vim_starting") 1)
    (nvim_create_autocmd "VimEnter" (hash "group" *group* "once" #t "callback" (lambda (_args) (start!))))
    (start!))
