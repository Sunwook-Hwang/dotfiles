#!/bin/sh
# Offline setup shipped inside herdr-offline-linux-x86_64.sh as setup.sh, which that file
# runs from the folder it unpacks beside itself. Moves ~/.config/herdr, where Herdr writes
# everything, to herdr-config/ beside that folder and links it, links the bundled Herdr TUI and
# proqi binaries and the bundled Herdr plugins (`herdr plugin link`) to that folder, and
# installs the Herdr settings. No network use.
set -eu

here=$(cd "$(dirname "$0")" && pwd)
bindir=${HERDR_INSTALL_DIR:-${PROQI_INSTALL_DIR:-$HOME/.local/bin}}
herdr=$bindir/herdr
config_dir=${XDG_CONFIG_HOME:-$HOME/.config}/herdr

# Herdr keeps everything it writes (plugins, logs, sessions) in its config folder. Move that folder
# next to the installer's folder and link it, so it stays off the home disk.
if [ ! -L "$config_dir" ]; then
  data=$(dirname "$here")/herdr-config
  # A Herdr still running from before the move recreates the home folder; keep the moved one.
  if [ -e "$config_dir" ] && [ -e "$data" ]; then
    aside=$data.home-$(date +%Y%m%d%H%M%S)
    echo "Both $config_dir and $data exist; keeping $data and moving $config_dir to $aside"
    mv "$config_dir" "$aside"
  fi
  if [ -e "$config_dir" ]; then
    echo "Moving $config_dir -> $data (quit Herdr first)"
    mv "$config_dir" "$data"
  fi
  mkdir -p "$data" "$(dirname "$config_dir")"
  ln -s "$data" "$config_dir"
  echo "Linked $config_dir -> $data"
fi

command -v node >/dev/null 2>&1 ||
  echo "Warning: node not found; herdr-layout-cycle needs it to run." >&2

mkdir -p "$bindir"
ln -sf "$here/bin/herdr" "$herdr"
echo "Linked $herdr -> $here/bin/herdr ($("$herdr" --version 2>/dev/null || echo "version unknown"))"
ln -sf "$here/bin/proqi" "$bindir/proqi"
echo "Linked $bindir/proqi -> $here/bin/proqi"

# This repository's Herdr settings (keys, plugin bindings), backing up an existing one.
config=$config_dir/config.toml
mkdir -p "$(dirname "$config")"
if [ -f "$config" ] && ! cmp -s "$here/config.toml" "$config"; then
  cp "$config" "$config.bak-$(date +%Y%m%d%H%M%S)"
  echo "Backed up $config"
fi
cp "$here/config.toml" "$config"
echo "Installed $config"

for dir in "$here"/plugins/*; do
  id=$(basename "$dir")
  # Replace a GitHub install or an earlier link of the same plugin.
  "$herdr" plugin uninstall "$id" >/dev/null 2>&1 || "$herdr" plugin unlink "$id" >/dev/null 2>&1 || true
  # On success link prints the whole plugin as JSON; show one line instead.
  "$herdr" plugin link "$dir" >/dev/null
  echo "Linked plugin $id -> $dir"
done
# Earlier versions of this setup copied the plugins here.
rm -rf "$HOME/.local/share/herdr-offline-plugins"

"$herdr" plugin list
case ":$PATH:" in *":$bindir:"*) ;; *) echo "Add $bindir to PATH to run herdr." ;; esac
echo "Done. Reload the Herdr config (prefix+a) to pick up the plugin keys."
