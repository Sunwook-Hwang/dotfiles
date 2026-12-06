#!/usr/bin/env bash
# Build claude-skills-offline.sh for a machine without internet access, one file that installs the Claude Code skills in
# ~/.claude/skills, the Claude plugins install_agent_tools.sh installs, GSD's gsd-core files and agents, and this
# repository's CLAUDE.md. Each plugin ships whole as ~/.claude/skills/<plugin>, which Claude Code loads as
# <plugin>@skills-dir: same /plugin:skill names and hooks as an installed plugin, without settings.json.
# Optionally upload it to a release.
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
CLAUDE_DIR="${CLAUDE_CONFIG_DIR:-$HOME/.claude}"
PLUGINS=(superpowers pstack compound-engineering code-simplifier)
name=claude-skills-offline
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
root="$work/$name"

# Prints the cache directory of the Claude plugin named $1 at the version installed_plugins.json records.
plugin_dir() {
  node -e 'const [name, file] = process.argv.slice(1);
    const plugins = JSON.parse(require("fs").readFileSync(file, "utf8")).plugins;
    const id = Object.keys(plugins).find((key) => key.split("@")[0] === name);
    if (!id) throw new Error(`Claude plugin not installed: ${name}`);
    console.log(`${id.split("@")[1]}/${name}/${plugins[id][0].version}`);' "$1" "$CLAUDE_DIR/plugins/installed_plugins.json"
}

# Skills are often links into ~/.agents/skills; copy their contents and skip broken links, which
# Claude Code ignores here too. synced holds claude.ai account skills, which Claude Code syncs itself.
# Never bundle skills from private-skills (or prefixed with private-) into the public offline bundle.
PRIVATE_SKILLS_DIR="${PRIVATE_SKILLS_DIR:-$(dirname "$CURDIR")/private-skills}"
mkdir -p "$root/skills" "$root/agents"
for skill in "$CLAUDE_DIR/skills"/*; do
  sname="${skill##*/}"
  if [[ "$sname" == synced ]]; then
    continue
  fi
  if [[ "$sname" == private-* ]] || [[ -d "$PRIVATE_SKILLS_DIR/skills/$sname" ]]; then
    echo "Skipping private skill: $sname" >&2
    continue
  fi
  if [[ -L "$skill" ]]; then
    link_target="$(readlink "$skill")"
    if [[ "$link_target" == "$PRIVATE_SKILLS_DIR"/* || "$link_target" == */private-skills/* ]]; then
      echo "Skipping private skill link: $sname -> $link_target" >&2
      continue
    fi
  fi
  if [[ -e "$skill" ]]; then
    cp -RL "$skill" "$root/skills/"
    rm -rf "$root/skills/$sname/.git"
  else
    echo "Skipping broken skill link: $skill" >&2
  fi
done

for plugin in "${PLUGINS[@]}"; do
  dir="$CLAUDE_DIR/plugins/cache/$(plugin_dir "$plugin")"
  [[ ! -e "$root/skills/$plugin" ]] || { echo "A skill is already named $plugin" >&2; exit 1; }
  cp -R "$dir" "$root/skills/$plugin"
  rm -rf "$root/skills/$plugin/.git" "$root/skills/$plugin/.in_use"
  echo "Bundled plugin $plugin ${dir##*/}"
done

cp -R "$CLAUDE_DIR/gsd-core" "$root/gsd-core"
# GSD skills spawn these agents by name.
cp "$CLAUDE_DIR"/agents/gsd-*.md "$root/agents/"
# gsd-tools loads GSD's hook and script helpers from beside gsd-core; its manifest lists them.
cp "$CLAUDE_DIR/gsd-file-manifest.json" "$CLAUDE_DIR/gsd-install-state.json" "$root/"
grep -oE '"(hooks|scripts)/[^"]+"' "$CLAUDE_DIR/gsd-file-manifest.json" | tr -d '"' | while read -r file; do
  mkdir -p "$root/$(dirname "$file")"
  cp "$CLAUDE_DIR/$file" "$root/$file"
done
cp "$CURDIR/claude/.claude/CLAUDE.md" "$root/CLAUDE.md"
install -m 0755 "$CURDIR/source/claude_offline_setup.sh" "$root/setup.sh"
# Leave out macOS extended attributes, ._ metadata files and the local owner name.
COPYFILE_DISABLE=1 tar -C "$work" --no-xattrs --uid 0 --gid 0 --uname root --gname root -czf "$work/$name.tar.gz" "$name"

# One file: a sh header that unpacks the archive appended after it and runs setup.sh.
installer=$name.sh
{
  cat <<HEADER
#!/bin/sh
# Install Claude Code skills, plugins, GSD and CLAUDE.md without network access:
#   sh $installer
# Without CLAUDE_CONFIG_DIR, ~/.claude becomes a link to claude/ beside this file (an existing
# ~/.claude moves there), and ~/.local/share/claude, where Claude Code keeps its versions, moves to
# claude-code/ the same way, so Claude Code's files stay off the home disk. Keep both folders.
set -eu
base=\$(cd "\$(dirname "\$0")" && pwd)
tmp=\$(mktemp -d "\$base/.$name.XXXXXX")
trap 'rm -rf "\$tmp"' EXIT
line=\$(awk '/^__ARCHIVE__\$/ { print NR + 1; exit }' "\$0")
tail -n +"\$line" "\$0" | tar -xz -C "\$tmp"
sh "\$tmp/$name/setup.sh" "\$base"
# Earlier versions of this file kept the bundle here and linked into it; setup.sh replaced those links.
rm -rf "\$base/$name" 2>/dev/null || echo "Could not remove \$base/$name yet (files in use); remove it later."
exit 0
__ARCHIVE__
HEADER
  cat "$work/$name.tar.gz"
} >"$CURDIR/$installer"
chmod 0755 "$CURDIR/$installer"
echo "Built $CURDIR/$installer ($(ls "$root/skills" | wc -l | tr -d ' ') skills and plugins, $(ls "$root/agents" | wc -l | tr -d ' ') agents)"

if [[ -n "$upload_tag" ]]; then
  gh release upload "$upload_tag" "$CURDIR/$installer" --clobber
  echo "Uploaded to release $upload_tag"
fi
