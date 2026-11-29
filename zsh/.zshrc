export LANG='en_US.UTF-8'
export LANGUAGE='en_US.UTF-8'
export LC_ALL='en_US.UTF-8'
export TERM=xterm-256color

export ZSH=$HOME/.oh-my-zsh
export PATH=/opt/homebrew/bin:$PATH
export PATH=/opt/homebrew/sbin:$PATH
export PATH=$HOME/.local/bin:$PATH

# Herdr TUI pane: run this shell inside a herdr-core terminal instead, so the Herdr
# app and phone show the same panes (herdr-sync). `herdr agent start` can't use such a
# pane (the TUI only sees agents that are its own children): start agents by typing them,
# or set HERDR_SYNC_OFF=1 for a plain TUI shell.
if [[ -o interactive && -n ${HERDR_PANE_ID-} && -z ${HC_TERMINAL_ID-} && -z ${HERDR_SYNC_OFF-} && -x $HOME/.local/bin/hc ]] &&
  command -v herdr-sync >/dev/null && _herdr_sync_t=$(herdr-sync pane 2>/dev/null) && [[ -n $_herdr_sync_t ]]; then
  exec herdr-sync attach "$_herdr_sync_t"  # attaches again after a herdr-core restart
elif [[ -o interactive && -n ${HERDR_PANE_ID-} && -n ${HERDR_SYNC_OFF-} ]] && command -v herdr-sync >/dev/null; then
  herdr-sync off &>/dev/null &!  # so herdr-sync watch doesn't attach this shell
fi
unset _herdr_sync_t

alias tmux='env TERM=xterm-256color tmux'

alias tad='tmux at -d'

alias lg='lazygit'

alias hd='herdr'
# Resolve the checkout through the .zshrc symlink, even before tools are restowed.
_herdr_quad=${${(%):-%x}:A:h:h}/tools/.local/bin/herdr-quad
if [[ -x $_herdr_quad ]]; then
  alias hd-quad="${(q)_herdr_quad}"
else
  alias hd-quad='herdr-quad'
fi
unset _herdr_quad
# Drop the old launcher alias when re-sourcing an already open shell.
[[ ${aliases[codex]-} == */codex-local || ${aliases[codex]-} == codex-local ]] && unalias codex

unalias vi 2>/dev/null || true
unfunction vi 2>/dev/null || true

# FLASH is the default editor.
alias vi='env NVIM_APPNAME=nvim nvim'

alias neovide='NVIM_APPNAME=neovide-terminal neovide'

ZSH_THEME="robbyrussell"
ZSH_DISABLE_COMPFIX="true"

plugins=(
  git
  zsh-syntax-highlighting
  zsh-autosuggestions
  autojump
)

source $ZSH/oh-my-zsh.sh

[ -f ~/.fzf.zsh ] && source ~/.fzf.zsh

# >>> conda initialize >>>
# !! Contents within this block are managed by 'conda init' !!
__conda_setup="$('/opt/homebrew/Caskroom/miniforge/base/bin/conda' 'shell.zsh' 'hook' 2>/dev/null)"
if [ $? -eq 0 ]; then
  eval "$__conda_setup"
else
  if [ -f "/opt/homebrew/Caskroom/miniforge/base/etc/profile.d/conda.sh" ]; then
    . "/opt/homebrew/Caskroom/miniforge/base/etc/profile.d/conda.sh"
  else
    export PATH="/opt/homebrew/Caskroom/miniforge/base/bin:$PATH"
  fi
fi
unset __conda_setup
# <<< conda initialize <<<

# Load personal aliases, functions and overrides after the shared settings.
if [[ -f "$HOME/.zshrc.local" ]]; then
  source "$HOME/.zshrc.local"
fi

_codex_dir=${CODEX_HOME:-$HOME/.codex}
if [[ -f $_codex_dir/config.local.toml || -f $_codex_dir/.dotfiles-overlay.json ]]; then
  python3 "${${(%):-%x}:A:h:h}/source/sync_codex_config.py" "$_codex_dir"
fi
unset _codex_dir
