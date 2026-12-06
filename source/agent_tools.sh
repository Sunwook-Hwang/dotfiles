# Public sources for agent tools and skills.
SKILLS_VERSION=1.9.0
# Skills to install: "<marker skill> <agents> <source> [skill...]".
# <agents> is "all" or a comma list of codex, claude-code and antigravity; agents left out
# get the same tools as a plugin. The marker skill's folder shows the entry is installed.
# Without [skill...] every skill in the source is installed. A source that is a Claude
# agent file (/blob/...md) is turned into a skill of the same name at install time.
# Sources follow their upstream branch; reruns update only what changed.
AGENT_SKILLS=(
  "herdr all https://github.com/herdrdev/herdr/tree/master/skills/herdr herdr"
  "archify all https://github.com/tt-a1i/archify/tree/main/archify"
  "skill-creator all https://github.com/anthropics/skills/tree/main/skills *"
  "grill-me all https://github.com/mattpocock/skills/tree/main/skills/productivity grill-me grilling"
  "using-superpowers antigravity https://github.com/obra/superpowers/tree/main/skills *"
  "ce-compound antigravity https://github.com/EveryInc/compound-engineering-plugin/tree/main/skills *"
  "code-simplifier codex,antigravity https://github.com/anthropics/claude-plugins-official/blob/main/plugins/code-simplifier/agents/code-simplifier.md"
)
COMPOUND_REPOSITORY=EveryInc/compound-engineering-plugin
PSTACK_REPOSITORY=michael-denyer/pstack-claude
PSTACK_PLUGIN=pstack@pstack-claude
AWESOME_DESIGN_MD_REPOSITORY=VoltAgent/awesome-design-md
GSD_PACKAGE=@opengsd/gsd-core@latest
SUPERPOWERS_CODEX_PLUGIN=superpowers@openai-curated-remote
SUPERPOWERS_CLAUDE_PLUGIN=superpowers@claude-plugins-official
CODE_SIMPLIFIER_CLAUDE_PLUGIN=code-simplifier@claude-plugins-official

antigravity_config_dir() {
  local candidate
  if [[ -n "${ANTIGRAVITY_CONFIG_DIR:-}" ]]; then
    printf '%s\n' "$ANTIGRAVITY_CONFIG_DIR"
    return
  fi
  for candidate in "$HOME/.gemini/antigravity" "$HOME/.gemini/antigravity-ide" "$HOME/.gemini/antigravity-cli"; do
    if [[ -f "$candidate/gsd-core/VERSION" ]]; then
      printf '%s\n' "$candidate"
      return
    fi
  done
  for candidate in "$HOME/.gemini/antigravity" "$HOME/.gemini/antigravity-ide" "$HOME/.gemini/antigravity-cli"; do
    if [[ -d "$candidate" ]]; then
      printf '%s\n' "$candidate"
      return
    fi
  done
  printf '%s\n' "$HOME/.gemini/antigravity"
}

install_gsd() {
  # Skip the installer when every selected runtime already has npm's latest release.
  local latest runtime dir current=true
  latest=$(npm view "$GSD_PACKAGE" version)
  for runtime in "$@"; do
    case "$runtime" in
    --codex) dir="${CODEX_HOME:-$HOME/.codex}" ;;
    --claude) dir="${CLAUDE_CONFIG_DIR:-$HOME/.claude}" ;;
    --antigravity) dir="$(antigravity_config_dir)" ;;
    *) dir="" ;;
    esac
    [[ -n "$dir" && "$(cat "$dir/gsd-core/VERSION" 2>/dev/null)" == "$latest" ]] || current=false
  done
  if "$current"; then
    echo "GSD Core $latest is already installed."
    return
  fi
  npx --yes --prefer-online "$GSD_PACKAGE" --global "$@"
}

# Link local custom skills (dotfiles/skills and optional sibling private-skills/skills)
# into every agent's skill folder. Usage: link_local_skills <repo_root> [target_home] [backup_dir]
link_local_skills() {
  local repo_root="$1"
  local target="${2:-$HOME}"
  local backup_dir="${3:-$target/.backup_dotfiles/$(date +%Y%m%d_%H%M%S)/local-skills}"
  local private_dir="${PRIVATE_SKILLS_DIR:-$(dirname "$repo_root")/private-skills}"
  local skills_root skill_dir name dest_root dest
  for skills_root in "$repo_root/skills" "$private_dir/skills"; do
    [[ -d "$skills_root" ]] || continue
    for skill_dir in "$skills_root"/*; do
      [[ -d "$skill_dir" && -f "$skill_dir/SKILL.md" ]] || continue
      name="${skill_dir##*/}"
      for dest_root in "$target/.agents/skills" "$target/.claude/skills" "$target/.gemini/config/skills"; do
        dest="$dest_root/$name"
        [[ -L "$dest" && "$(readlink "$dest")" == "$skill_dir" ]] && continue
        if [[ -e "$dest" || -L "$dest" ]]; then
          mkdir -p "$backup_dir/${dest_root#"$target"/}"
          echo "Backing up existing $dest -> $backup_dir/${dest#"$target"/}"
          mv "$dest" "$backup_dir/${dest#"$target"/}"
        fi
        mkdir -p "$dest_root"
        ln -s "$skill_dir" "$dest"
        echo "Linked $dest -> $skill_dir"
      done
    done
  done
}
