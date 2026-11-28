#!/bin/sh
# Offline setup shipped inside herdr-plugins-linux-x86_64.tar.gz as setup.sh.
# Copies the bundled Herdr plugins to a permanent directory, links them with
# `herdr plugin link`, and installs the bundled proqi binary. No network use.
set -eu

here=$(cd "$(dirname "$0")" && pwd)
dest=${HERDR_OFFLINE_PLUGIN_DIR:-$HOME/.local/share/herdr-offline-plugins}
bindir=${PROQI_INSTALL_DIR:-$HOME/.local/bin}

command -v herdr >/dev/null 2>&1 || {
  echo "herdr is required; install it first." >&2
  exit 1
}
command -v node >/dev/null 2>&1 ||
  echo "Warning: node not found; herdr-layout-cycle needs it to run." >&2

mkdir -p "$dest" "$bindir"
install -m 0755 "$here/bin/proqi" "$bindir/proqi"
echo "Installed $bindir/proqi"

for dir in "$here"/plugins/*/; do
  id=$(basename "$dir")
  # Replace a GitHub install or an earlier link of the same plugin.
  herdr plugin uninstall "$id" >/dev/null 2>&1 || herdr plugin unlink "$id" >/dev/null 2>&1 || true
  rm -rf "${dest:?}/$id"
  cp -R "$dir" "$dest/$id"
  herdr plugin link "$dest/$id"
done

herdr plugin list
echo "Done. Reload the Herdr config (prefix+a) to pick up the plugin keys."
