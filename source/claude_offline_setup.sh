#!/bin/sh
# Offline setup shipped inside claude-skills-offline.sh as setup.sh, which that file runs with the folder that
# should hold ~/.claude. Without CLAUDE_CONFIG_DIR, ~/.claude becomes a link to that folder, after moving an existing
# ~/.claude there, so everything Claude Code writes stays off the home disk. Copies the bundled skills and plugins into
# ${CLAUDE_CONFIG_DIR:-~/.claude}/skills (Claude Code loads each plugin there as <plugin>@skills-dir, so
# /plugin:skill names and plugin hooks work as on an installed plugin), the GSD agents into agents, and installs
# gsd-core, GSD's helper files and CLAUDE.md, backing up existing gsd-core and CLAUDE.md. Other same-named files are
# replaced; settings.json and nothing else is touched. No network use.
set -eu

here=$(cd "$(dirname "$0")" && pwd)
dir=${CLAUDE_CONFIG_DIR:-$HOME/.claude}
if [ -z "${CLAUDE_CONFIG_DIR:-}" ] && [ ! -L "$dir" ]; then
  data=$1
  if [ -e "$dir" ] && [ -e "$data" ]; then
    echo "Both $dir and $data exist; merge them or remove one, then run this again." >&2
    exit 1
  fi
  if [ -e "$dir" ]; then
    echo "Moving $dir -> $data (quit Claude Code first)"
    mv "$dir" "$data"
  fi
  mkdir -p "$data"
  ln -s "$data" "$dir"
  echo "Linked $dir -> $data"
fi
skills=$dir/skills
mkdir -p "$skills"
count=0
for skill in "$here"/skills/*; do
  [ -e "$skill" ] || continue
  rm -rf "${skills:?}/$(basename "$skill")"
  cp -R "$skill" "$skills/"
  count=$((count + 1))
done
echo "Installed $count skills and plugins into $skills"
stamp=$(date +%Y%m%d%H%M%S)
# An earlier version of this setup linked gsd-core instead of copying it.
if [ -L "$dir/gsd-core" ]; then
  rm "$dir/gsd-core"
elif [ -e "$dir/gsd-core" ]; then
  mv "$dir/gsd-core" "$dir/gsd-core.bak-$stamp"
  echo "Moved $dir/gsd-core -> $dir/gsd-core.bak-$stamp"
fi
cp -R "$here/gsd-core" "$dir/gsd-core"
# GSD's hook and script helpers and its install records; the hooks stay unregistered.
cp -R "$here/hooks" "$here/scripts" "$here/gsd-file-manifest.json" "$here/gsd-install-state.json" "$dir/"
echo "Installed $dir/gsd-core and GSD's hooks, scripts and install records"
mkdir -p "$dir/agents"
cp "$here"/agents/*.md "$dir/agents/"
echo "Installed $(ls "$here"/agents | wc -l | tr -d ' ') agents into $dir/agents"
if [ -f "$dir/CLAUDE.md" ]; then
  backup="$dir/CLAUDE.md.bak-$stamp"
  cp "$dir/CLAUDE.md" "$backup"
  echo "Backed up $dir/CLAUDE.md -> $backup"
fi
cp "$here/CLAUDE.md" "$dir/CLAUDE.md"
echo "Installed $dir/CLAUDE.md. Restart Claude Code to load the changes."
