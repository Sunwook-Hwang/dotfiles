#!/usr/bin/env bash
# Build herdr-offline-linux-x86_64.sh for machines without internet access: one file that
# installs the Herdr TUI and the plugins in source/herdr_plugins.sh with their Linux x86_64
# binaries. Optionally upload it to a GitHub release of this repository.
set -euo pipefail

usage() { echo "Usage: ${0##*/} [--upload <release-tag>]"; }
upload_tag=""
case "${1:-}" in
"") ;;
--upload)
  [[ -n "${2:-}" ]] || { usage >&2; exit 1; }
  upload_tag=$2
  ;;
-h | --help) usage; exit 0 ;;
*) usage >&2; exit 1 ;;
esac

CURDIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "$CURDIR/source/herdr_plugins.sh"
name=herdr-plugins-linux-x86_64
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
root="$work/$name"
mkdir -p "$root/plugins" "$root/bin"

# Download a release archive, check it against the published SHA-256 and unpack it into $3.
fetch_release() {
  local url=$1 sum_url=$2 out=$3 expected actual
  curl -fsSL "$url" -o "$work/archive.tar.gz"
  expected=$(curl -fsSL "$sum_url" | awk '{print $1}')
  actual=$(shasum -a 256 "$work/archive.tar.gz" | awk '{print $1}')
  [[ "$expected" == "$actual" ]] || { echo "Checksum mismatch: $url" >&2; exit 1; }
  mkdir -p "$out"
  tar -xzf "$work/archive.tar.gz" -C "$out"
}

# The Herdr TUI: the latest release, checked against herdr.dev's manifest.
curl -fsSL https://herdr.dev/latest.json -o "$work/latest.json"
read -r herdr_version herdr_url herdr_sum < <(python3 -c '
import json, sys
m = json.load(open(sys.argv[1]))
print(m["version"], m["assets"]["linux-x86_64"], m["sha256"]["linux-x86_64"])' "$work/latest.json")
curl -fsSL "$herdr_url" -o "$root/bin/herdr"
[[ "$(shasum -a 256 "$root/bin/herdr" | awk '{print $1}')" == "$herdr_sum" ]] || { echo "Checksum mismatch: $herdr_url" >&2; exit 1; }
chmod 0755 "$root/bin/herdr"
echo "herdr herdrdev/herdr v$herdr_version" >>"$root/MANIFEST"

manifest_version() { grep -m1 '^version' "$1/herdr-plugin.toml" | sed -E 's/.*"([^"]+)".*/\1/'; }

for entry in "${HERDR_PLUGINS[@]}"; do
  read -r id repo ref <<<"$entry"
  dir="$root/plugins/$id"
  git clone --quiet "https://github.com/$repo.git" "$dir"
  [[ -z "$ref" ]] || git -C "$dir" checkout --quiet "$ref"
  echo "$id $repo $(git -C "$dir" rev-parse HEAD)" >>"$root/MANIFEST"
  rm -rf "$dir/.git"
  version=$(manifest_version "$dir")
  case "$id" in
  persiyanov.reviewr)
    base="https://github.com/$repo/releases/download/v$version/herdr-reviewr-x86_64-unknown-linux-musl"
    fetch_release "$base.tar.gz" "$base.sha256" "$work/reviewr"
    mkdir -p "$dir/bin"
    install -m 0755 "$work/reviewr/herdr-reviewr" "$dir/bin/herdr-reviewr"
    ;;
  proqi)
    base="https://github.com/$repo/releases/download/v$version/proqi-x86_64-unknown-linux-musl.tar.gz"
    fetch_release "$base" "$base.sha256" "$work/proqi"
    install -m 0755 "$(find "$work/proqi" -type f -name proqi | head -n 1)" "$root/bin/proqi"
    ;;
  esac
done

install -m 0644 "$CURDIR/herdr/.config/herdr/config.toml" "$root/config.toml"
install -m 0755 "$CURDIR/source/herdr_offline_setup.sh" "$root/setup.sh"
# Leave out macOS extended attributes, ._ metadata files and the local owner name.
COPYFILE_DISABLE=1 tar -C "$work" --no-xattrs --uid 0 --gid 0 --uname root --gname root -czf "$work/$name.tar.gz" "$name"

