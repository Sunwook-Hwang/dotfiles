#!/bin/sh
# Offline setup shipped inside claude-skills-offline.sh as setup.sh, which that file runs from the folder it
# unpacks beside itself. Links the bundled skills and plugins into ${CLAUDE_CONFIG_DIR:-~/.claude}/skills (Claude
# Code loads each plugin there as <plugin>@skills-dir, so /plugin:skill names and plugin hooks work as on an
# installed plugin) and gsd-core to that folder, so the large files stay there. Copies the GSD agents into agents
# and GSD's helper files and CLAUDE.md, backing up an existing gsd-core folder and CLAUDE.md. Other same-named
# files are replaced; settings.json and nothing else is touched. No network use.
set -eu

here=$(cd "$(dirname "$0")" && pwd)
dir=${CLAUDE_CONFIG_DIR:-$HOME/.claude}
skills=$dir/skills
mkdir -p "$skills"
count=0
for skill in "$here"/skills/*; do
  [ -e "$skill" ] || continue
  rm -rf "${skills:?}/$(basename "$skill")"
  ln -s "$skill" "$skills/"
  count=$((count + 1))
done
echo "Linked $count skills and plugins into $skills -> $here/skills"
stamp=$(date +%Y%m%d%H%M%S)
if [ -L "$dir/gsd-core" ]; then
  rm "$dir/gsd-core"
elif [ -e "$dir/gsd-core" ]; then
  mv "$dir/gsd-core" "$dir/gsd-core.bak-$stamp"
  echo "Moved $dir/gsd-core -> $dir/gsd-core.bak-$stamp"
fi
ln -s "$here/gsd-core" "$dir/gsd-core"
# GSD's hook and script helpers and its install records; the hooks stay unregistered.
cp -R "$here/hooks" "$here/scripts" "$here/gsd-file-manifest.json" "$here/gsd-install-state.json" "$dir/"
echo "Linked $dir/gsd-core -> $here/gsd-core; installed GSD's hooks, scripts and install records"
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
