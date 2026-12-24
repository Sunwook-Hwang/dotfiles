#!/usr/bin/env bash
# Online, user-scoped installation; ordinary dotfiles linking stays offline.
set -euo pipefail

CURDIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "$CURDIR/source/agent_tools.sh"
export PATH="$HOME/.local/bin:$HOME/.gemini/bin:$PATH"

install_codex=false
install_claude=false
install_antigravity=false
install_opencode=false
opencode_dir="${XDG_CONFIG_HOME:-$HOME/.config}/opencode"
if [[ "$#" -eq 0 ]]; then
  # Install for the agents this machine has; a missing one must not stop the others.
  if command -v "${CODEX_BIN:-codex}" >/dev/null 2>&1; then install_codex=true; else echo "Codex CLI not found; skipping Codex." >&2; fi
  if command -v "${CLAUDE_BIN:-claude}" >/dev/null 2>&1; then install_claude=true; else echo "Claude CLI not found; skipping Claude Code." >&2; fi
  if command -v agy >/dev/null 2>&1 || [[ -d "$HOME/.gemini/antigravity" || -d "$HOME/.gemini/config" ]]; then
    install_antigravity=true
  fi
  if command -v opencode >/dev/null 2>&1 || [[ -d "$opencode_dir" ]]; then
    install_opencode=true
  else
    echo "OpenCode not found; skipping it. Use --opencode to install for it anyway." >&2
  fi
  if ! "$install_codex" && ! "$install_claude" && ! "$install_antigravity" && ! "$install_opencode"; then
    echo "No supported agent found. Name one, for example --opencode." >&2
    exit 1
  fi
fi
for option in "$@"; do
  case "$option" in
  --codex) install_codex=true ;;
  --claude) install_claude=true ;;
  --antigravity) install_antigravity=true ;;
  --opencode) install_opencode=true ;;
  *) echo "Usage: $0 [--codex] [--claude] [--antigravity] [--opencode]" >&2; exit 1 ;;
  esac
done
runtimes=()
skill_agents=()
if "$install_codex"; then runtimes+=(codex); skill_agents+=(codex); fi
if "$install_claude"; then runtimes+=(claude); skill_agents+=(claude-code); fi
[[ "${EUID:-$(id -u)}" -ne 0 ]] || { echo "Run this script as your normal user, without sudo." >&2; exit 1; }

backup=""
backup_setting() {
  local runtime="$1" config="$2"
  if [[ ! -e "$config" ]]; then
    [[ ! -L "$config" ]] || { echo "Broken settings link: $config" >&2; return 1; }
    return 0
  fi
  if [[ -z "$backup" ]]; then
    mkdir -p "$HOME/.backup_dotfiles"
    backup="$(mktemp -d "$HOME/.backup_dotfiles/$(date +%Y%m%d%H%M%S).XXXXXX")/agent-tools"
  fi
  mkdir -p "$backup/$runtime"
  cp -L "$config" "$backup/$runtime/.copying"
  cmp -s "$config" "$backup/$runtime/.copying" || { echo "Backup verification failed: $config" >&2; return 1; }
  mv "$backup/$runtime/.copying" "$backup/$runtime/${config##*/}"
  echo "Backed up $config -> $backup/$runtime/${config##*/}"
}

install_guidance() {
  local runtime="$1" source="$2" target="$3" staged
  if [[ -f "$target" && "$(cat "$target")" == *"$(cat "$source")"* ]]; then
    echo "Karpathy guidance already installed: $target"
    return
  fi
  mkdir -p "$(dirname "$target")"
  if [[ -e "$target" || -L "$target" ]]; then
    backup_setting "$runtime" "$target"
    staged=$(mktemp "$(dirname "$target")/.guidance.XXXXXX")
    # Keep the user's own text, which ends where an older copy of this guidance starts at its title line.
    awk -v title="$(head -n 1 "$source")" '$0 == title { exit } /^[[:space:]]*$/ { blank = blank $0 "\n"; next }
      { printf "%s%s\n", blank, $0; blank = "" }' "$backup/$runtime/${target##*/}" >"$staged" &&
      if grep -q '[^[:space:]]' "$staged"; then printf '\n\n' >>"$staged"; else : >"$staged"; fi &&
      cat "$source" >>"$staged" &&
      mv "$staged" "$target" || { rm -f "$staged"; return 1; }
  else
    ln -s "$source" "$target"
  fi
  echo "Installed Karpathy guidance: $target"
}

