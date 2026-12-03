#!/usr/bin/env bash
# Build rvim-offline-linux-x86_64.sh: one file for a machine without internet access that unpacks
# rvi (rust-neovim-linux-x86_64.tar.gz from a release of this repository) and Steel's `steel` and
# `steel-language-server`, built in AlmaLinux 8 for glibc 2.28, and links all three into
# ~/.local/bin, plus this repository's Lua FLASH config (nvim/.config/nvim, as committed): rvim reads
# the same Lua config as nvim through ~/.config/rvim. The Steel config is kept on the steel-archive branch. Needs Docker. Run it again after each new rvi upload, with --upload to replace the
# installer in that release.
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
# The Steel commit rvi embeds (rust-neovim vendor/steel/README.md).
STEEL_REF=b4c8eb6
name=rvim-linux-x86_64
mkdir -p "$CURDIR/tests"
work=$(mktemp -d "$CURDIR/tests/rvim-build.XXXXXX")
trap 'rm -rf "$work"' EXIT
root=$work/$name
mkdir -p "$root/bin"

gh release download "$tag" -R Sunwook-Hwang/dotfiles -p rust-neovim-linux-x86_64.tar.gz -D "$work"
tar -xzf "$work/rust-neovim-linux-x86_64.tar.gz" -C "$root"
[[ -x "$root/rust-neovim-linux-x86_64/rvi" ]] || { echo "rvi missing from the tarball" >&2; exit 1; }
rvi_version=$(sed -n 's/^ *"version": "\(.*\)",$/\1/p' "$root/rust-neovim-linux-x86_64/RELEASE.json")

# Cargo's registry and build cache live in tests/, so a rebuild skips what did not change.
# Steel's release profile links with LTO and full debug info, which runs Docker out of memory.
cache=$CURDIR/tests/rvi-steel-cache
mkdir -p "$cache"
docker run --rm --platform linux/amd64 -v "$work:/w" -v "$cache:/cache" -e CARGO_HOME=/cache/cargo \
  -e RUSTUP_HOME=/cache/rustup -e CARGO_TARGET_DIR=/cache/target \
  -e CARGO_PROFILE_RELEASE_LTO=false -e CARGO_PROFILE_RELEASE_DEBUG=0 almalinux:8 sh -euc "
  dnf -q -y install gcc gcc-c++ make git openssl-devel pkgconf >/dev/null
  [ -x /cache/cargo/bin/cargo ] || curl -fsSL https://sh.rustup.rs | sh -s -- -y --profile minimal >/dev/null
  . /cache/cargo/env
  rustup update stable >/dev/null 2>&1 || true
  [ -d /cache/steel ] || git clone -q https://github.com/mattwparas/steel.git /cache/steel
  cd /cache/steel && git fetch -q origin && git checkout -q --force $STEEL_REF
  cargo build -q --release --locked --bin steel -p steel-interpreter
  cargo build -q --release --locked -p steel-language-server
  cp /cache/target/release/steel /cache/target/release/steel-language-server /w/$name/bin/
  chown -R $(id -u):$(id -g) /w/$name/bin
"

# glibc 2.28 is the floor: no symbol may need a newer one.
for bin in steel steel-language-server; do
  newest=$(docker run --rm --platform linux/amd64 -v "$work:/w" almalinux:8 sh -c \
    "objdump -T /w/$name/bin/$bin | grep -o 'GLIBC_[0-9.]*' | sort -uV | tail -n 1")
  echo "$bin newest glibc symbol: $newest"
  [[ "$(printf '%s\n' "$newest" GLIBC_2.28 | sort -V | tail -n 1)" == GLIBC_2.28 ]] ||
    { echo "$bin needs newer glibc than 2.28" >&2; exit 1; }
done
mkdir -p "$root/config"
git -C "$CURDIR" archive HEAD nvim/.config/nvim | tar -x -C "$work"
mv "$work/nvim/.config/nvim" "$root/config/nvim"
printf 'rvi %s\nsteel %s\nconfig %s\n' "$rvi_version" "$STEEL_REF" "$(git -C "$CURDIR" rev-parse --short HEAD)" >"$root/VERSION"

installer="$CURDIR/rvim-offline-linux-x86_64.sh"
{
  cat <<'HEADER'
#!/bin/sh
# rvi (rust-neovim) with Steel's steel and steel-language-server, Linux x86_64, glibc 2.28 or
# newer. Unpacks into rvim-linux-x86_64/ beside this file and links rvim, steel and
# steel-language-server in ~/.local/bin to it. rvim uses the Lua FLASH config, the same one as nvim:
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
ln -sf "$data/bin/steel" "$bindir/steel"
ln -sf "$data/bin/steel-language-server" "$bindir/steel-language-server"
echo "Linked $bindir/rvim, steel and steel-language-server -> $data"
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
