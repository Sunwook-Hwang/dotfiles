;; 1:1 Steel port of: nvim/.config/nvim/lua/lsp/keymaps.lua
;; Equivalence:
;; - Buffer-local LSP keymaps installed on `on_attach`: `gr`, `gD`, `K`, `<leader>lr`,
;;   `<leader>la` (normal+visual), plus picker-backed `gR`, `gi`, `gt` via `location-picker`.
;; - Clears `bo.tagfunc` so native tag commands continue reading ctags; detaches if
;;   buffer policy disallows the buffer.

(require-builtin rvim/api)
(require "rvim/opt")
(require "rvim/keymap")
(require "rvim/lsp")
(require "rvim/schedule")
(require "buffer_policy")
(require "state")
(require "gr_suffix")

(provide lsp-on-attach)

;; vim.lsp.buf[method]
(define (lsp-buf method . args)
  (define f
    (cond
      [(equal? method "references") lsp-buf-references]
      [(equal? method "declaration") lsp-buf-declaration]
      [(equal? method "hover") lsp-buf-hover]
      [(equal? method "rename") lsp-buf-rename]
      [(equal? method "implementation") lsp-buf-implementation]
      [(equal? method "type_definition") lsp-buf-type-definition]
      [else (error (string-append "lsp-buf: unsupported method " method))]))
  (apply f args))

(define (lsp-on-attach client buf)
  (if (not (allows? buf))
      (schedule
        (lambda ()
          (when (lsp-buf-is-attached? buf (hash-ref client "id"))
            (lsp-buf-detach-client! buf (hash-ref client "id")))))
      (begin
        (bo-set buf "tagfunc" "")
        (for-each
          (lambda (pair)
            (define key (car pair))
            (define method (cdr pair))
            (keymap-set
              "n" key
              (guard
                (lambda ()
                  (define win (nvim_get_current_win))
                  (define ctx (source-context buf))
                  (define opts
                    (hash "on_list"
                          (lambda (lst)
                            (when (and (allows? buf)
                                       (source-unchanged? ctx)
                                       (= (nvim_get_current_win) win)
                                       (= (nvim_get_current_buf) buf))
                              (state-call 'location-picker method (hash-ref lst "items"))))))
                  (if (equal? method "references")
                      (lsp-buf-references #f opts)
                      (lsp-buf method opts))))
              (hash "buf" buf "desc" (string-append "Select LSP " method))))
          '(("gR" . "references") ("gi" . "implementation") ("gt" . "type_definition")))
        (for-each
          (lambda (pair)
            (keymap-set
              "n" (car pair)
              (if (equal? (car pair) "gr")
                  (gr-guarded (guard (lambda () (lsp-buf (cdr pair)))))
                  (guard (lambda () (lsp-buf (cdr pair)))))
              ;; nowait: gr is also the prefix of the built-in grr/gri/grn/gra/grt maps,
              ;; which would hold it for timeoutlen; gr-guarded drops their suffix typed after it.
              (hash "buf" buf "nowait" (equal? (car pair) "gr") "desc" (string-append "LSP: " (cdr pair)))))
          '(("gr" . "references") ("gD" . "declaration") ("K" . "hover") ("<leader>lr" . "rename")))
        (keymap-set
          '("n" "x") "<leader>la"
          (guard (lambda () (lsp-buf-code-action)))
          (hash "buf" buf "desc" "Code action")))))
