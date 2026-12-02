#!/usr/bin/env bash
# Build st-boxdraw-linux-x86_64.tar.gz: st 0.8.5 with the boxdraw patch (box and block characters
# drawn as pixels, so Herdr's borders line up), built in AlmaLinux 8 so it runs on glibc 2.28 or
# newer. Needs Docker. Optionally upload it to a GitHub release of this repository.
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
ST_VERSION=0.8.5
PATCH=st-boxdraw_v2-$ST_VERSION.diff
name=st-boxdraw-linux-x86_64
out="$CURDIR/$name.tar.gz"
work=$(mktemp -d "$CURDIR/tests/st-build.XXXXXX")
trap 'rm -rf "$work"' EXIT

curl -fsSL "https://dl.suckless.org/st/st-$ST_VERSION.tar.gz" -o "$work/st.tar.gz"
expected=$(curl -fsSL https://dl.suckless.org/st/sha256sums.txt | sed -n "s/^SHA256 (st-$ST_VERSION.tar.gz) = //p")
actual=$(shasum -a 256 "$work/st.tar.gz" | awk '{ print $1 }')
[[ -n "$expected" && "$expected" == "$actual" ]] || { echo "st-$ST_VERSION.tar.gz checksum mismatch" >&2; exit 1; }
curl -fsSL "https://st.suckless.org/patches/boxdraw/$PATCH" -o "$work/$PATCH"
# Ctrl+= / Ctrl+- / Ctrl+0 change the font size, F11 toggles fullscreen.
cp "$CURDIR/source/st-zoom-fullscreen.diff" "$work/"

docker run --rm --platform linux/amd64 -v "$work:/w" almalinux:8 sh -euc "
  dnf -q -y install gcc make patch libX11-devel libXft-devel fontconfig-devel freetype-devel >/dev/null
  cd /w && tar -xzf st.tar.gz && cd st-$ST_VERSION
  patch -p1 < /w/$PATCH
  patch -p1 < /w/st-zoom-fullscreen.diff
  cp config.def.h config.h
  sed -i 's/^const int boxdraw = 0;/const int boxdraw = 1;/' config.h
  grep -q '^const int boxdraw = 1;' config.h
  sed -i 's/^static char \*font = .*/static char *font = \"RobotoMono Nerd Font Mono:pixelsize=16:antialias=true:autohint=true\";/' config.h
  grep -q '^static char \*font = \"RobotoMono Nerd Font Mono:pixelsize=16' config.h
  # Ctrl+Enter and Shift+Enter as kitty key codes, which Herdr passes on to Claude Code; plain st sends Enter.
  sed -i 's/^\(\t{ XK_Return,        Mod1Mask,       \"\\\\033\\\\r\",        0,    0},\)\$/\t{ XK_Return,        ControlMask,    \"\\\\033[13;5u\",    0,    0},\n\t{ XK_Return,        ShiftMask,      \"\\\\033[13;2u\",    0,    0},\n\1/' config.h
  grep -q 'ControlMask,    \"\\\\033\[13;5u\"' config.h
  rm -f ./*.orig
  cp -R . /w/st-$ST_VERSION-boxdraw
  make >/dev/null
  mkdir -p /w/$name
  cp st st.info st.1 /w/$name/
  chown -R $(id -u):$(id -g) /w/$name /w/st-$ST_VERSION-boxdraw
"

# glibc 2.28 is the floor: no symbol may need a newer one.
newest=$(docker run --rm --platform linux/amd64 -v "$work:/w" almalinux:8 sh -c \
  "objdump -T /w/$name/st | grep -o 'GLIBC_[0-9.]*' | sort -uV | tail -n 1")
echo "Newest glibc symbol: $newest"
[[ "$(printf '%s\n' "$newest" GLIBC_2.28 | sort -V | tail -n 1)" == GLIBC_2.28 ]] || { echo "needs newer glibc than 2.28" >&2; exit 1; }

COPYFILE_DISABLE=1 tar -C "$work" --no-xattrs --uid 0 --gid 0 --uname root --gname root -czf "$out" "$name"
(cd "$CURDIR" && shasum -a 256 "$name.tar.gz" >"$name.tar.gz.sha256")
echo "Built $out"

# The patched source with that config.h, to change config.h and rebuild on the machine itself.
cat >"$work/st-$ST_VERSION-boxdraw/install.sh" <<'INSTALL'
#!/bin/sh
# Builds st here with config.h, links ~/.local/bin/st to it and installs st's terminfo
# (st-256color) into ~/.terminfo. Edit config.h, then run: sh install.sh
set -eu
here=$(cd "$(dirname "$0")" && pwd)
bindir=${ST_INSTALL_DIR:-$HOME/.local/bin}

missing=
for tool in cc make pkg-config tic; do
  command -v "$tool" >/dev/null 2>&1 || missing="$missing $tool"
done
if [ -z "$missing" ]; then
  for lib in x11 xft fontconfig freetype2; do
    pkg-config --exists "$lib" || missing="$missing $lib(headers)"
  done
fi
if [ -n "$missing" ]; then
  echo "Cannot build st here; missing:$missing" >&2
  echo "Ask for gcc make pkgconf ncurses libX11-devel libXft-devel fontconfig-devel freetype-devel," >&2
  echo "or edit config.h on a machine with Docker and rebuild st-offline-linux-x86_64.sh there." >&2
  exit 1
fi

make -C "$here"
tic -sx "$here/st.info" >/dev/null 2>&1
echo "Installed terminfo st-256color into ~/.terminfo"
mkdir -p "$bindir"
ln -sf "$here/st" "$bindir/st"
echo "Linked $bindir/st -> $here/st"
case ":$PATH:" in *":$bindir:"*) ;; *) echo "Add $bindir to PATH to run st." ;; esac
echo "Done. New st windows use the new config.h."
INSTALL
chmod +x "$work/st-$ST_VERSION-boxdraw/install.sh"
src="$CURDIR/st-$ST_VERSION-boxdraw-src.tar.gz"
COPYFILE_DISABLE=1 tar -C "$work" --no-xattrs --uid 0 --gid 0 --uname root --gname root -czf "$src" "st-$ST_VERSION-boxdraw"
echo "Built $src"

# One file for the offline machine: `sh st-offline-linux-x86_64.sh` unpacks st beside itself,
# links ~/.local/bin/st to it and installs st's terminfo into ~/.terminfo.
installer="$CURDIR/st-offline-linux-x86_64.sh"
cat >"$installer" <<'HEADER'
#!/bin/sh
# st 0.8.5 with the boxdraw patch, Linux x86_64, glibc 2.28 or newer. Unpacks into
# st-boxdraw-linux-x86_64/ beside this file, links ~/.local/bin/st there and installs st's
# terminfo (st-256color) into ~/.terminfo. No network use. Run: sh st-offline-linux-x86_64.sh
set -eu
data=$(cd "$(dirname "$0")" && pwd)/st-boxdraw-linux-x86_64
bindir=${ST_INSTALL_DIR:-$HOME/.local/bin}
line=$(awk '/^__ARCHIVE__$/ { print NR + 1; exit }' "$0")
rm -rf "$data".old-* 2>/dev/null || true
new=$data.new-$$
mkdir "$new"
tail -n +"$line" "$0" | tar -xz -C "$new"
# A running st keeps its binary open; on NFS that cannot be deleted yet, so move it aside.
if [ -e "$data" ]; then mv "$data" "$data.old-$$"; fi
mv "$new/st-boxdraw-linux-x86_64" "$data"
rmdir "$new"
rm -rf "$data.old-$$" 2>/dev/null || echo "Could not remove $data.old-$$ yet (st still running); it goes on the next run."
if command -v tic >/dev/null 2>&1; then
  tic -sx "$data/st.info" >/dev/null 2>&1
  echo "Installed terminfo st-256color into ~/.terminfo"
else
  echo "Warning: tic not found; st's terminfo is missing. Run st with: st -e env TERM=xterm-256color <command>" >&2
fi
mkdir -p "$bindir"
ln -sf "$data/st" "$bindir/st"
echo "Linked $bindir/st -> $data/st"
case ":$PATH:" in *":$bindir:"*) ;; *) echo "Add $bindir to PATH to run st." ;; esac
echo 'Done. Default font: RobotoMono Nerd Font Mono, size 16 (install nerd-fonts-offline.sh for it). Try: st -e herdr'
exit 0
__ARCHIVE__
HEADER
cat "$out" >>"$installer"
chmod +x "$installer"
echo "Built $installer"

if [[ -n "$upload_tag" ]]; then
  gh release upload "$upload_tag" "$src" --clobber
fi
