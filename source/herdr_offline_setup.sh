#!/bin/sh
# Offline setup shipped inside herdr-offline-linux-x86_64.sh as setup.sh, which that file
# runs from the folder it unpacks beside itself. Links the bundled Herdr TUI and proqi
# binaries and the bundled Herdr plugins (`herdr plugin link`) to that folder and installs
# the Herdr settings. No network use.
set -eu

here=$(cd "$(dirname "$0")" && pwd)
bindir=${HERDR_INSTALL_DIR:-${PROQI_INSTALL_DIR:-$HOME/.local/bin}}
herdr=$bindir/herdr

command -v node >/dev/null 2>&1 ||
  echo "Warning: node not found; herdr-layout-cycle needs it to run." >&2

mkdir -p "$bindir"
ln -sf "$here/bin/herdr" "$herdr"
echo "Linked $herdr -> $here/bin/herdr ($("$herdr" --version 2>/dev/null || echo "version unknown"))"
ln -sf "$here/bin/proqi" "$bindir/proqi"
echo "Linked $bindir/proqi -> $here/bin/proqi"

# This repository's Herdr settings (keys, plugin bindings), backing up an existing one.
config=${XDG_CONFIG_HOME:-$HOME/.config}/herdr/config.toml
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
  "$herdr" plugin link "$dir"
done
# Earlier versions of this setup copied the plugins here.
rm -rf "$HOME/.local/share/herdr-offline-plugins"

"$herdr" plugin list
case ":$PATH:" in *":$bindir:"*) ;; *) echo "Add $bindir to PATH to run herdr." ;; esac
echo "Done. Reload the Herdr config (prefix+a) to pick up the plugin keys."
