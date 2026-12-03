;; ============================================================================
;;                   ________    ___   _____ __  __
;;                  / ____/ /   /   | / ___// / / /
;;                 / /_  / /   / /| | \__ \/ /_/ /
;;                / __/ / /___/ ___ |___/ / __  /
;;               /_/   /_____/_/  |_/____/_/ /_/
;;
;;                NO-PACK / SPEED MODE (Steel / rvim)
;;                Native rvim. Zero third-party plugins.
;; ============================================================================
;; 1:1 Steel port of: nvim/.config/nvim/init.lua
;; Equivalence:
;; - Preserves exact initialization order of P0 and P1 modules.
;; - Resolves config root and prepends to runtimepath before loading modules.
;; - P2/P3 modules are commented placeholders for the follow-up PRs.

(require "state")
(require "theme_loader")

(when (= (fn-call "has" "nvim-0.12") 0)
  (error! "This nopack config requires Neovim/rvim 0.12 or newer"))

(define config-root (flash-config-root))

(opt-prepend "runtimepath" config-root)
(state-set! 'config-root config-root)

;; P0–P3: complete 1:1 Steel port of FLASH Neovim configuration
(require "options")
(require "bigfile")
(require "keymaps")
(require "theme")
(require "statusline")
(require "indent")
(require "explorer")
(require "buffers")
(require "project")
(require "jobs")
(require "dashboard")
(require "git")
(require "lsp/init")
(require "diagnostics")
(require "syntax")
(require "breadcrumbs")

;; The rest (defer.scm) loads once, after the first screen draws. An rvim with `source-deferred!`
;; loads it one module per main-loop slice, compiling on a worker, so keys are served in between.
;; An older rvim (v0.3.5) lacks it: looked up at run time, as naming it would not compile there.
;; Then a Vimscript timer callback, not a Steel one, sources it: only a :source issued outside
;; Steel callbacks loads the modules from the module cache.
(require-builtin rvim/api)
(define source-deferred (with-handler (lambda (_e) #f) (eval 'source-deferred!)))
(if source-deferred
    (source-deferred (string-append (nvim_call_function "stdpath" (list "config")) "/defer.scm"))
    (nvim_create_autocmd
      "VimEnter"
      (hash "once" #t
            "command" "call timer_start(0, {-> execute('source ' .. fnameescape(stdpath('config') .. '/defer.scm'))})")))
