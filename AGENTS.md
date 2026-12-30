# Dotfiles Project Rules

## Agent Skills & Tools Management

Public skills in `dotfiles` are **installed together in one command (`./install_agent_tools.sh`)**, **applied to every agent runtime**, and **managed in two strictly separated tracks**:

- **All-Agent Parity (Mandatory)**: Every skill installed by this repo must be mapped/applied to **all agent runtimes** — **Codex** and **OpenCode** (both read `~/.agents/skills`), **Claude Code** (`~/.claude/skills`), and **Antigravity (`agy`)** (`~/.gemini/config/skills`) — unless a runtime already receives the exact same tool as a native plugin (e.g. `pstack`, `tokeneconomizer`). Never add a skill for only one agent.
- **Never Touch Agent Settings (`settings.json` / `config.toml` / `config.json`)**: Local agent settings (`~/.claude/settings*.json`, `~/.codex/config*.toml`, `~/.gemini/*/settings.json`, `~/.gemini/config/config.json`, `~/.config/opencode/opencode.json*`) are sensitively configured per machine. Never edit, overwrite, sync, or bundle them — only transfer/link skills (and plugins/guidance).

1. **Track A — Upstream Public Repo List (`source/agent_tools.sh` + `install_agent_tools.sh` → `.source/`)**
   - For any skill/plugin with an upstream public repository (e.g. `pstack`, `VoltAgent/awesome-design-md`).
   - Managed **only** as a source list in `source/agent_tools.sh`; external skill repos are downloaded/updated under `.source/` (gitignored) and symlinked from `.source/` into each agent (`~/.agents/skills`, `~/.claude/skills`, `~/.gemini/config/skills`) by `install_agent_tools.sh`.
   - Do **not** copy, mirror, or add wrappers for these under `skills/`. The one exception is `skills/writing-skills/`, an adapted copy of a Superpowers skill that the user asked to keep as our own.

2. **Track B — Self-Authored Public Skills (`skills/<skill-name>/`)**
   - For custom skills authored directly in this repository (keep any test suites under `test/skills/<skill-name>/`, not inside `skills/`).
   - Managed separately under `skills/` (not in the upstream repo list), and linked into all agents automatically alongside Track A when running `install_agent_tools.sh` (via `link_local_skills`) or `install_dotfiles.sh`.

3. **How to Add a New Skill or Tool**
   - **Before adding**: find the exact upstream repo (same-named skills exist; confirm with the user when more than one fits), read its `SKILL.md`, scripts and license, and check that its name is not already used in the skill folders. The installer replaces whatever has the same name.
   - **Plugin-capable package** (includes hooks, subagents, or commands): install as a native plugin on runtimes that support it (`claude plugin`, `codex plugin`, `agy plugin` in `install_agent_tools.sh`), and add a fallback `AGENT_SKILLS` entry for any runtime without plugin support so all runtimes stay at parity.
     - OpenCode reads no Claude/Codex plugins. Link the package's own OpenCode plugin with `link_opencode_plugin` in `install_opencode_plugins`; it goes into `~/.config/opencode/plugins/`, which OpenCode loads without a settings entry. It must also load on Node builds of OpenCode 2 (no `Bun` global); `source/opencode_pstack.js` is the example of a wrapper for one that does not.
     - A package with only skills and an MCP server goes in as plain skills when they also work through its CLI (e.g. `fast-anything`).
   - **Upstream skill repo (no plugin)**: add one entry to `AGENT_SKILLS` in `source/agent_tools.sh` with `all` (or the missing runtimes):
     ```bash
     "<marker-skill> all https://github.com/<owner>/<repo>/tree/<branch>/<subpath> [skill...]"
     ```
     Then run `./install_agent_tools.sh` (syncs into `.source/<marker-skill>` and links into every runtime).
   - **Separate CLI**: the installer does not install a skill's own CLI. Name the install command in `docs/agent-tools.md`.
   - **Self-authored skill**: create `skills/<skill-name>/SKILL.md` (tests under `test/skills/<skill-name>/`), then run `./install_agent_tools.sh` to link into every runtime.
   - **Always**: add a row to the table in `docs/agent-tools.md`. Then check that the install exits 0, the skill's `SKILL.md` opens through each runtime's folder, and the agent settings files are unchanged.
   - **Update or remove**: rerunning `./install_agent_tools.sh` updates everything to upstream's latest commit. To remove a skill, delete its `AGENT_SKILLS` entry and docs row; the next run removes its links on every machine. To remove a plugin, delete its install lines and docs row and add `<plugin>@<marketplace>` to `RETIRED_PLUGINS`, and its marketplace to `RETIRED_MARKETPLACES` if no other plugin comes from it; the next run uninstalls it. `remove_gsd` runs GSD Core's own uninstaller, the one step that edits agent settings files (with `clean_settings` in the offline setup), after backing them up. Unused checkouts in `.source/` are deleted. Only links into this checkout's `.source/` and the plugins named there are removed, never what the user installed another way.
   - **What a run covers**: without options, every agent found on the machine; a missing one is skipped with a message. `--codex`, `--claude`, `--antigravity` and `--opencode` select agents.
   - **Global guidance (Karpathy rules)**: one file per runtime, kept in step: `codex/.codex/AGENTS.md`, `claude/.claude/CLAUDE.md`, `antigravity/.gemini/GEMINI.md`, `opencode/.config/opencode/AGENTS.md`.

4. **Offline Release Bundle (`claude-skills-offline.sh`)**
   - Whenever skills, plugins, or `install_agent_tools.sh` installations change, rebuild and re-upload `claude-skills-offline.sh` to the latest GitHub release:
     ```bash
     ./claude_offline_bundle.sh --upload "$(gh release view --json tagName -q .tagName)"
     ```
   - Confirm in output that expected skills and plugins are included.
   - Order: commit and push, build without `--upload`, test-install into an empty `HOME`, upload that same file, then update the skill list and commit hash in the release notes.
   - When a skill or plugin leaves the bundle, add its name to `RETIRED` in `source/claude_offline_setup.sh`; the next install deletes it. That setup also deletes GSD Core and takes its entries out of `settings.json`.
   - The bundle installs into `~/.claude` only. OpenCode sees its plain skills there, but gets no OpenCode plugins, hooks or global guidance from it, and no skill's separate CLI is included.
   - It is public: leave out material whose license does not allow redistribution.

5. **Repository Hygiene**
   - Never commit personal info or generated/sample reports (e.g. `*.xhtml`) into this repository.
