;; 1:1 Steel port of: nvim/.config/nvim/lua/navigation.lua
;; Equivalence:
;; - <leader>e toggles editable file explorer (calls `explorer` module when ported in P2).
;; - Registers `focus-editor` and `select-buffer` on shared state for tree/buffer pickers.

(require-builtin rvim/api)
(require-builtin rvim/util)
(require-builtin rvim/uv)
(require "rvim/keymap")
(require "rvim/cmd")
(require "explorer")
(require "buffer_policy")
(require "state")

(keymap-set
  "n"
  "<leader>e"
  (lambda ()
    (define closed #f)
    (for-each
      (lambda (win)
        (unless closed
          (define buf (nvim_win_get_buf win))
          (when (explorer-is-buffer? buf)
            (win-call win explorer-close)
            (set! closed #t))))
      (vector->list (nvim_tabpage_list_wins 0)))
    (unless closed
      (define file (if (is-source? 0) (nvim_buf_get_name 0) ""))
      (explorer-open (state-call 'project-root) #t file)))
  (hash "silent" #t "nowait" #t "desc" "Toggle editable file explorer"))

(define (focus-editor)
  (unless (is-editor? 0)
    (define found #f)
    (for-each
      (lambda (win)
        (when (and (not found) (is-editor? win))
          (nvim_set_current_win win)
          (set! found #t)))
      (vector->list (nvim_tabpage_list_wins 0)))
    (unless found
      (cmd "botright vnew"))))

(define (select-buffer buf)
  (focus-editor)
  (nvim_set_current_buf buf))

(define (canonical-path path)
  (if (or (not path) (equal? path ""))
      ""
      (let ([real (uv-fs-realpath path)])
        (if (string? real) real (fn-call "fnamemodify" path ":p")))))

(define (open-file path)
  (define current (nvim_buf_get_name 0))
  (unless (and (not (equal? current ""))
               (equal? (canonical-path current) (canonical-path path)))
    (cmd (string-append "edit " (fn-call "fnameescape" path)))))

(state-set! 'focus-editor focus-editor)
(state-set! 'select-buffer select-buffer)
(state-set! 'open-file open-file)
