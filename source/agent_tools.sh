# Public sources for agent tools and skills.
# Skills to install: "<marker skill> <agents> <source> [skill...]".
# <agents> is "all" or a comma list of codex, claude-code and antigravity; agents left out
# get the same tools as a plugin. External skill sources are downloaded/updated under
# dotfiles/.source/ (gitignored) and symlinked from there into each runtime.
# Without [skill...] every skill in the source is installed.
# Sources follow their upstream branch; reruns update only what changed.
AGENT_SKILLS=(
  "herdr all https://github.com/herdrdev/herdr/tree/master/skills/herdr herdr"
  "archify all https://github.com/tt-a1i/archify/tree/main/archify"
  "anatomy all https://github.com/wheresryan22/anatomy/tree/main"
  "deep-research all https://github.com/google-gemini/demolab/tree/main/skills/deep-research"
  "fast-anything all https://github.com/EL4CTEO/fast-anything/tree/main/skills *"
  "graphify all https://github.com/Graphify-Labs/graphify/tree/v8/skills/graphify graphify"
  "figgenie-paper-diagram all https://github.com/Sleepy-Avacado/FigGenie-paper-diagram-skill/tree/main/skills/figgenie-paper-diagram figgenie-paper-diagram"
  "grill-me all https://github.com/mattpocock/skills/tree/main/skills/productivity grill-me grilling"
  "humanizer all https://github.com/blader/humanizer/tree/main/skills/humanizer humanizer"
  "taste-skill all https://github.com/Leonxlnx/taste-skill/tree/main/skills taste-skill taste-copywriting"
  "humanize-korean codex,antigravity https://github.com/epoko77-ai/im-not-ai/tree/main/codex/skills/humanize-korean"
)
# Plugins this repository no longer installs, as <plugin>@<marketplace>. The next run removes
# them from machines that still have them.
RETIRED_PLUGINS=(
  context-mode@context-mode
  superpowers@claude-plugins-official
  superpowers@openai-curated
  superpowers@openai-curated-remote
  superpowers@superpowers-dev
  compound-engineering@compound-engineering-plugin
  code-simplifier@claude-plugins-official
)
# Marketplaces that go with them. Leave out one that other plugins also come from.
RETIRED_MARKETPLACES=(context-mode superpowers-dev compound-engineering-plugin)
PSTACK_REPOSITORY=michael-denyer/pstack-claude
PSTACK_PLUGIN=pstack@pstack-claude
AWESOME_DESIGN_MD_REPOSITORY=VoltAgent/awesome-design-md
IM_NOT_AI_REPOSITORY=epoko77-ai/im-not-ai
IM_NOT_AI_CLAUDE_PLUGIN=humanize-korean@im-not-ai
TOKEN_ECONOMIZER_REPOSITORY=microsoft/TokenEconomizer
TOKEN_ECONOMIZER_PLUGIN=tokeneconomizer@tokeneconomizer

antigravity_config_dir() {
  local candidate
  if [[ -n "${ANTIGRAVITY_CONFIG_DIR:-}" ]]; then
    printf '%s\n' "$ANTIGRAVITY_CONFIG_DIR"
    return
  fi
  for candidate in "$HOME/.gemini/antigravity" "$HOME/.gemini/antigravity-ide" "$HOME/.gemini/antigravity-cli"; do
    if [[ -d "$candidate" ]]; then
      printf '%s\n' "$candidate"
      return
    fi
  done
  printf '%s\n' "$HOME/.gemini/antigravity"
}

# Link local custom skills under dotfiles/skills into every agent's skill folder.
# Usage: link_local_skills <repo_root> [target_home] [backup_dir]
link_local_skills() {
  local repo_root="$1"
  local target="${2:-$HOME}"
  local backup_dir="${3:-$target/.backup_dotfiles/$(date +%Y%m%d_%H%M%S)/local-skills}"
  local skills_root="$repo_root/skills"
  [[ -d "$skills_root" ]] || return 0
  local skill_dir name dest_root dest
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
}
