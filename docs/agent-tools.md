# Agent tools

macOS full setup (`./mac_setup.sh` or `./mac_setup.sh base`) installs these tools
after linking the dotfiles. It prepares the Claude Code and Codex CLIs first.
To install them separately, or after Linux setup:

```sh
./install_agent_tools.sh           # Codex and Claude Code tools; also Antigravity when agy or ~/.gemini/{antigravity,config} is present,
                                  # and OpenCode when opencode or ~/.config/opencode is present
./install_agent_tools.sh --codex   # Codex only
./install_agent_tools.sh --claude  # Claude Code only
./install_agent_tools.sh --antigravity  # Antigravity tools and skills only
./install_agent_tools.sh --opencode  # OpenCode plugins, and skills in ~/.agents/skills
./install_agent_tools.sh --codex --claude  # Codex and Claude Code
```

This is an online installation. Installing for Codex or Claude Code requires
Node.js 24+, npm/npx, Git, Python 3, and the selected agent's CLI. Both OS setup scripts
install the native Claude Code CLI when missing; `update` also updates a native
installation. The agent installer
includes `~/.local/bin` in PATH, so a newly installed CLI is available immediately.
If a CLI is outside PATH, set `CODEX_BIN` or `CLAUDE_BIN`
to its executable path. It installs for your user across projects, not into the
current project. Before checking dependencies or installing tools, each run copies
the selected agents’ existing settings to a private directory under
`~/.backup_dotfiles/<timestamp>.<unique suffix>/agent-tools/`. Codex backups
include `config.toml` and `config.local.toml`. Claude Code backups include
`settings.json` and `settings.local.json`. Antigravity backups include the
active runtime `settings.json`, `~/.gemini/antigravity-cli/settings.json`, and
`~/.gemini/config/config.json`. The installer checks each copy against
the original and prints its path. Backups survive failed installs and repeat runs.

The agent installer also installs the Karpathy rules as global instructions for each
selected agent. It links a missing instruction file to the checkout. If the file
already contains personal instructions, it backs them up and appends the rules.
Reload the instructions by starting a new session.

| Agent | Global instruction file |
| --- | --- |
| Codex | `$CODEX_HOME/AGENTS.md` (default `~/.codex/AGENTS.md`), or the active `AGENTS.override.md` |
| Claude Code | `$CLAUDE_CONFIG_DIR/CLAUDE.md` (default `~/.claude/CLAUDE.md`) |
| Antigravity | `~/.gemini/GEMINI.md` |

