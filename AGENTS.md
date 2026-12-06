# Dotfiles Project Rules

## Agent Skills & Tools Management

Public skills in `dotfiles` are **installed together in one command (`./install_agent_tools.sh`)**, **applied to every agent runtime**, and **managed in two strictly separated tracks**:

- **All-Agent Parity (Mandatory)**: Every skill installed by this repo must be mapped/applied to **all three agent runtimes** — **Codex** (`~/.agents/skills`), **Claude Code** (`~/.claude/skills`), and **Antigravity (`agy`)** (`~/.gemini/config/skills`) — unless a runtime already receives the exact same tool as a native plugin (e.g. `superpowers`, `compound-engineering`, `code-simplifier`). Never add a skill for only one agent.
- **Never Touch Agent Settings (`settings.json` / `config.toml` / `config.json`)**: Local agent settings (`~/.claude/settings*.json`, `~/.codex/config*.toml`, `~/.gemini/*/settings.json`, `~/.gemini/config/config.json`) are sensitively configured per machine. Never edit, overwrite, sync, or bundle them — only transfer/link skills (and plugins/guidance).

1. **Track A — Upstream Public Repo List (`source/agent_tools.sh` + `install_agent_tools.sh` → `.source/`)**
   - For any skill/plugin with an upstream public repository (e.g. `pstack`, `VoltAgent/awesome-design-md`, `superpowers`, `compound-engineering`, `code-simplifier`, `gsd-core`).
   - Managed **only** as a source list in `source/agent_tools.sh`; external skill repos are downloaded/updated under `.source/` (gitignored) and symlinked from `.source/` into each agent (`~/.agents/skills`, `~/.claude/skills`, `~/.gemini/config/skills`) by `install_agent_tools.sh`.
   - Do **not** copy, mirror, or add wrappers for these under `skills/`.

2. **Track B — Self-Authored Public Skills (`skills/<skill-name>/`)**
   - For custom skills authored directly in this repository (keep any test suites under `test/skills/<skill-name>/`, not inside `skills/`).
   - Managed separately under `skills/` (not in the upstream repo list), and linked into all agents automatically alongside Track A when running `install_agent_tools.sh` (via `link_local_skills`) or `install_dotfiles.sh`.

3. **How to Add a New Skill or Tool**
   - **Plugin-capable package** (includes hooks, subagents, or commands): install as a native plugin on runtimes that support it (`claude plugin`, `codex plugin`, `agy plugin` in `install_agent_tools.sh`), and add a fallback `AGENT_SKILLS` entry for any runtime without plugin support so all three runtimes stay at parity.
   - **Upstream skill repo (no plugin)**: add one entry to `AGENT_SKILLS` in `source/agent_tools.sh` with `all` (or the missing runtimes):
     ```bash
     "<marker-skill> all https://github.com/<owner>/<repo>/tree/<branch>/<subpath> [skill...]"
     ```
     Then run `./install_agent_tools.sh` (syncs into `.source/<marker-skill>` and links into Codex, Claude Code, and Antigravity).
   - **Self-authored skill**: create `skills/<skill-name>/SKILL.md` (tests under `test/skills/<skill-name>/`), then run `./install_agent_tools.sh` to link into all three runtimes.

4. **Offline Release Bundle (`claude-skills-offline.sh`)**
   - Whenever skills, plugins, or `install_agent_tools.sh` installations change, rebuild and re-upload `claude-skills-offline.sh` to the latest GitHub release:
     ```bash
     ./claude_offline_bundle.sh --upload "$(gh release view --json tagName -q .tagName)"
     ```
   - Confirm in output that expected skills and plugins are included.

5. **Repository Hygiene**
   - Never commit personal info or generated/sample reports (e.g. `*.xhtml`) into this repository.