if "$install_codex"; then
  backup_setting codex "${CODEX_HOME:-$HOME/.codex}/config.toml"
  backup_setting codex "${CODEX_HOME:-$HOME/.codex}/config.local.toml"
  codex_dir="${CODEX_HOME:-$HOME/.codex}"
  codex_rules="$codex_dir/AGENTS.md"
  if [[ -f "$codex_dir/AGENTS.override.md" ]] && grep -q '[^[:space:]]' "$codex_dir/AGENTS.override.md"; then
    codex_rules="$codex_dir/AGENTS.override.md"
  fi
  install_guidance codex "$CURDIR/codex/.codex/AGENTS.md" "$codex_rules"
fi
if "$install_claude"; then
  backup_setting claude "${CLAUDE_CONFIG_DIR:-$HOME/.claude}/settings.json"
  backup_setting claude "${CLAUDE_CONFIG_DIR:-$HOME/.claude}/settings.local.json"
  install_guidance claude "$CURDIR/claude/.claude/CLAUDE.md" "${CLAUDE_CONFIG_DIR:-$HOME/.claude}/CLAUDE.md"
fi
if "$install_antigravity"; then
  backup_setting antigravity "$(antigravity_config_dir)/settings.json"
  backup_setting antigravity-cli "$HOME/.gemini/antigravity-cli/settings.json"
  backup_setting antigravity-config "$HOME/.gemini/config/config.json"
  install_guidance antigravity "$CURDIR/antigravity/.gemini/GEMINI.md" "$HOME/.gemini/GEMINI.md"
fi
if "$install_opencode"; then
  # OpenCode 2 reads only this file as global guidance, not ~/.claude/CLAUDE.md.
  install_guidance opencode "$CURDIR/opencode/.config/opencode/AGENTS.md" "$opencode_dir/AGENTS.md"
fi

for executable in node npm npx git python3; do
  command -v "$executable" >/dev/null 2>&1 || { echo "Required command not found: $executable" >&2; exit 1; }
done

SOURCE_DIR="$CURDIR/.source"
skills_state="${XDG_DATA_HOME:-$HOME/.local/share}/dotfiles-agent-tools/skills"

agent_skill_dir() {
  case "$1" in
  codex) printf '%s\n' "$HOME/.agents/skills" ;;
  claude-code) printf '%s\n' "${CLAUDE_CONFIG_DIR:-$HOME/.claude}/skills" ;;
  antigravity) printf '%s\n' "$HOME/.gemini/config/skills" ;;
  esac
}

skill_matches_selectors() {
  local name="$1"
  shift
  if [[ "$#" -eq 0 ]]; then
    return 0
  fi
  local sel
  for sel in "$@"; do
    [[ "$sel" == "*" || "$sel" == "$name" ]] && return 0
  done
  return 1
}

link_source_skill() {
  local src_path="$1" name="$2" agent="$3"
  local root link
  root="$(agent_skill_dir "$agent")"
  mkdir -p "$root"
  link="$root/$name"
  [[ -L "$link" && "$(readlink "$link")" == "$src_path" ]] && return 0
  rm -rf "$link"
  ln -s "$src_path" "$link"
}