The default install includes the official Herdr TUI skill for Codex, Claude Code,
and Antigravity. Explicit flags select which agents receive it. Start a new
agent session inside a Herdr pane to use the skill (`HERDR_ENV=1`).
[Herdr agent skill documentation](https://herdr.dev/tui/docs/agent-skill/)

When `agy` is on PATH (including `~/.gemini/bin`) or `~/.gemini/antigravity` /
`~/.gemini/config` exists, the default install and `./mac_setup.sh update` also
install the full Antigravity toolset: Archify, the Anthropic skills,
Superpowers, Compound Engineering, Code Simplifier, and Herdr in
`~/.gemini/config/skills/`, the pstack plugin, plus GSD Core via
`--antigravity --global`. Use
`--antigravity` to install these explicitly, including when using only the VS
Code extension. This requires Node.js 24 or newer (for GSD Core), npm/npx,
Git, and Python 3. Start a new chat to pick up the skills. You can combine this flag with
`--codex` or `--claude`.

Anthropic's `skill-creator` can create skills in Antigravity, though its
description optimization step requires the Claude CLI.

| Tool | Installation |
| --- | --- |
| [Archify](https://github.com/tt-a1i/archify) | The `archify` skill through the upstream-recommended Skills CLI |
| [Anatomy](https://github.com/wheresryan22/anatomy) | The `anatomy` skill, which draws interactive isometric figures; needs Node.js 20.10 or newer, and Chrome or Chromium for its checks |
| [Deep Research](https://github.com/google-gemini/demolab/tree/main/skills/deep-research) | Google's `deep-research` skill, which splits a broad topic across parallel subagents and writes a cited report |
| [Fast Anything](https://github.com/EL4CTEO/fast-anything) | The `fast-anything`, `fast-optimize`, `fast-port` and `fast-verify` skills, which profile a slow command and verify a faster version; they need the `fast-anything` CLI, see below |
| [Compound Engineering](https://github.com/EveryInc/compound-engineering-plugin) | Native Codex / Claude Code plugin; full skill collection in `~/.gemini/config/skills/` for Antigravity |
| [Karpathy guidelines](https://github.com/multica-ai/andrej-karpathy-skills) | Already included in `codex/.codex/AGENTS.md`, `claude/.claude/CLAUDE.md`, `antigravity/.gemini/GEMINI.md`, and `opencode/.config/opencode/AGENTS.md`; no duplicate skill |
| [GSD Core](https://github.com/open-gsd/gsd-core) | Official per-runtime installer (`--codex`, `--claude`, `--antigravity`), including its agents and hooks |
| [Anthropic skills](https://github.com/anthropics/skills) | All 19 official skills through the Skills CLI, including `webapp-testing`, document tools, frontend design, MCP building, and Claude API guidance |
| [Superpowers](https://github.com/obra/superpowers) | Official Codex / Claude plugin marketplaces (preserving marketplace and enabled state); full skill collection in `~/.gemini/config/skills/` for Antigravity |
| [pstack](https://github.com/michael-denyer/pstack-claude) | Poteto's skill stack, ported from Cursor; native Codex / Claude Code plugin from the `pstack-claude` marketplace; native Antigravity plugin installed with `agy plugin install` from a fresh clone |
| [Code Simplifier](https://github.com/anthropics/claude-plugins-official/tree/main/plugins/code-simplifier) | Official Claude plugin; for Codex and Antigravity the installer downloads the plugin's agent file and installs it as a skill of the same name |
| [im-not-ai (Humanize KR)](https://github.com/epoko77-ai/im-not-ai) | Korean AI-text humanizer; native Claude Code plugin `humanize-korean@im-not-ai` (skills, subagents, commands); upstream's Codex skill `humanize-korean` for Codex and Antigravity |
| [TokenEconomizer](https://github.com/microsoft/TokenEconomizer) | Cuts agent cost per repository; native plugin for Codex, Claude Code and Antigravity, installed from upstream's self-contained build in `.source/.generated/tokeneconomizer` |
| [context-mode](https://github.com/mksglu/context-mode) | Keeps large tool output out of the context window through a local MCP server; native plugin for Codex and Claude Code; on Antigravity `agy plugin install` converts the Claude plugin |

The installer links the Fast Anything skills but does not install their CLI. Install
it once with `npm i -g @el4cteo/fast-anything` (Node.js 24.14 or newer, and Git).

context-mode needs Node.js 24.15 or newer. Codex asks you to approve its hooks
at its next start. Upstream does not support Antigravity, which gets the MCP
server and the `ctx-*` skills without the hooks that steer the agent to them.
The installer does not run `context-mode setup`, which edits agent settings.

OpenCode reads plain skills from `~/.agents/skills`, the same folder as Codex.
It does not read Codex or Claude Code plugins, so the installer links the
OpenCode plugin that Superpowers, Compound Engineering, context-mode,
TokenEconomizer and pstack each ship into `~/.config/opencode/plugins/`
(or `$XDG_CONFIG_HOME/opencode/plugins/`), from checkouts in `.source/`. They
register their own skills and hooks. pstack's own plugin works only on
Bun builds of OpenCode 2, so [opencode_pstack.js](../source/opencode_pstack.js)
registers pstack instead, also on Node builds and 1.x. `opencode.json` is never edited; a plugin it already names is
not linked, since it would load twice. Restart OpenCode after installing.

TokenEconomizer needs Python 3.10 or newer and runs through hooks. Codex asks
you to approve them (**Hooks need review**) at its next start. In Claude Code,
run `/tokeneconomizer:toolprune refresh-catalog` once, and again after Claude
Code updates. Its tool pruning is on by default and writes deny rules for tools
a project never uses to that project's `.claude/settings.local.json` or
`.codex/config.toml`; `/tokeneconomizer:toolprune restore` undoes them, and
`~/.tokeneconomizer/bin/te config set toolprune=off --global` turns it off
everywhere. On Antigravity only its learned facts are available, and they are
off until you set `microskills=envfacts`.

The old `gsd-build/get-shit-done` repository redirects to GSD Core, and
`get-shit-done-cc` is deprecated. The installer uses the maintained successor.
GSD installs runtime-specific files; copying its skill folders alone is not enough.
Both `./mac_setup.sh base` and `./mac_setup.sh update` run
`install_agent_tools.sh` to keep Codex, Claude Code, and (when present)
Antigravity skills, plugins, and GSD Core in sync.
Explicit `--claude` and `--codex` agent-tool installs update only the selected runtimes.

The skills to install are one list, `AGENT_SKILLS` in [agent_tools.sh](../source/agent_tools.sh):
each entry names its upstream source and which agents get it as a skill. Agents
left out of an entry get the same tools as a plugin. Plugin and package sources
are recorded in the same file. Nothing
is pinned to a revision: a rerun installs what is missing, updates what is
installed to the latest upstream version, and leaves current tools alone.
Skills are downloaded again only when their upstream branch has a new commit;
the last installed commit per agent is recorded under
`~/.local/share/dotfiles-agent-tools/skills/` (or `$XDG_DATA_HOME/dotfiles-agent-tools/skills/`).
Claude plugins are updated in place, including a Superpowers copy that is
disabled or from another marketplace. Codex has no plugin update command, so an
existing Codex Superpowers copy is kept as it is. If the curated catalog requires
sign-in, the installer gets Superpowers from its author's public Git marketplace
(`obra/superpowers`, plugin ID `superpowers@superpowers-dev`). Compound Engineering
and pstack are reinstalled for Codex only when their marketplace has a new
commit. The Antigravity pstack and context-mode plugins are reinstalled only when upstream has a new commit,
and so is TokenEconomizer for Codex and Antigravity; Claude Code reads it from the built folder.
GSD is reinstalled only when npm has a newer release than the installed one.
Code Simplifier follows the official Claude marketplace version, as a plugin for
Claude Code and as a skill converted from the same agent file for Codex and Antigravity.
`install_dotfiles.sh` only links the existing agent guidance. macOS full setup
also runs this online installer; `link` and `unlink` do not download agent tools.
Linux setup installs the Claude CLI but leaves agent-tool installation separate.

The Anthropic collection reuses the existing `webapp-testing` installation;
it does not install a second plugin bundle containing the same skills. Its
`skill-creator` is separate from Codex's built-in system skill. The collection
also includes `discernment-nudge`, whose instructions suggest follow-up questions.

`webapp-testing` needs Python Playwright and its Chromium browser when used;
installing the skill itself does not download browsers.
