;; gr acts at once (nowait), but Neovim's built-in grr/gri/grn/gra/grt start with gr too.
;; Typed grr would then run gr and leave "r" pending, so the next key replaced a character.
;; After a nowait gr, the next key is dropped if it is one of those suffixes and comes
;; within 'timeoutlen' (the window in which Vim itself would have read it as part of gr*).
;; So grr = gr, and the buffer is never edited by a stray suffix.

(require-builtin rvim/api)
(require "rvim/schedule")
(require "state")

(provide gr-guarded)

(define *ns* (nvim_create_namespace "nopack-gr-suffix"))
(define *generation* (box 0))
(define *suffixes* (box #f))

;; One-key suffixes of the global normal-mode gr* maps (built-in defaults), read once.
(define (suffixes)
  (or (unbox *suffixes*)
      (begin
        (set-box! *suffixes*
                  (filter-map
                    (lambda (m)
                      (define lhs (hash-ref m "lhs"))
                      (and (= (string-length lhs) 3) (starts-with? lhs "gr") (substring lhs 2 3)))
                    (vector->list (nvim_get_keymap "n"))))
        (unbox *suffixes*))))

(define (disarm!)
  (set-box! *generation* (+ 1 (unbox *generation*)))
  (on-key #f *ns*))

(define (arm!)
  (disarm!)
  (define gen (unbox *generation*))
  (define keys (suffixes))
  (on-key (lambda (key typed)
            (disarm!)
            (if (member (if (equal? typed "") key typed) keys) "" #f))
          *ns*)
  (defer-fn (lambda () (when (= gen (unbox *generation*)) (disarm!))) (opt-get "timeoutlen")))

;; Wraps a gr action: run it, then swallow a gr* suffix typed right after.
(define (gr-guarded action)
  (lambda args
    (arm!)
    (apply action args)))
