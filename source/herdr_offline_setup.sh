#!/bin/sh
# Offline setup shipped inside herdr-plugins-linux-x86_64.tar.gz as setup.sh (and run by
# herdr-offline-linux-x86_64.sh). Installs the bundled Herdr TUI and proqi binaries, copies
# the bundled Herdr plugins to a permanent directory and links them with
# `herdr plugin link`. No network use.
set -eu

here=$(cd "$(dirname "$0")" && pwd)
dest=${HERDR_OFFLINE_PLUGIN_DIR:-$HOME/.local/share/herdr-offline-plugins}
bindir=${HERDR_INSTALL_DIR:-${PROQI_INSTALL_DIR:-$HOME/.local/bin}}
herdr=$bindir/herdr

command -v node >/dev/null 2>&1 ||
  echo "Warning: node not found; herdr-layout-cycle needs it to run." >&2

mkdir -p "$dest" "$bindir"
install -m 0755 "$here/bin/herdr" "$herdr"
echo "Installed $herdr ($("$herdr" --version 2>/dev/null || echo "version unknown"))"
install -m 0755 "$here/bin/proqi" "$bindir/proqi"
echo "Installed $bindir/proqi"

for dir in "$here"/plugins/*/; do
  id=$(basename "$dir")
  # Replace a GitHub install or an earlier link of the same plugin.
  "$herdr" plugin uninstall "$id" >/dev/null 2>&1 || "$herdr" plugin unlink "$id" >/dev/null 2>&1 || true
  rm -rf "${dest:?}/$id"
  cp -R "$dir" "$dest/$id"
  "$herdr" plugin link "$dest/$id"
done

"$herdr" plugin list
case ":$PATH:" in *":$bindir:"*) ;; *) echo "Add $bindir to PATH to run herdr." ;; esac
echo "Done. Reload the Herdr config (prefix+a) to pick up the plugin keys."