# Succeeds when some of the given agents lack the skill link into .source/ or have an older
# upstream commit, and lists them in outdated_agents. Usage: skills_outdated SKILL SOURCE AGENT...
skills_outdated() {
  local name=$1 source=$2 agent dir
  shift 2
  local kind=tree
  [[ "$source" != */blob/* ]] || kind=blob
  local repository=${source%%/$kind/*} branch=${source#*/$kind/}
  skills_commit=$(git ls-remote "$repository" "refs/heads/${branch%%/*}" | cut -f1)
  [[ -n "$skills_commit" ]] || { echo "Could not read the latest commit of $repository." >&2; exit 1; }
  outdated_agents=()
  for agent in "$@"; do
    dir="$(agent_skill_dir "$agent")"
    if [[ -L "$dir/$name" && "$(readlink "$dir/$name")" == "$SOURCE_DIR"/* && "$(cat "$skills_state/$agent/$name" 2>/dev/null)" == "$skills_commit" ]]; then
      continue
    fi
    outdated_agents+=("$agent")
  done
  if [[ "${#outdated_agents[@]}" -eq 0 ]]; then
    echo "$name skills are already up to date."
    return 1
  fi
}

# Records the commit that skills_outdated found for the agents it listed.
skills_synced() {
  local agent
  for agent in "${outdated_agents[@]}"; do
    mkdir -p "$skills_state/$agent"
    printf '%s\n' "$skills_commit" >"$skills_state/$agent/$1"
  done
}

# Syncs AGENT_SKILLS entries into dotfiles/.source/<marker> and links them into each runtime.
# Usage: install_skills AGENT...
install_skills() {
  mkdir -p "$SOURCE_DIR"
  local entry marker targets source rest agent kind repo_url branch subpath repo_dir src_root skill_dir sname blob_dir
  local -a selectors wanted
  for entry in "${AGENT_SKILLS[@]}"; do
    read -r marker targets source rest <<<"$entry"
    selectors=()
    if [[ -n "$rest" ]]; then
      read -ra selectors <<<"$rest"
    fi
    wanted=()
    for agent in "$@"; do
      if [[ "$targets" == all || ",$targets," == *",$agent,"* ]]; then
        wanted+=("$agent")
      fi
    done
    [[ "${#wanted[@]}" -gt 0 ]] || continue
    skills_outdated "$marker" "$source" "${wanted[@]}" || continue

    kind=tree
    [[ "$source" != */blob/* ]] || kind=blob
    repo_url="${source%%/$kind/*}.git"
    branch="${source#*/$kind/}"
    subpath=""
    if [[ "$branch" == */* ]]; then
      subpath="${branch#*/}"
      branch="${branch%%/*}"
    fi

    repo_dir="$SOURCE_DIR/$marker"
    if [[ -d "$repo_dir/.git" ]]; then
      git -C "$repo_dir" fetch --depth 1 --quiet origin "$branch"
      git -C "$repo_dir" reset --hard --quiet FETCH_HEAD
    else
      rm -rf "$repo_dir"
      git clone --depth 1 --branch "$branch" --quiet "$repo_url" "$repo_dir"
    fi

    src_root="$repo_dir${subpath:+/$subpath}"
    if [[ "$kind" == blob && -f "$src_root" ]]; then
      # A Claude agent file becomes a skill: same name, description and body, minus its model.
      blob_dir="$SOURCE_DIR/.generated/$marker"
      rm -rf "$blob_dir"
      mkdir -p "$blob_dir"
      awk '/^---$/ { fences++ } !(fences == 1 && /^model:/)' "$src_root" >"$blob_dir/SKILL.md"
      for agent in "${outdated_agents[@]}"; do
        link_source_skill "$blob_dir" "$marker" "$agent"
      done
    elif [[ -f "$src_root/SKILL.md" ]]; then
      if skill_matches_selectors "$marker" "${selectors[@]+"${selectors[@]}"}"; then
        for agent in "${outdated_agents[@]}"; do
          link_source_skill "$src_root" "$marker" "$agent"
        done
      fi
    else
      for skill_dir in "$src_root"/* "$src_root/skills"/* "$src_root/.claude/skills"/*; do
        [[ -d "$skill_dir" && -f "$skill_dir/SKILL.md" ]] || continue
        sname="${skill_dir##*/}"
        skill_matches_selectors "$sname" "${selectors[@]+"${selectors[@]}"}" || continue
        for agent in "${outdated_agents[@]}"; do
          link_source_skill "$skill_dir" "$sname" "$agent"
        done
      done
    fi
    echo "Synced $marker ($skills_commit) -> $repo_dir"
    skills_synced "$marker"
  done
}

# Installs the plugin in folder $3 of GitHub repository $2, named $1, for Antigravity.
install_antigravity_plugin() {
  local name=$1 repository=$2 subdir=$3 commit checkout
  if ! command -v agy >/dev/null 2>&1; then
    echo "Warning: agy CLI not found; skipping $name plugin install for Antigravity." >&2
    return 0
  fi
  # agy installs plugins only from a local directory, so install from a fresh clone.
  commit=$(git ls-remote "https://github.com/$repository" HEAD | cut -f1)
  [[ -n "$commit" ]] || { echo "Could not read the latest commit of $repository." >&2; exit 1; }
  if [[ -d "$HOME/.gemini/config/plugins/$name" &&
    "$(cat "$skills_state/antigravity/$name-plugin" 2>/dev/null)" == "$commit" ]]; then
    echo "$name plugin is already up to date."
  else
    checkout=$(mktemp -d)
    git clone --quiet --depth 1 "https://github.com/$repository" "$checkout"
    agy plugin install "$checkout/$subdir"
    rm -rf "$checkout"
    mkdir -p "$skills_state/antigravity"
    printf '%s\n' "$commit" >"$skills_state/antigravity/$name-plugin"
  fi
}

install_antigravity_plugins() {
  install_antigravity_plugin pstack "$PSTACK_REPOSITORY" plugins/pstack
  install_antigravity_token_economizer
  echo "Start a new Antigravity chat to load the installed skills."
}

# Builds upstream's self-contained TokenEconomizer plugin, a marketplace all three runtimes install from,
# into .source/.generated/tokeneconomizer. The plugin in the repository itself links to code outside its folder.
build_token_economizer() {
  local repo_dir="$SOURCE_DIR/tokeneconomizer"
  token_economizer_dir="$SOURCE_DIR/.generated/tokeneconomizer"
  token_economizer_commit=$(git ls-remote "https://github.com/$TOKEN_ECONOMIZER_REPOSITORY" HEAD | cut -f1)
  [[ -n "$token_economizer_commit" ]] || { echo "Could not read the latest commit of $TOKEN_ECONOMIZER_REPOSITORY." >&2; exit 1; }
  if [[ -d "$token_economizer_dir/tokeneconomizer" &&
    "$(cat "$skills_state/tokeneconomizer" 2>/dev/null)" == "$token_economizer_commit" ]]; then
    echo "TokenEconomizer is already up to date."
    return
  fi
  if [[ -d "$repo_dir/.git" ]]; then
    git -C "$repo_dir" fetch --depth 1 --quiet origin HEAD
    git -C "$repo_dir" reset --hard --quiet FETCH_HEAD
  else
    rm -rf "$repo_dir"
    git clone --quiet --depth 1 "https://github.com/$TOKEN_ECONOMIZER_REPOSITORY.git" "$repo_dir"
  fi
  python3 "$repo_dir/scripts/build_plugin.py" --out "$token_economizer_dir"
  mkdir -p "$skills_state"
  printf '%s\n' "$token_economizer_commit" >"$skills_state/tokeneconomizer"
}

# Codex and Antigravity copy the plugin, and its version stays the same between commits, so they
# reinstall it when upstream has a new commit. Claude Code reads it from the built folder.
token_economizer_outdated() {
  [[ "$(cat "$skills_state/$1/tokeneconomizer-plugin" 2>/dev/null)" != "$token_economizer_commit" ]]
}

token_economizer_synced() {
  mkdir -p "$skills_state/$1"
  printf '%s\n' "$token_economizer_commit" >"$skills_state/$1/tokeneconomizer-plugin"
}

install_antigravity_token_economizer() {
  if ! command -v agy >/dev/null 2>&1; then
    echo "Warning: agy CLI not found; skipping TokenEconomizer plugin install for Antigravity." >&2
    return 0
  fi
  if [[ -d "$HOME/.gemini/config/plugins/tokeneconomizer" ]] && ! token_economizer_outdated antigravity; then
    echo "TokenEconomizer plugin is already up to date."
    return
  fi
  agy plugin install "$token_economizer_dir/tokeneconomizer"
  token_economizer_synced antigravity
}

# Links a plugin's OpenCode entry file into OpenCode's plugin folder, which OpenCode loads by itself.
# Usage: link_opencode_plugin NAME ENTRY_FILE
link_opencode_plugin() {
  local name=$1 entry=$2 config
  local link="$opencode_dir/plugins/$name.${entry##*.}"
  [[ -f "$entry" ]] || { echo "OpenCode entry file of $name not found: $entry" >&2; exit 1; }
  if [[ -e "$link" && ! -L "$link" ]]; then
    echo "Warning: $link is not a link; keeping it." >&2
    return 0
  fi
  # A plugin that is also listed in the settings would load twice and run its hooks twice.
  for config in "$opencode_dir/opencode.json" "$opencode_dir/opencode.jsonc"; do
    if grep -qsE "\"$name(@[^\"]*)?\"" "$config"; then
      echo "Warning: $config already names $name; not linking a second copy." >&2
      rm -f "$link"
      return 0
    fi
  done
  mkdir -p "$opencode_dir/plugins"
  ln -sfn "$entry" "$link"
  echo "Linked OpenCode plugin $name -> $entry"
}

# Clones or updates GitHub repository $2 in .source/$1.
sync_source_repository() {
  local dest="$SOURCE_DIR/$1"
  if [[ -d "$dest/.git" ]]; then
    git -C "$dest" fetch --depth 1 --quiet origin HEAD
    git -C "$dest" reset --hard --quiet FETCH_HEAD
  else
    rm -rf "$dest"
    git clone --quiet --depth 1 "https://github.com/$2.git" "$dest"
  fi
}

# OpenCode reads plain skills from ~/.agents/skills. These plugins add their own skills and hooks.
install_opencode_plugins() {
  mkdir -p "$SOURCE_DIR"
  sync_source_repository superpowers "$SUPERPOWERS_REPOSITORY"
  link_opencode_plugin superpowers "$SOURCE_DIR/superpowers/.opencode/plugins/superpowers.js"
  sync_source_repository compound-engineering "$COMPOUND_REPOSITORY"
  link_opencode_plugin compound-engineering "$SOURCE_DIR/compound-engineering/.opencode/plugins/compound-engineering.js"
  link_opencode_plugin tokeneconomizer "$token_economizer_dir/tokeneconomizer/opencode/tokeneconomizer.ts"
  sync_source_repository pstack "$PSTACK_REPOSITORY"
  link_opencode_plugin pstack "$CURDIR/source/opencode_pstack.js"
  install_opencode_gsd "$opencode_dir" "$SOURCE_DIR/.generated/gsd-opencode"
  echo "Restart OpenCode to load the installed plugins."
}

install_awesome_design_md() {
  local dest="$SOURCE_DIR/awesome-design-md"
  local commit
  commit=$(git ls-remote "https://github.com/$AWESOME_DESIGN_MD_REPOSITORY" HEAD | cut -f1)
  [[ -n "$commit" ]] || { echo "Could not read the latest commit of $AWESOME_DESIGN_MD_REPOSITORY." >&2; exit 1; }
  mkdir -p "$SOURCE_DIR" "$skills_state"
  if [[ -d "$dest/design-md" && -f "$dest/SKILL.md" && "$(cat "$skills_state/awesome-design-md" 2>/dev/null)" == "$commit" ]]; then
    echo "awesome-design-md is already up to date."
  else
    if [[ -d "$dest/.git" ]]; then
      git -C "$dest" fetch --depth 1 --quiet origin
      git -C "$dest" reset --hard --quiet FETCH_HEAD
    else
      rm -rf "$dest"
      git clone --quiet --depth 1 "https://github.com/$AWESOME_DESIGN_MD_REPOSITORY.git" "$dest"
    fi
    cat >"$dest/SKILL.md" <<'EOF'
---
name: awesome-design-md
description: >-
  Use when the user wants to apply a brand design system (DESIGN.md from
  VoltAgent/awesome-design-md) to a project or UI — including Korean requests
  like 디자인 시스템 적용, DESIGN.md, 브랜드 스타일, Linear 스타일, Stripe 스타일.
---

# awesome-design-md

Local curated brand `DESIGN.md` templates live in `design-md/<brand>/DESIGN.md` inside this skill directory.

1. List available brands with `ls <skill_dir>/design-md`.
2. Copy the chosen brand's `<skill_dir>/design-md/<brand>/DESIGN.md` into the project root as `./DESIGN.md` (or read it directly).
3. Follow its exact color tokens, typography, spacing, and component rules when building or styling UI.
EOF
    if [[ -d "$dest/.git/info" ]] && ! grep -qxF "SKILL.md" "$dest/.git/info/exclude" 2>/dev/null; then
      printf '\nSKILL.md\n' >>"$dest/.git/info/exclude"
    fi
    printf '%s\n' "$commit" >"$skills_state/awesome-design-md"
    echo "Synced awesome-design-md ($commit) -> $dest"
  fi
  local agent
  for agent in codex claude-code antigravity; do
    link_source_skill "$dest" "awesome-design-md" "$agent"
  done
  if [[ -d "$HOME/.agents/awesome-design-md" ]]; then
    rm -rf "$HOME/.agents/awesome-design-md"
  fi
}

# Succeeds when AGENT_SKILLS still gives skill $1 from .source/$2 to agent $3.
skill_is_listed() {
  local name=$1 source_name=$2 agent=$3 entry marker targets source rest
  local -a selectors
  [[ "$source_name" != awesome-design-md ]] || return 0
  for entry in "${AGENT_SKILLS[@]}"; do
    read -r marker targets source rest <<<"$entry"
    [[ "$marker" == "$source_name" ]] || continue
    [[ "$targets" == all || ",$targets," == *",$agent,"* ]] || return 1
    selectors=()
    if [[ -n "$rest" ]]; then read -ra selectors <<<"$rest"; fi
    skill_matches_selectors "$name" "${selectors[@]+"${selectors[@]}"}"
    return
  done
  return 1
}

# Removes what earlier runs installed and the lists no longer name: skill links into this
# checkout's .source/, and RETIRED_PLUGINS. Anything installed another way stays.
remove_unlisted_tools() {
  local agent link target plugin name marketplace list
  for agent in codex claude-code antigravity; do
    for link in "$(agent_skill_dir "$agent")"/*; do
      [[ -L "$link" ]] || continue
      target=$(readlink "$link")
      [[ "$target" == "$SOURCE_DIR"/* ]] || continue
      target=${target#"$SOURCE_DIR"/}
      target=${target#.generated/}
      skill_is_listed "${link##*/}" "${target%%/*}" "$agent" && continue
      rm -f "$link"
      echo "Removed unlisted skill $link"
    done
  done
  for plugin in "${RETIRED_PLUGINS[@]}"; do
    name=${plugin%@*} marketplace=${plugin#*@}
    if "$install_claude"; then
      list=$("$CLAUDE_BIN" plugin list --json)
      if [[ "$list" == *"\"$plugin\""* ]]; then
        "$CLAUDE_BIN" plugin uninstall "$plugin" --scope user || echo "Warning: could not remove $plugin from Claude Code." >&2
        "$CLAUDE_BIN" plugin marketplace remove "$marketplace" || true
      fi
    fi
    if "$install_codex"; then
      list=$("$CODEX_BIN" plugin list --disable remote_plugin --json 2>/dev/null) || list=$("$CODEX_BIN" plugin list --json)
      if [[ "$list" == *"\"$plugin\""* ]]; then
        "$CODEX_BIN" plugin remove "$plugin" || echo "Warning: could not remove $plugin from Codex." >&2
        "$CODEX_BIN" plugin marketplace remove "$marketplace" || true
      fi
    fi
    if "$install_antigravity" && [[ -d "$HOME/.gemini/config/plugins/$name" ]] && command -v agy >/dev/null 2>&1; then
      agy plugin uninstall "$name" || echo "Warning: could not remove $name from Antigravity." >&2
    fi
    rm -f "$skills_state/antigravity/$name-plugin"
    for link in "$opencode_dir/plugins/$name".*; do
      if [[ -L "$link" && "$(readlink "$link")" == "$CURDIR"/* ]]; then
        rm -f "$link"
        echo "Removed OpenCode plugin $link"
      fi
    done
    rm -rf "${SOURCE_DIR:?}/$name"
  done
}

clean_broken_skill_links() {
  local dir
  for dir in "$@"; do
    if [[ -d "$dir" ]]; then find "$dir" -maxdepth 1 -type l ! -exec test -e {} \; -print -delete; fi
  done
}

node -e 'if (Number(process.versions.node.split(".")[0]) < 24) { console.error("GSD Core requires Node.js 24 or newer."); process.exit(1); }'

if ! "$install_codex" && ! "$install_claude"; then
  if "$install_antigravity"; then skill_agents+=(antigravity); fi
  # OpenCode reads the same skill folder as Codex.
  if "$install_opencode"; then skill_agents+=(codex); fi
  install_skills "${skill_agents[@]}"
  remove_unlisted_tools
  clean_broken_skill_links "$HOME/.gemini/config/skills" "$HOME/.agents/skills"
  build_token_economizer
  if "$install_antigravity"; then
    install_gsd --antigravity
    install_antigravity_plugins
  fi
  if "$install_opencode"; then install_opencode_plugins; fi
  install_awesome_design_md
  link_local_skills "$CURDIR" "$HOME"
  exit 0
fi

CODEX_BIN="${CODEX_BIN:-codex}"
CLAUDE_BIN="${CLAUDE_BIN:-claude}"
for runtime in "${runtimes[@]}"; do
  if [[ "$runtime" == codex ]]; then executable="$CODEX_BIN"; else executable="$CLAUDE_BIN"; fi
  command -v "$executable" >/dev/null 2>&1 || { echo "$runtime CLI not found: $executable. Install it or select the other runtime." >&2; exit 1; }
done

if "$install_antigravity"; then skill_agents+=(antigravity); fi
if "$install_opencode" && ! "$install_codex"; then skill_agents+=(codex); fi
install_skills "${skill_agents[@]}"
remove_unlisted_tools
build_token_economizer

# Prints the installed plugin IDs named $1 from a plugin list JSON on stdin.
installed_plugins() {
  node -e 'const data = JSON.parse(require("fs").readFileSync(0, "utf8"));
    const plugins = Array.isArray(data) ? data : data.installed;
    if (!Array.isArray(plugins)) throw new Error("Invalid plugin list");
    for (const p of plugins) {
      const id = p.pluginId || p.id || "";
      if (p.installed !== false && id.split("@")[0] === process.argv[1]) console.log(id);
    }' "$1"
}

# Keeps exactly one Claude plugin named $1, the one with ID $2: installs or updates
# it and uninstalls copies of $1 from other marketplaces, whose hooks would run twice.
claude_plugin() {
  local ids id
  ids=$("$CLAUDE_BIN" plugin list --json | installed_plugins "$1")
  while read -r id; do
    [[ -z "$id" || "$id" == "$2" ]] || "$CLAUDE_BIN" plugin uninstall "$id" --scope user
  done <<<"$ids"
  if grep -qxF "$2" <<<"$ids"; then
    "$CLAUDE_BIN" plugin update "$2" --scope user
  else
    "$CLAUDE_BIN" plugin install "$2" --scope user
  fi
}

for runtime in "${runtimes[@]}"; do
  if [[ "$runtime" == codex ]]; then
    # Older runs copied Code Simplifier here; it now comes from AGENT_SKILLS in ~/.agents/skills.
    old_simplifier="${CODEX_HOME:-$HOME/.codex}/skills/code-simplifier"
    if [[ -e "$old_simplifier/SKILL.md" ]]; then
      backup_setting codex/code-simplifier "$old_simplifier/SKILL.md"
      rm -rf "$old_simplifier"
    fi
    # Codex has no plugin update command; its remote marketplace copy is kept.
    # Disable remote_plugin when listing so Codex does not download the ~130 MB remote catalog.
    if ! plugins=$("$CODEX_BIN" plugin list --disable remote_plugin --json 2>/dev/null) || [[ -z "$plugins" ]]; then
      plugins=$("$CODEX_BIN" plugin list --json)
    fi
    superpowers=$(installed_plugins superpowers <<<"$plugins")
    if [[ -z "$superpowers" ]]; then
      for cached_superpowers in "${CODEX_HOME:-$HOME/.codex}"/plugins/cache/*/superpowers; do
        if [[ -d "$cached_superpowers" ]]; then
          superpowers="$cached_superpowers"
          break
        fi
      done
    fi
    if [[ -n "$superpowers" ]]; then
      echo "Codex Superpowers already installed; preserving it."
    elif output=$("$CODEX_BIN" plugin add "$SUPERPOWERS_CODEX_PLUGIN" 2>&1); then
      printf '%s\n' "$output"
    else
      status=$?
      case "$output" in
        *"authentication required for remote plugin catalog"*)
          echo "Installing Superpowers from its public Git marketplace."
          "$CODEX_BIN" plugin marketplace add obra/superpowers
          "$CODEX_BIN" plugin add superpowers@superpowers-dev
          ;;
        *) printf '%s\n' "$output" >&2; exit "$status" ;;
      esac
    fi
    # A marketplace from an older run is pinned to a commit; replace it to follow upstream.
    snapshot="${CODEX_HOME:-$HOME/.codex}/.tmp/marketplaces/compound-engineering-plugin"
    before=$(git -C "$snapshot" rev-parse HEAD 2>/dev/null || true)
    if ! "$CODEX_BIN" plugin marketplace add "$COMPOUND_REPOSITORY"; then
      "$CODEX_BIN" plugin marketplace remove compound-engineering-plugin
      "$CODEX_BIN" plugin marketplace add "$COMPOUND_REPOSITORY"
    fi
    "$CODEX_BIN" plugin marketplace upgrade compound-engineering-plugin
    compound=$(installed_plugins compound-engineering <<<"$plugins")
    if [[ -z "$compound" ||
      "$(git -C "$snapshot" rev-parse HEAD 2>/dev/null || true)" != "$before" ]]; then
      "$CODEX_BIN" plugin add compound-engineering@compound-engineering-plugin
    fi
    snapshot="${CODEX_HOME:-$HOME/.codex}/.tmp/marketplaces/pstack-claude"
    before=$(git -C "$snapshot" rev-parse HEAD 2>/dev/null || true)
    if ! "$CODEX_BIN" plugin marketplace add "$PSTACK_REPOSITORY"; then
      "$CODEX_BIN" plugin marketplace remove pstack-claude
      "$CODEX_BIN" plugin marketplace add "$PSTACK_REPOSITORY"
    fi
    "$CODEX_BIN" plugin marketplace upgrade pstack-claude
    pstack=$(installed_plugins pstack <<<"$plugins")
    if [[ -z "$pstack" ||
      "$(git -C "$snapshot" rev-parse HEAD 2>/dev/null || true)" != "$before" ]]; then
      "$CODEX_BIN" plugin add "$PSTACK_PLUGIN"
    fi
    "$CODEX_BIN" plugin marketplace add "$token_economizer_dir"
    if [[ -z "$(installed_plugins tokeneconomizer <<<"$plugins")" ]] || token_economizer_outdated codex; then
      "$CODEX_BIN" plugin add "$TOKEN_ECONOMIZER_PLUGIN"
      token_economizer_synced codex
    fi
  else
    "$CLAUDE_BIN" plugin marketplace add anthropics/claude-plugins-official --scope user
    "$CLAUDE_BIN" plugin marketplace update claude-plugins-official
    claude_plugin superpowers "$SUPERPOWERS_CLAUDE_PLUGIN"
    claude_plugin code-simplifier "$CODE_SIMPLIFIER_CLAUDE_PLUGIN"
    # A marketplace from an older run is a local checkout of one commit; replace it to follow upstream.
    if ! "$CLAUDE_BIN" plugin marketplace add "$COMPOUND_REPOSITORY" --scope user; then
      "$CLAUDE_BIN" plugin marketplace remove compound-engineering-plugin
      "$CLAUDE_BIN" plugin marketplace add "$COMPOUND_REPOSITORY" --scope user
    fi
    "$CLAUDE_BIN" plugin marketplace update compound-engineering-plugin
    claude_plugin compound-engineering compound-engineering@compound-engineering-plugin
    "$CLAUDE_BIN" plugin marketplace add "$PSTACK_REPOSITORY" --scope user
    "$CLAUDE_BIN" plugin marketplace update pstack-claude
    claude_plugin pstack "$PSTACK_PLUGIN"
    "$CLAUDE_BIN" plugin marketplace add "$IM_NOT_AI_REPOSITORY" --scope user
    "$CLAUDE_BIN" plugin marketplace update im-not-ai
    claude_plugin humanize-korean "$IM_NOT_AI_CLAUDE_PLUGIN"
    "$CLAUDE_BIN" plugin marketplace add "$token_economizer_dir" --scope user
    claude_plugin tokeneconomizer "$TOKEN_ECONOMIZER_PLUGIN"
  fi
done
# Skill links whose target was removed only add errors to the skill list.
clean_broken_skill_links "$HOME/.agents/skills" "${CODEX_HOME:-$HOME/.codex}/skills" "${CLAUDE_CONFIG_DIR:-$HOME/.claude}/skills" "$HOME/.gemini/config/skills"
gsd_runtimes=("${runtimes[@]}")
if "$install_antigravity"; then gsd_runtimes+=(antigravity); fi
install_gsd "${gsd_runtimes[@]/#/--}"

if "$install_antigravity"; then
  install_antigravity_plugins
fi
if "$install_opencode"; then
  install_opencode_plugins
fi
install_awesome_design_md
link_local_skills "$CURDIR" "$HOME"
echo "Agent tools installed."
echo "Start a new Codex or Claude Code session to load the new tools."
