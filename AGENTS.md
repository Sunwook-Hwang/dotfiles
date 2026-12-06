# Dotfiles Project Rules

## Agent Skills & Tools Management

1. **External / Upstream-Hosted Skills & Plugins** (anything with an upstream source repo, e.g. `pstack`, `VoltAgent/awesome-design-md`, `superpowers`, `compound-engineering`, `code-simplifier`, `gsd-core`)
   - Do **not** add wrappers or copies under `skills/`.
   - Register the upstream repository in `source/agent_tools.sh` and install/sync directly in `install_agent_tools.sh` (download from upstream and link into `~/.agents/skills`, `~/.claude/skills`, `~/.gemini/config/skills`).

2. **Public Custom Skills** (authored in this repo)
   - Place under `skills/<skill-name>/` (with optional `skills/<skill-name>-tests/`).
   - Installed automatically alongside external tools when running `install_agent_tools.sh` (via `link_local_skills`), as well as `install_dotfiles.sh`.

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
