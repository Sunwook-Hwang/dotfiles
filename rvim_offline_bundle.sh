#!/usr/bin/env bash
# Build rvim-offline-linux-x86_64.sh: one file for a machine without internet access that unpacks
# rvi (rust-neovim-linux-x86_64.tar.gz from a release of this repository), links it into
# ~/.local/bin as rvim, plus this repository's Lua FLASH config (nvim/.config/nvim, as committed): rvim
# reads the same Lua config as nvim through ~/.config/rvim. Run it again after each new rvi upload,
# with --upload to replace the installer in that release.
set -euo pipefail

usage() { echo "Usage: ${0##*/} <release-tag> [--upload]"; }
[[ $# -ge 1 && "$1" != -* ]] || { usage >&2; exit 1; }
tag=$1
upload=false
case "${2:-}" in
"") ;;
--upload) upload=true ;;
*) usage >&2; exit 1 ;;
esac

CURDIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
name=rvim-linux-x86_64
mkdir -p "$CURDIR/tests"
work=$(mktemp -d "$CURDIR/tests/rvim-build.XXXXXX")
trap 'rm -rf "$work"' EXIT
root=$work/$name
mkdir -p "$root"

gh release download "$tag" -R Sunwook-Hwang/dotfiles -p rust-neovim-linux-x86_64.tar.gz -D "$work"
tar -xzf "$work/rust-neovim-linux-x86_64.tar.gz" -C "$root"
[[ -x "$root/rust-neovim-linux-x86_64/rvi" ]] || { echo "rvi missing from the tarball" >&2; exit 1; }
rvi_version=$(sed -n 's/^ *"version": "\(.*\)",$/\1/p' "$root/rust-neovim-linux-x86_64/RELEASE.json")

mkdir -p "$root/config"
git -C "$CURDIR" archive HEAD nvim/.config/nvim | tar -x -C "$work"
mv "$work/nvim/.config/nvim" "$root/config/nvim"
printf 'rvi %s\nconfig %s\n' "$rvi_version" "$(git -C "$CURDIR" rev-parse --short HEAD)" >"$root/VERSION"

installer="$CURDIR/rvim-offline-linux-x86_64.sh"
{
  cat <<'HEADER'
#!/bin/sh
# rvi (rust-neovim), Linux x86_64. Unpacks into rvim-linux-x86_64/ beside this file and links
# rvim in ~/.local/bin to it. rvim uses the Lua FLASH config, the same one as nvim:
# ~/.config/rvim links to ~/.config/nvim when that exists, else to the Lua FLASH config bundled here
# (~/.config/nvim itself is never changed). An existing ~/.config/rvim folder is kept as
# rvim.bak-<time>; a link is only re-pointed. No network use. Run: sh rvim-offline-linux-x86_64.sh
set -eu
data=$(cd "$(dirname "$0")" && pwd)/rvim-linux-x86_64
bindir=${RVI_INSTALL_DIR:-$HOME/.local/bin}
line=$(awk '/^__ARCHIVE__$/ { print NR + 1; exit }' "$0")
rm -rf "$data".old-* 2>/dev/null || true
new=$data.new-$$
mkdir "$new"
tail -n +"$line" "$0" | tar -xz -C "$new"
# A running rvi keeps its files open; on NFS those cannot be deleted yet, so move them aside.
if [ -e "$data" ]; then mv "$data" "$data.old-$$"; fi
mv "$new/rvim-linux-x86_64" "$data"
rmdir "$new"
# Earlier versions of this installer were named rvi-offline-linux-x86_64.sh and unpacked here.
rm -rf "$(dirname "$data")/rvi-linux-x86_64" 2>/dev/null || true
rm -rf "$data.old-$$" 2>/dev/null || echo "Could not remove $data.old-$$ yet (rvi still running); it goes on the next run."
mkdir -p "$bindir"
# The command is rvim; earlier versions of this installer linked it as rvi.
if [ -L "$bindir/rvi" ] && case $(readlink "$bindir/rvi") in */rust-neovim-linux-x86_64/rvi) true ;; *) false ;; esac; then rm "$bindir/rvi"; fi
ln -sf "$data/rust-neovim-linux-x86_64/rvi" "$bindir/rvim"
# Earlier versions also linked Steel's steel and steel-language-server from here.
for b in steel steel-language-server; do
  if [ -L "$bindir/$b" ] && [ "$(readlink "$bindir/$b")" = "$data/bin/$b" ]; then rm "$bindir/$b"; fi
done
echo "Linked $bindir/rvim -> $data"
config_home=${XDG_CONFIG_HOME:-$HOME/.config}
config=$config_home/rvim
if [ -d "$config_home/nvim" ]; then lua_config=$config_home/nvim; else lua_config=$data/config/nvim; fi
if [ -e "$config" ] && [ ! -L "$config" ]; then
  mv "$config" "$config.bak-$(date +%Y%m%d%H%M%S)"
  echo "Moved the earlier $config to $config.bak-*"
fi
mkdir -p "$(dirname "$config")"
rm -f "$config"
ln -s "$lua_config" "$config"
echo "Linked $config -> $lua_config (the Lua config, shared with nvim)"
# Without a cache the first start compiles the whole Steel config. Build the cache now, so the
# first real start is as fast as later ones. A release without --build-cache rejects the flag
# at once; then two headless starts build it instead: one quits before the work VimEnter
# defers, which leaves the next start slower than an empty cache. Each is stopped after 120 s.
capped() {
  (unset VIMRUNTIME; exec "$data/rust-neovim-linux-x86_64/rvi" "$@") </dev/null >/dev/null 2>&1 &
  pid=$!
  i=0
  while kill -0 "$pid" 2>/dev/null && [ $i -lt 120 ]; do sleep 1; i=$((i + 1)); done
  kill "$pid" 2>/dev/null && return 1
  wait "$pid"
}
echo "Building rvim's config cache"
if capped --build-cache; then
  echo "Built rvim's config cache"
else
  capped --headless -i NONE '+qa!' && capped --headless -i NONE '+qa!' || true
fi
cat "$data/VERSION"
case ":$PATH:" in *":$bindir:"*) ;; *) echo "Add $bindir to PATH to run rvim." ;; esac
exit 0
__ARCHIVE__
HEADER
  COPYFILE_DISABLE=1 tar -C "$work" --no-xattrs --uid 0 --gid 0 --uname root --gname root -cz "$name"
} >"$installer"
chmod +x "$installer"
echo "Built $installer"

if "$upload"; then
  gh release upload "$tag" "$installer" --clobber
  echo "Uploaded to release $tag"
fi
