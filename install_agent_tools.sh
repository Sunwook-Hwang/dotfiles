#!/usr/bin/env bash
# Online, user-scoped installation; ordinary dotfiles linking stays offline.
set -euo pipefail

CURDIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "$CURDIR/source/agent_tools.sh"
export PATH="$HOME/.local/bin:$HOME/.gemini/bin:$PATH"

install_codex=false
install_claude=false
install_antigravity=false
if [[ "$#" -eq 0 ]]; then
  install_codex=true
  install_claude=true
  if command -v agy >/dev/null 2>&1 || [[ -d "$HOME/.gemini/antigravity" || -d "$HOME/.gemini/config" ]]; then
    install_antigravity=true
  fi
fi
for option in "$@"; do
  case "$option" in
  --codex) install_codex=true ;;
  --claude) install_claude=true ;;
  --antigravity) install_antigravity=true ;;
  *) echo "Usage: $0 [--codex] [--claude] [--antigravity]" >&2; exit 1 ;;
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

for executable in node npm npx git; do
  command -v "$executable" >/dev/null 2>&1 || { echo "Required command not found: $executable" >&2; exit 1; }
done

skills_state="${XDG_DATA_HOME:-$HOME/.local/share}/dotfiles-agent-tools/skills"

# Succeeds when some of the given agents lack the skill or have an older upstream
# commit, and lists them in outdated_agents. Usage: skills_outdated SKILL SOURCE AGENT...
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
    case "$agent" in
    codex) dir="$HOME/.agents/skills" ;;
    claude-code) dir="${CLAUDE_CONFIG_DIR:-$HOME/.claude}/skills" ;;
    antigravity) dir="$HOME/.gemini/config/skills" ;;
    esac
    if [[ -d "$dir/$name" && "$(cat "$skills_state/$agent/$name" 2>/dev/null)" == "$skills_commit" ]]; then continue; fi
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

