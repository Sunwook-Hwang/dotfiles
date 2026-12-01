# Login shells: Homebrew's environment, then restore PATH order (macOS /etc/zprofile path_helper
# moves system dirs ahead of what .zshenv set).
[[ -x /opt/homebrew/bin/brew ]] && eval "$(/opt/homebrew/bin/brew shellenv)"
source $HOME/.zshenv
