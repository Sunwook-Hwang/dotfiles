# Public sources for agent tools and skills.
# Skills to install: "<marker skill> <agents> <source> [skill...]".
# <agents> is "all" or a comma list of codex, claude-code and antigravity; agents left out
# get the same tools as a plugin. External skill sources are downloaded/updated under
# dotfiles/.source/ (gitignored) and symlinked from there into each runtime.
# Without [skill...] every skill in the source is installed. A source that is a Claude
# agent file (/blob/...md) is turned into a skill of the same name at install time.
# Sources follow their upstream branch; reruns update only what changed.
AGENT_SKILLS=(
  "herdr all https://github.com/herdrdev/herdr/tree/master/skills/herdr herdr"
  "archify all https://github.com/tt-a1i/archify/tree/main/archify"
  "anatomy all https://github.com/wheresryan22/anatomy/tree/main"
  "deep-research all https://github.com/google-gemini/demolab/tree/main/skills/deep-research"
  "fast-anything all https://github.com/EL4CTEO/fast-anything/tree/main/skills *"
  "graphify all https://github.com/Graphify-Labs/graphify/tree/v8/skills/graphify graphify"
  "figgenie-paper-diagram all https://github.com/Sleepy-Avacado/FigGenie-paper-diagram-skill/tree/main/skills/figgenie-paper-diagram figgenie-paper-diagram"
  "skill-creator all https://github.com/anthropics/skills/tree/main/skills *"
  "grill-me all https://github.com/mattpocock/skills/tree/main/skills/productivity grill-me grilling"
  "using-superpowers antigravity https://github.com/obra/superpowers/tree/main/skills *"
  "ce-compound antigravity https://github.com/EveryInc/compound-engineering-plugin/tree/main/skills *"
  "code-simplifier codex,antigravity https://github.com/anthropics/claude-plugins-official/blob/main/plugins/code-simplifier/agents/code-simplifier.md"
  "humanize-korean codex,antigravity https://github.com/epoko77-ai/im-not-ai/tree/main/codex/skills/humanize-korean"
)
# Plugins this repository no longer installs, as <plugin>@<marketplace>. The next run removes
# them, and their marketplace, from machines that still have them.
RETIRED_PLUGINS=(
  context-mode@context-mode
)
COMPOUND_REPOSITORY=EveryInc/compound-engineering-plugin
PSTACK_REPOSITORY=michael-denyer/pstack-claude
PSTACK_PLUGIN=pstack@pstack-claude
AWESOME_DESIGN_MD_REPOSITORY=VoltAgent/awesome-design-md
GSD_PACKAGE=@opengsd/gsd-core@latest
SUPERPOWERS_REPOSITORY=obra/superpowers
SUPERPOWERS_CODEX_PLUGIN=superpowers@openai-curated-remote
SUPERPOWERS_CLAUDE_PLUGIN=superpowers@claude-plugins-official
CODE_SIMPLIFIER_CLAUDE_PLUGIN=code-simplifier@claude-plugins-official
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

# GSD's own OpenCode install edits opencode.json, so install into a staging folder and copy the rest.
# Usage: install_opencode_gsd OPENCODE_DIR STAGING_DIR
install_opencode_gsd() {
  local target="$1" stage="$2" latest
  latest=$(npm view "$GSD_PACKAGE" version)
  if [[ "$(cat "$target/gsd-core/VERSION" 2>/dev/null)" == "$latest" ]]; then
    echo "GSD Core $latest is already installed for OpenCode."
    return
  fi
  rm -rf "$stage"
  mkdir -p "$stage" "$target"
  npx --yes --prefer-online "$GSD_PACKAGE" --global --opencode --config-dir "$stage"
  # The files name the folder they were installed into, and the manifest holds their hashes.
  node -e '
    const fs = require("fs"), path = require("path"), crypto = require("crypto");
    const [stage, target] = process.argv.slice(1);
    const sha = (data) => crypto.createHash("sha256").update(data).digest("hex");
    const manifestPath = path.join(stage, "gsd-file-manifest.json");
    const manifest = JSON.parse(fs.readFileSync(manifestPath, "utf8"));
    for (const entry of fs.readdirSync(stage, { recursive: true, withFileTypes: true })) {
      const file = path.join(entry.parentPath, entry.name);
      if (!entry.isFile() || file === manifestPath) continue;
      const before = fs.readFileSync(file, "utf8");
      if (!before.includes(stage)) continue;
      const after = before.replaceAll(stage, target);
      fs.writeFileSync(file, after);
      const name = path.relative(stage, file);
      if (manifest.files[name] === sha(before)) manifest.files[name] = sha(after);
    }
    fs.writeFileSync(manifestPath, JSON.stringify(manifest, null, 2));
  ' "$stage" "$target"
  # plugins/package.json would make every plugin in that folder CommonJS.
  rm -f "$stage"/opencode.json "$stage"/settings.json "$stage"/plugins/package.json
  rm -rf "$target"/gsd-core "$target"/{agents,commands,skills}/gsd-*
  # gsd-core holds VERSION, so it goes last: an interrupted copy is then redone.
  mv "$stage/gsd-core" "$stage.core"
  cp -R "$stage/." "$target/"
  mv "$stage.core" "$target/gsd-core"
  rm -rf "$stage"
  echo "Installed GSD Core $latest for OpenCode."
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
