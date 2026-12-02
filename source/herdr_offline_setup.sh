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

# A running Herdr keeps files open in its folders; on NFS those cannot be moved or deleted (.nfs*: busy).
if command -v pgrep >/dev/null 2>&1 && pgrep -u "$(id -u)" -x 'herdr|herdr-reviewr|proqi' >/dev/null; then
  echo "Herdr or a plugin of it is still running. Run 'herdr server stop', close every Herdr window," >&2
  echo "end what 'pgrep -a -u $(id -u) herdr; pgrep -a -u $(id -u) proqi' lists, then run this again." >&2
  exit 1
fi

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

# herdr-config sits on NFS, where Unix sockets stop accepting connections after a while: every
# new `herdr` then starts one more server and the sessions of the old one are out of reach.
# So the installed `herdr` is a small wrapper that always puts the sockets in local /tmp,
# whatever shell, rc file, alias or menu launcher starts it.
sockdir=/tmp/herdr-$(id -un)
export HERDR_SOCKET_PATH="$sockdir/herdr.sock" HERDR_CLIENT_SOCKET_PATH="$sockdir/herdr-client.sock"
mkdir -p -m 700 "$sockdir"
rm -f "$config_dir/herdr.sock" "$config_dir/herdr-client.sock"

command -v node >/dev/null 2>&1 ||
  echo "Warning: node not found; herdr-layout-cycle needs it to run." >&2

mkdir -p "$bindir"
rm -f "$herdr"
cat >"$herdr" <<EOF
#!/bin/sh
# Installed by herdr-offline-linux-x86_64.sh: Herdr with its sockets on local disk, not NFS.
d=/tmp/herdr-\$(id -un)
mkdir -p -m 700 "\$d"
export HERDR_SOCKET_PATH="\$d/herdr.sock" HERDR_CLIENT_SOCKET_PATH="\$d/herdr-client.sock"
exec "$here/bin/herdr" "\$@"
EOF
chmod 755 "$herdr"
echo "Installed $herdr -> $here/bin/herdr ($("$herdr" --version 2>/dev/null || echo "version unknown"))"
# `herdr agent list` prints JSON; herdr-agents prints one agent per line.
cat >"$bindir/herdr-agents" <<'EOF'
#!/bin/sh
# Herdr's agents as a table: pane, name (set with `herdr agent rename <pane> <name>`), kind, status, title.
py=$(command -v python3 || echo /usr/libexec/platform-python)
herdr agent list | "$py" -c '
import json, sys
fmt = "%-10s %-16s %-8s %-8s %s"
print(fmt % ("PANE", "NAME", "AGENT", "STATUS", "TITLE"))
for a in json.load(sys.stdin)["result"]["agents"]:
    print(fmt % (a.get("pane_id", ""), a.get("agent_name") or a.get("name") or "-", a.get("agent", ""),
                 a.get("agent_status", ""), a.get("terminal_title_stripped", "")))
'
EOF
chmod 755 "$bindir/herdr-agents"
echo "Installed $bindir/herdr-agents"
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
# Another herdr earlier in PATH would start servers with the sockets back on NFS.
first=$(command -v herdr 2>/dev/null || true)
if [ -n "$first" ] && [ "$first" != "$herdr" ]; then
  echo "Warning: 'herdr' runs $first, not $herdr. Remove that one or put $bindir first in PATH." >&2
fi
echo "Done. Start herdr (or your hd alias) from any terminal; all of them reach the same server."
