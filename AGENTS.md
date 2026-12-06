# Dotfiles Project Rules

## Agent Skills & Tools Management

Public skills in `dotfiles` are **installed together in one command (`./install_agent_tools.sh`)**, but **managed in two strictly separated tracks**:

1. **Track A — Upstream Public Repo List (`source/agent_tools.sh` + `install_agent_tools.sh`)**
   - For any skill/plugin with an upstream public repository (e.g. `pstack`, `VoltAgent/awesome-design-md`, `superpowers`, `compound-engineering`, `code-simplifier`, `gsd-core`).
   - Managed **only** as a source list in `source/agent_tools.sh` and downloaded/installed into each agent (`~/.agents/skills`, `~/.claude/skills`, `~/.gemini/config/skills`) by `install_agent_tools.sh`.
   - Do **not** copy, mirror, or add wrappers for these under `skills/`.

2. **Track B — Self-Authored Public Skills (`skills/<skill-name>/`)**
   - For custom skills authored directly in this repository (with optional `skills/<skill-name>-tests/`).
   - Managed separately under `skills/` (not in the upstream repo list), and linked into all agents automatically alongside Track A when running `install_agent_tools.sh` (via `link_local_skills`) or `install_dotfiles.sh`.

3. **Private Skills & Personal Data**
   - Managed in the separate private repository (`../private-skills`) with its own installer.
   - Never commit private skills, personal info, or generated/sample reports (e.g. `*.xhtml`) into this public repository.
   - Never bundle `private-skills` (or `private-*`) into `claude-skills-offline.sh`.

4. **Offline Release Bundle (`claude-skills-offline.sh`)**
   - Whenever public skills, plugins, or `install_agent_tools.sh` skill installations change, rebuild and re-upload `claude-skills-offline.sh` to the latest GitHub release:
     ```bash
     ./claude_offline_bundle.sh --upload "$(gh release view --json tagName -q .tagName)"
     ```
   - Confirm in output that private skills are skipped (`Skipping private skill: ...`) and expected public skills are included.
