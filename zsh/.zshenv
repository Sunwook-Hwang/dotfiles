# Every zsh, scripts included: ~/.local/bin first, so `rvim` is rust-neovim, not the
# restricted Vim that /usr/bin and Homebrew also ship under that name.
typeset -U path
path=($HOME/.local/bin /opt/homebrew/bin /opt/homebrew/sbin $path)
