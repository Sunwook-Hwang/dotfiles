#!/bin/sh
# Offline setup shipped inside claude-skills-offline.sh as setup.sh, which that file runs with its own folder.
# Without CLAUDE_CONFIG_DIR, ~/.claude becomes a link to claude/ there, after moving an existing ~/.claude there, and
# an existing ~/.local/share/claude (Claude Code's versions) moves to claude-code/ the same way, so everything
# Claude Code writes stays off the home disk. Copies the bundled skills and plugins into
# ${CLAUDE_CONFIG_DIR:-~/.claude}/skills (Claude Code loads each plugin there as <plugin>@skills-dir, so
# /plugin:skill names and plugin hooks work as on an installed plugin), and installs CLAUDE.md, backing up an
# existing one. Other same-named files are replaced. What earlier versions installed and this one no longer has is
# deleted, and GSD's hooks and status line leave settings.json after a backup. Nothing else is touched. No network use.
set -eu

here=$(cd "$(dirname "$0")" && pwd)
# Skills and plugins that earlier versions installed, besides GSD's.
RETIRED="academy-guide algorithmic-art brand-guidelines canvas-design claude-api code-simplifier compound-engineering
context-mode discernment-nudge doc-coauthoring docx fast-port frontend-design internal-comms mcp-builder paseo
paseo-advisor paseo-committee paseo-handoff paseo-help paseo-plugin pdf pptx skill-creator slack-gif-creator superpowers
theme-factory web-artifacts-builder webapp-testing xlsx"

# Moves folder $1, if it is one, to $2 and links $1 there. Usage: move_and_link PATH DATA
move_and_link() {
  [ ! -L "$1" ] || return 0
  # A program still running from before the move recreates the home folder; keep the moved one.
  if [ -e "$1" ] && [ -e "$2" ]; then
    aside=$2.home-$(date +%Y%m%d%H%M%S)
    echo "Both $1 and $2 exist; keeping $2 and moving $1 to $aside"
    mv "$1" "$aside"
  fi
  if [ -e "$1" ]; then
    echo "Moving $1 -> $2 (quit Claude Code first)"
    mv "$1" "$2"
  fi
  mkdir -p "$2" "$(dirname "$1")"
  ln -s "$2" "$1"
  echo "Linked $1 -> $2"
}

dir=${CLAUDE_CONFIG_DIR:-$HOME/.claude}
if [ -z "${CLAUDE_CONFIG_DIR:-}" ]; then move_and_link "$dir" "$1/claude"; fi
# Claude Code's own versions, hundreds of MB each, when it is installed there.
if [ -d "$HOME/.local/share/claude" ]; then move_and_link "$HOME/.local/share/claude" "$1/claude-code"; fi
skills=$dir/skills
mkdir -p "$skills"
stamp=$(date +%Y%m%d%H%M%S)

for name in $RETIRED; do
  if [ -e "$skills/$name" ] || [ -L "$skills/$name" ]; then
    rm -rf "${skills:?}/$name"
    echo "Removed old skill $name"
  fi
done

# Takes GSD's hooks and status line out of settings.json, after a backup. Fails if it could not.
clean_settings() {
  grep -q 'hooks/gsd-' "$dir/settings.json" 2>/dev/null || return 0
  cp -p "$dir/settings.json" "$dir/settings.json.bak-$stamp"
  python3 -I - "$dir/settings.json" 2>/dev/null <<'PY' || return 1
import json, sys

path = sys.argv[1]
with open(path, encoding="utf-8") as f:
    data = json.load(f)
is_gsd = lambda entry: "hooks/gsd-" in json.dumps(entry)
hooks = data.get("hooks", {})
for event in list(hooks):
    if not is_gsd(hooks[event]):
        continue
    for group in hooks[event]:
        group["hooks"] = [hook for hook in group["hooks"] if not is_gsd(hook)]
    hooks[event] = [group for group in hooks[event] if group["hooks"]]
    if not hooks[event]:
        del hooks[event]
if is_gsd(data.get("statusLine")):
    del data["statusLine"]
text = json.dumps(data, indent=2, ensure_ascii=False) + "\n"
with open(path, "w", encoding="utf-8") as f:
    f.write(text)
PY
  echo "Removed GSD's hooks and status line from $dir/settings.json (backup: settings.json.bak-$stamp)."
  echo "GSD's guard against reading .env files went with them."
}

if [ -f "$dir/gsd-file-manifest.json" ] || [ -e "$dir/gsd-core" ]; then
  if clean_settings; then
    # The manifest names GSD's files in hooks and scripts, which other tools use too.
    if [ -f "$dir/gsd-file-manifest.json" ]; then
      grep -oE '"(hooks|scripts)/[^"]+"' "$dir/gsd-file-manifest.json" | tr -d '"' | grep -vF .. |
        while IFS= read -r file; do rm -f "$dir/$file"; done
      for folder in hooks/lib hooks scripts/lib scripts/changeset scripts; do rmdir "$dir/$folder" 2>/dev/null || true; done
    fi
    rm -rf "$skills"/gsd-* "$dir"/agents/gsd-*.md "$dir"/gsd-core "$dir"/gsd-core.bak-*
    rm -f "$dir/gsd-file-manifest.json" "$dir/gsd-install-state.json"
    echo "Removed GSD"
  else
    rm -f "$dir/settings.json.bak-$stamp"
    echo "Warning: could not edit $dir/settings.json, so GSD stays. This needs python3 and a valid settings.json." >&2
  fi
fi

count=0
for skill in "$here"/skills/*; do
  [ -e "$skill" ] || continue
  rm -rf "${skills:?}/$(basename "$skill")"
  cp -R "$skill" "$skills/"
  count=$((count + 1))
done
echo "Installed $count skills and plugins into $skills"
for skill in "$skills"/*; do
  [ -e "$here/skills/$(basename "$skill")" ] || echo "Kept $skill, which this file did not install"
done
if [ -f "$dir/CLAUDE.md" ]; then
  backup="$dir/CLAUDE.md.bak-$stamp"
  cp "$dir/CLAUDE.md" "$backup"
  echo "Backed up $dir/CLAUDE.md -> $backup"
fi
cp "$here/CLAUDE.md" "$dir/CLAUDE.md"
echo "Installed $dir/CLAUDE.md. Restart Claude Code to load the changes."
