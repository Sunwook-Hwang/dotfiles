;; 1:1 Steel port of: nvim/.config/nvim/lua/fzf_picker.lua
;; Equivalence:
;; - Runs external `fzf` in an unlisted terminal float with optional side-by-side preview
;;   driven by `TermRequest` OSC 51 (`\x1b]51;flash-fzf:<index>`) notifications.
;; - Uses NUL-delimited `--read0`/`--print0` temp files and clears `FZF_DEFAULT_OPTS` so
;;   user shell config cannot break the picker protocol.
;; - Restores editor focus on accept, cleans up PTY/windows/temp files on close.

(require-builtin rvim/api)
(require "rvim/opt")
(require "rvim/keymap")
(require "rvim/cmd")
(require "rvim/fn")
(require "rvim/fs")
(require "rvim/filetype")
(require "rvim/notify")
(require "rvim/schedule")
(require "rvim/string")
(require "rvim/picker")
(require "buffer_policy")
(require "state")

(provide fzf-picker-open)

;; Keys typed while "Collecting files..." shows are held here and replayed into fzf's prompt once
;; its terminal starts, instead of running as normal-mode commands in the placeholder.
(define *typeahead-ns* (nvim_create_namespace "nopack-fzf-typeahead"))

;; Replay only once fzf has drawn: before that the terminal is still in cooked mode, which turns
;; Enter into Ctrl-J (fzf: move down). --sync makes that first frame come after the list loads.
;; Keys from the first Enter on wait until fzf has finished filtering the query (screen unchanged
;; for 3 polls), or Enter would accept the unfiltered first item. Capture stays on until the
;; replay is out, so keys typed meanwhile keep their order; replayed keys are fed untyped ("n"),
;; which the capture lets through.
(define (replay-typeahead! buf closed typeahead)
  (define enter (nvim_replace_termcodes "<CR>" #t #f #t))
  (define (screen) (string-join (vector->list (nvim_buf_get_lines buf 0 -1 #f)) "\n"))
  (define (live?) (and (not (unbox closed)) (nvim_buf_is_valid buf) (= (nvim_get_current_buf) buf)))
  (define (take!) (define ks (reverse (unbox typeahead))) (set-box! typeahead '()) ks)
  (define (feed! ks) (unless (null? ks) (nvim_feedkeys (apply string-append ks) "n" #f)))
  (define (finish! ks) (on-key #f *typeahead-ns*) (feed! (append ks (take!))))
  (define (poll! done? then)
    (let loop ([tries 0] [last #f] [same 0])
      (if (not (live?))
          (on-key #f *typeahead-ns*)
          (let* ([now (screen)] [same* (if (equal? now last) (+ same 1) 0)])
            (if (or (> tries 200) (done? now same*))
                (then)
                (defer-fn (lambda () (loop (+ tries 1) now same*)) 15))))))
  (poll! (lambda (now _same) (string-contains? now ">"))
         (lambda ()
           (define ks (take!))
           (define tail (let find ([l ks]) (if (or (null? l) (equal? (car l) enter)) l (find (cdr l)))))
           (if (null? tail)
               (finish! ks)
               (begin
                 (feed! (reverse (list-tail (reverse ks) (length tail))))
                 (poll! (lambda (_now same) (>= same 3)) (lambda () (finish! tail))))))))

(define (fzf-picker-open title root executable cancel)
  (define prev (state-get 'active-picker))
  (when prev ((hash-ref prev "close")))
  (define origin (nvim_get_current_win))
  (state-call 'focus-editor)
  (define target (nvim_get_current_win))
  (define closed (box #f))
  (define input (fn-call "tempname"))
  (define output (fn-call "tempname"))
  (define buf (nvim_create_buf #f #t))
  (b-set buf "nopack_picker_role" "fzf")
  (bo-set buf "bufhidden" "hide")
  (define width (max 1 (exact (floor (* (go-get "columns") 0.9)))))
  (define height (max 1 (exact (floor (* (- (go-get "lines") 4) 0.9)))))
  (define left-width (if (>= width 70) (exact (floor (/ (- width 2) 2))) width))
  (define row (max 0 (exact (floor (/ (- (go-get "lines") height 2) 2)))))
  (define col (max 0 (exact (floor (/ (- (go-get "columns") width 2) 2)))))
  (define win
    (nvim_open_win
      buf #t
      (hash "relative" "editor" "style" "minimal" "border" "rounded"
            "title" title "width" left-width "height" height "row" row "col" col)))
  (define preview-buf #f)
  (define preview-win #f)
  (when (< left-width width)
    (set! preview-buf (nvim_create_buf #f #t))
    (b-set preview-buf "nopack_picker_role" "preview")
    (bo-set preview-buf "bufhidden" "wipe")
    (set! preview-win
          (nvim_open_win
            preview-buf #f
            (hash "relative" "editor" "style" "minimal" "border" "rounded"
                  "title" "preview" "width" (- width left-width 2) "height" height
                  "row" row "col" (+ col left-width 2) "focusable" #f)))
    (wo-set preview-win "number" #t)
    (wo-set preview-win "wrap" #f))
  (define job-box (box #f))
  (define req-box (box #f))
  (define files-handle-box (box #f))
  (define gen-box (box 0))
  (define sel-box (box #f))
  (define state-box (box #f))

  (define typeahead (box '()))
  (define cancel-keys (list (nvim_replace_termcodes "<Esc>" #t #f #t) (nvim_replace_termcodes "<C-c>" #t #f #t)))

  (define (close! (accepted #f))
    (unless (unbox closed)
      (set-box! closed #t)
      (on-key #f *typeahead-ns*)
      (when (unbox files-handle-box)
        (picker/close (unbox files-handle-box))
        (set-box! files-handle-box #f))
      (when (unbox req-box)
        (nvim_del_autocmd (unbox req-box))
        (set-box! req-box #f))
      (when cancel (cancel))
      (define j (unbox job-box))
      (when (and j (> j 0))
        (fn-call "jobstop" j))
      (when (nvim_win_is_valid win)
        (when (= (nvim_get_current_win) win)
          (cmd "stopinsert"))
        (nvim_win_close win #t))
      (when (and (not (unbox job-box)) (nvim_buf_is_valid buf))
        (nvim_buf_delete buf (hash "force" #t)))
      (when (and preview-win (nvim_win_is_valid preview-win))
        (nvim_win_close preview-win #t))
      (when (and preview-buf (nvim_buf_is_valid preview-buf))
        (nvim_buf_delete preview-buf (hash "force" #t)))
      (fn-call "delete" input)
      (fn-call "delete" output)
      (define focus (if (and (equal? accepted #t) (is-editor? target)) target origin))
      (when (nvim_win_is_valid focus)
        (nvim_set_current_win focus))
      (when (equal? (state-get 'active-picker) (unbox state-box))
        (state-set! 'active-picker #f))))

  (nvim_create_autocmd
    "WinClosed"
    (hash "pattern" (if preview-win
                        (list (number->string win) (number->string preview-win))
                        (number->string win))
          "once" #t
          "callback" (lambda (_args) (close!))))

  (nvim_buf_set_lines buf 0 -1 #f '("Collecting files..."))
  (bo-set buf "modified" #f)
  (bo-set buf "modifiable" #f)
  (keymap-set "n" "<Esc>" (lambda () (close!)) (hash "buf" buf "silent" #t))
  (keymap-set "n" "<C-c>" (lambda () (close!)) (hash "buf" buf "silent" #t))
  (on-key (lambda (_key typed)
            (if (or (equal? typed "") (member typed cancel-keys))
                #f
                (begin (set-box! typeahead (cons typed (unbox typeahead))) "")))
          *typeahead-ns*)

  (define (set-files! files (_root #f))
    (unless (unbox closed)
      (if (null? files)
          (begin
            (close!)
            (notify (string-append "No results: " title)))
          (let* ([labels (picker/strip-prefix files root)]
                 [file-count (length files)]
                 [lookup
                  (let loop ([ls labels] [fs files] [acc (hash)])
                    (if (or (null? ls) (null? fs))
                        acc
                        (loop (cdr ls) (cdr fs) (hash-insert acc (car ls) (car fs)))))]
                 [files-handle (picker/new)])
            (set-box! files-handle-box files-handle)
            (picker/set-items! files-handle files)
            (picker/query files-handle "" 0)
            (with-handler
              (lambda (err)
                (close!)
                (notify (string-append "Could not prepare fzf input: " (error-text err)) (log-level 'error)))
              (fs-write-file input (string-append (string-join labels "\x00;") "\x00;"))
              (nvim_set_current_win win)
              (when preview-buf
                (set-box! req-box
                          (nvim_create_autocmd
                            "TermRequest"
                            (hash "buf" buf
                                  "callback"
                                  (lambda (ev)
                                    (define seq (hash-ref (hash-ref ev "data") "sequence"))
                                    (define parsed (picker/parse-osc51 seq))
                                    (when parsed
                                      (define idx (+ parsed 1))
                                      (unless (or (unbox closed) (equal? idx (unbox sel-box)))
                                        (set-box! sel-box idx)
                                        (set-box! gen-box (+ (unbox gen-box) 1))
                                        (if (or (< idx 1) (> idx file-count))
                                            (begin
                                              (bo-set preview-buf "syntax" "")
                                              (bo-set preview-buf "modifiable" #t)
                                              (nvim_buf_set_lines preview-buf 0 -1 #f '("No matches"))
                                              (bo-set preview-buf "modifiable" #f))
                                            (let ([ver (unbox gen-box)]
                                                  [filename (picker/get files-handle idx)])
                                              (state-call
                                                'read-preview
                                                filename 1 height
                                                (lambda () (and (not (unbox closed))
                                                                (= (unbox gen-box) ver)
                                                                (nvim_buf_is_valid preview-buf)))
                                                (lambda (lines)
                                                  (bo-set preview-buf "modifiable" #t)
                                                  (nvim_buf_set_lines preview-buf 0 -1 #f (or lines '("No text preview")))
                                                  (bo-set preview-buf "modifiable" #f)
                                                  (define syn
                                                    (if lines
                                                        (or (filetype-match
                                                              (hash "filename" filename "buf" preview-buf))
                                                            "")
                                                        ""))
                                                  (unless (equal? (bo-get preview-buf "syntax") syn)
                                                    (bo-set preview-buf "syntax" syn)))
                                                65536))))))))))
              (define base-cmd
                (list "sh" "-c" "input=$1 output=$2; shift 2; exec \"$@\" < \"$input\" > \"$output\""
                      "flash-fzf" input output executable
                      "--read0" "--print0" "--no-multi" "--layout=reverse" "--bind=change:first" "--sync"))
              (define full-cmd
                (if preview-buf
                    (append base-cmd
                            (list "--preview-window=0"
                                  "--preview" "printf '\\033]51;flash-fzf:%s\\007' {n} > /dev/tty"
                                  "--bind" "zero:preview(printf '\\033]51;flash-fzf:-1\\007' > /dev/tty)"))
                    base-cmd))
              (define j
                (fn-call
                  "jobstart"
                  full-cmd
                  (hash "term" #t
                        "cwd" root
                        "env" (hash "FZF_DEFAULT_OPTS" "" "FZF_DEFAULT_OPTS_FILE" "" "SHELL" "sh")
                        "on_exit"
                        (lambda (_id code _ev)
                          (schedule
                            (lambda ()
                              (set-box! job-box #f)
                              (if (unbox closed)
                                  (when (nvim_buf_is_valid buf)
                                    (nvim_buf_delete buf (hash "force" #t)))
                                  (let* ([raw (with-handler (lambda (_e) "") (fs-read-file output))]
                                         [trimmed (vector-ref (string/gsub raw "%z$" "") 0)]
                                         [filename (and (= code 0) (hash-try-get lookup trimmed))])
                                    (close! (not (not filename)))
                                    (cond
                                      [filename
                                       (unless (is-editor? target) (state-call 'focus-editor))
                                       (cmd (string-append "edit " (fn-call "fnameescape" filename)))]
                                      [(and (not (= code 0)) (not (= code 1)) (not (= code 130)))
                                       (notify (string-append "fzf exited with code " (number->string code))
                                               (log-level 'error))])))))))))
              (if (<= j 0)
                  (begin
                    (set-box! job-box #f)
                    (close!)
                    (notify "Could not start fzf" (log-level 'error)))
                  (begin
                    (set-box! job-box j)
                    (cmd "startinsert")
                    (replay-typeahead! buf closed typeahead))))))))

  (define st (hash "closed" closed "close" close! "set_files" set-files!))
  (set-box! state-box st)
  (state-set! 'active-picker st)
  st)