# One file: a sh header that removes any earlier Herdr install, unpacks the archive appended
# after it and runs setup.sh.
installer=herdr-offline-linux-x86_64.sh
{
  sed -e "s|@NAME@|$name|g" -e "s|@INSTALLER@|$installer|g" <<'HEADER'
#!/bin/sh
# Install Herdr (the TUI) and its plugins on Linux x86_64 without network access:
#   sh @INSTALLER@
# Run it from a terminal outside Herdr. It first stops every Herdr of this user and removes
# everything an earlier Herdr install left (binaries, ~/.config/herdr with its sessions and
# logs, herdr-config/, the sockets), then installs fresh. HERDR_INSTALL_DIR (default
# ~/.local/bin) picks where herdr and proqi go. The files stay in @NAME@/ beside this file,
# and ~/.config/herdr links to herdr-config/ beside it, so Herdr's files stay off the home disk.
set -eu
base=$(cd "$(dirname "$0")" && pwd)
data=$base/@NAME@
bindir=${HERDR_INSTALL_DIR:-$HOME/.local/bin}
config=${XDG_CONFIG_HOME:-$HOME/.config}/herdr
uid=$(id -u)
line=$(awk '/^__ARCHIVE__$/ { print NR + 1; exit }' "$0")

if [ -n "${HERDR_PANE_ID:-}" ]; then
  echo "This stops every Herdr, so it cannot run inside one. Open a plain terminal and run it there." >&2
  exit 1
fi

names='herdr|herdr-reviewr|proqi'
if pgrep -u "$uid" -x "$names" >/dev/null 2>&1; then
  echo "Stopping Herdr:"
  pgrep -a -u "$uid" -x "$names" || true
  pkill -u "$uid" -x "$names" || true
  i=0
  while pgrep -u "$uid" -x "$names" >/dev/null 2>&1 && [ $i -lt 10 ]; do sleep 1; i=$((i + 1)); done
  pkill -KILL -u "$uid" -x "$names" 2>/dev/null || true
  sleep 1
fi

echo "Removing the earlier Herdr install"
for p in "$bindir/herdr" "$bindir/proqi" "$bindir/herdr-reviewr" "$config" "$base/herdr-config" \
  "$base"/herdr-config.home-* "$base"/herdr-config.old-* "$data" "$data".old-* "$data".new-* "$config".old-* \
  "$HOME/.local/share/herdr-offline-plugins" \
  "$HOME/.local/state/herdr" "$HOME/.cache/herdr" "/tmp/herdr-$(id -un)"; do
  [ -e "$p" ] || [ -L "$p" ] || continue
  # On NFS a file still open somewhere cannot be deleted yet (.nfs*: busy); move it aside instead.
  rm -rf "$p" 2>/dev/null || mv "$p" "$p.old-$$" 2>/dev/null ||
    echo "Warning: could not remove $p; continuing." >&2
done
# The socket settings an earlier install added; setup.sh adds them again.
for rc in "$HOME/.cshrc" "$HOME/.bashrc" "$HOME/.zshrc"; do
  [ -f "$rc" ] && grep -q HERDR_SOCKET_PATH "$rc" || continue
  sed -i -e '/^# Herdr sockets on local disk/d' -e '/HERDR_SOCKET_PATH/d' -e '/HERDR_CLIENT_SOCKET_PATH/d' \
    -e '/^mkdir -p -m 700 \/tmp\/herdr-/d' "$rc"
done

new=$data.new-$$
mkdir "$new"
tail -n +"$line" "$0" | tar -xz -C "$new"
mv "$new/@NAME@" "$data"
rmdir "$new"
sh "$data/setup.sh"
exit 0
__ARCHIVE__
HEADER
  cat "$work/$name.tar.gz"
} >"$CURDIR/$installer"
chmod 0755 "$CURDIR/$installer"
echo "Built $CURDIR/$installer"
cat "$root/MANIFEST"

if [[ -n "$upload_tag" ]]; then
  gh release upload "$upload_tag" "$CURDIR/$installer" --clobber
  echo "Uploaded to release $upload_tag"
fi
