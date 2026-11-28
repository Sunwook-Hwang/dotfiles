#!/usr/bin/env bash
# Build claude-skills-offline.tar.gz for a machine without internet access: the Claude Code skills in
# ~/.claude/skills, the skills and agents of the Claude plugins install_agent_tools.sh installs, GSD's gsd-core
# files and agents, and this repository's CLAUDE.md. Plugin skills and agents become ordinary skills and agents.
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
source "$CURDIR/agents/sources.sh"
CLAUDE_DIR="${CLAUDE_CONFIG_DIR:-$HOME/.claude}"
PLUGINS=(superpowers pstack compound-engineering code-simplifier)
name=claude-skills-offline
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
root="$work/$name"

# Copies skill $1 from the first upstream skills source that has it.
fetch_skill() {
  local source repository branch path checkout
  for source in "$SUPERPOWERS_SKILLS_SOURCE" "$ANTHROPIC_SKILLS_SOURCE" "$COMPOUND_SKILLS_SOURCE"; do
    repository=${source%%/tree/*}
    branch=${source#*/tree/}
    path=${branch#*/}
    branch=${branch%%/*}
    checkout="$work/upstream/${repository##*/}"
    [[ -d "$checkout" ]] || git clone --quiet --depth 1 --branch "$branch" "$repository" "$checkout"
    if [[ -d "$checkout/$path/$1" ]]; then
      cp -R "$checkout/$path/$1" "$root/skills/"
      echo "Fetched broken skill link $1 from $source"
      return
    fi
  done
  echo "Skipping broken skill link not found upstream: $1" >&2
}

# Prints the cache directory of the Claude plugin named $1 at the version installed_plugins.json records.
plugin_dir() {
  node -e 'const [name, file] = process.argv.slice(1);
    const plugins = JSON.parse(require("fs").readFileSync(file, "utf8")).plugins;
    const id = Object.keys(plugins).find((key) => key.split("@")[0] === name);
    if (!id) throw new Error(`Claude plugin not installed: ${name}`);
    console.log(`${id.split("@")[1]}/${name}/${plugins[id][0].version}`);' "$1" "$CLAUDE_DIR/plugins/installed_plugins.json"
}

# Skills are often links into ~/.agents/skills; copy their contents and re-fetch broken links.
# synced holds claude.ai account skills, which Claude Code syncs itself.
mkdir -p "$root/skills" "$root/agents"
for skill in "$CLAUDE_DIR/skills"/*; do
  if [[ "${skill##*/}" == synced ]]; then
    continue
  elif [[ -e "$skill" ]]; then
    cp -RL "$skill" "$root/skills/"
  else
    fetch_skill "${skill##*/}"
  fi
done

# A plugin skill replaces a same-named skill from ~/.claude/skills, since the plugin copy is the newer one.
collisions=()
for plugin in "${PLUGINS[@]}"; do
  dir="$CLAUDE_DIR/plugins/cache/$(plugin_dir "$plugin")"
  for skill in "$dir"/skills/*/; do
    [[ -d "$skill" ]] || continue
    skill=${skill%/}
    if [[ -e "$root/skills/${skill##*/}" ]]; then
      collisions+=("${skill##*/}")
      rm -rf "${root:?}/skills/${skill##*/}"
    fi
    cp -R "$skill" "$root/skills/"
  done
  if [[ -d "$dir/agents" ]]; then cp "$dir"/agents/*.md "$root/agents/"; fi
  # ce-help answers from these guide pages, which it would otherwise fetch from GitHub.
  if [[ "$plugin" == compound-engineering ]]; then
    mkdir -p "$root/skills/ce-help/docs"
    cp -R "$dir/docs/guides" "$dir/docs/install" "$root/skills/ce-help/docs/"
  fi
  echo "Bundled $plugin ${dir##*/}"
done
[[ "${#collisions[@]}" -eq 0 ]] || echo "Plugin skills replaced same-named skills: ${collisions[*]}"

# Outside a plugin its skills and agents have no plugin: prefix, so drop it where it names a bundled one.
{ grep -rlIE '(superpowers|pstack|compound-engineering|code-simplifier):[a-z]' "$root/skills" "$root/agents" || true; } |
  while read -r file; do
    ROOT=$root perl -pi -e 's{\b(?:superpowers|pstack|compound-engineering|code-simplifier):([a-z0-9-]+)}{-e "$ENV{ROOT}/skills/$1" || -e "$ENV{ROOT}/agents/$1.md" ? $1 : $&}ge' "$file"
  done
# pstack names its scripts as <plugin>/skills/...; the skills now sit in the Claude config directory.
{ grep -rlIF '<plugin>/skills/' "$root/skills" || true; } | while read -r file; do
  perl -pi -e 's{<plugin>/skills/}{\${CLAUDE_CONFIG_DIR:-\$HOME/.claude}/skills/}g' "$file"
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
# Leave out macOS extended attributes and the local owner name.
tar -C "$work" --no-xattrs --uid 0 --gid 0 --uname root --gname root -czf "$CURDIR/$name.tar.gz" "$name"
(cd "$CURDIR" && shasum -a 256 "$name.tar.gz" >"$name.tar.gz.sha256")
echo "Built $CURDIR/$name.tar.gz ($(ls "$root/skills" | wc -l | tr -d ' ') skills, $(ls "$root/agents" | wc -l | tr -d ' ') agents)"

if [[ -n "$upload_tag" ]]; then
  gh release upload "$upload_tag" "$CURDIR/$name.tar.gz" "$CURDIR/$name.tar.gz.sha256" --clobber
  echo "Uploaded to release $upload_tag"
fi