# Installs the AGENT_SKILLS entries that one of the given agents lacks or has from an
# older upstream commit. Usage: install_skills AGENT...
install_skills() {
  local entry marker targets source rest agent skill src tmp
  local -a selectors wanted args shared copied
  for entry in "${AGENT_SKILLS[@]}"; do
    read -r marker targets source rest <<<"$entry"
    read -ra selectors <<<"$rest"
    wanted=()
    for agent in "$@"; do
      [[ "$targets" == all || ",$targets," == *",$agent,"* ]] && wanted+=("$agent")
    done
    [[ "${#wanted[@]}" -gt 0 ]] || continue
    skills_outdated "$marker" "$source" "${wanted[@]}" || continue
    src=$source tmp=""
    if [[ "$source" == */blob/*.md ]]; then
      # A Claude agent file becomes a skill: same name, description and body, minus its model.
      tmp=$(mktemp -d)
      mkdir "$tmp/$marker"
      curl -fsSL "$(sed -E 's#^https://github.com/([^/]+/[^/]+)/blob/#https://raw.githubusercontent.com/\1/#' <<<"$source")" |
        awk '/^---$/ { fences++ } !(fences == 1 && /^model:/)' >"$tmp/$marker/SKILL.md"
      src="$tmp/$marker"
    fi
    args=()
    for skill in ${selectors[@]+"${selectors[@]}"}; do args+=(--skill "$skill"); done
    shared=() copied=()
    for agent in "${outdated_agents[@]}"; do
      if [[ "$agent" == antigravity ]]; then copied+=(antigravity); else shared+=("$agent"); fi
    done
    # Antigravity reads ~/.gemini/config/skills, outside the shared ~/.agents store, so it gets copies.
    if [[ "${#shared[@]}" -gt 0 ]]; then
      DISABLE_TELEMETRY=1 npx --yes "skills@$SKILLS_VERSION" add "$src" ${args[@]+"${args[@]}"} --global --agent "${shared[@]}" --yes
    fi
    if [[ "${#copied[@]}" -gt 0 ]]; then
      DISABLE_TELEMETRY=1 npx --yes "skills@$SKILLS_VERSION" add "$src" ${args[@]+"${args[@]}"} --global --agent antigravity --copy --yes
    fi
    [[ -z "$tmp" ]] || rm -rf "$tmp"
    skills_synced "$marker"
  done
}

install_antigravity_pstack() {
  if ! command -v agy >/dev/null 2>&1; then
    echo "Warning: agy CLI not found; skipping pstack plugin install for Antigravity." >&2
    return 0
  fi
  # agy installs plugins only from a local directory, so install from a fresh clone.
  pstack_commit=$(git ls-remote "https://github.com/$PSTACK_REPOSITORY" HEAD | cut -f1)
  [[ -n "$pstack_commit" ]] || { echo "Could not read the latest commit of $PSTACK_REPOSITORY." >&2; exit 1; }
  if [[ -d "$HOME/.gemini/config/plugins/pstack" &&
    "$(cat "$skills_state/antigravity/pstack-plugin" 2>/dev/null)" == "$pstack_commit" ]]; then
    echo "pstack plugin is already up to date."
  else
    local checkout
    checkout=$(mktemp -d)
    git clone --quiet --depth 1 "https://github.com/$PSTACK_REPOSITORY" "$checkout"
    agy plugin install "$checkout/plugins/pstack"
    rm -rf "$checkout"
    mkdir -p "$skills_state/antigravity"
    printf '%s\n' "$pstack_commit" >"$skills_state/antigravity/pstack-plugin"
  fi
  echo "Start a new Antigravity chat to load the installed skills."
}

install_awesome_design_md() {
  local dest="$HOME/.agents/awesome-design-md"
  local commit
  commit=$(git ls-remote "https://github.com/$AWESOME_DESIGN_MD_REPOSITORY" HEAD | cut -f1)
  [[ -n "$commit" ]] || { echo "Could not read the latest commit of $AWESOME_DESIGN_MD_REPOSITORY." >&2; exit 1; }
  if [[ -d "$dest/design-md" && -f "$dest/SKILL.md" && "$(cat "$skills_state/awesome-design-md" 2>/dev/null)" == "$commit" ]]; then
    echo "awesome-design-md is already up to date."
  else
    local tmp
    tmp=$(mktemp -d)
    git clone --quiet --depth 1 "https://github.com/$AWESOME_DESIGN_MD_REPOSITORY" "$tmp/repo"
    rm -rf "$tmp/repo/.git"
    cat >"$tmp/repo/SKILL.md" <<'EOF'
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
    mkdir -p "$HOME/.agents" "$skills_state"
    rm -rf "$dest"
    mv "$tmp/repo" "$dest"
    rm -rf "$tmp"
    printf '%s\n' "$commit" >"$skills_state/awesome-design-md"
    echo "Synced awesome-design-md ($commit) -> $dest"
  fi
  local root link
  for root in "$HOME/.agents/skills" "${CLAUDE_CONFIG_DIR:-$HOME/.claude}/skills" "$HOME/.gemini/config/skills"; do
    mkdir -p "$root"
    link="$root/awesome-design-md"
    [[ -L "$link" && "$(readlink "$link")" == "$dest" ]] && continue
    rm -rf "$link"
    ln -s "$dest" "$link"
  done
}

clean_broken_skill_links() {
  local dir
  for dir in "$@"; do
    if [[ -d "$dir" ]]; then find "$dir" -maxdepth 1 -type l ! -exec test -e {} \; -print -delete; fi
  done
}

node -e 'if (Number(process.versions.node.split(".")[0]) < 24) { console.error("GSD Core requires Node.js 24 or newer."); process.exit(1); }'

if "$install_antigravity" && ! "$install_codex" && ! "$install_claude"; then
  install_skills antigravity
  clean_broken_skill_links "$HOME/.gemini/config/skills"
  install_gsd --antigravity
  install_antigravity_pstack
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
install_skills "${skill_agents[@]}"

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
    plugins=$("$CODEX_BIN" plugin list --json)
    superpowers=$(installed_plugins superpowers <<<"$plugins")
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
  fi
done
# Skill links whose target was removed only add errors to the skill list.
clean_broken_skill_links "$HOME/.agents/skills" "${CODEX_HOME:-$HOME/.codex}/skills" "${CLAUDE_CONFIG_DIR:-$HOME/.claude}/skills" "$HOME/.gemini/config/skills"
gsd_runtimes=("${runtimes[@]}")
if "$install_antigravity"; then gsd_runtimes+=(antigravity); fi
install_gsd "${gsd_runtimes[@]/#/--}"

if "$install_antigravity"; then
  install_antigravity_pstack
fi
install_awesome_design_md
link_local_skills "$CURDIR" "$HOME"
echo "Agent tools installed."
echo "Start a new Codex or Claude Code session to load the new tools."
