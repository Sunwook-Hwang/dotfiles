-- ============================================================================
--                   ________    ___   _____ __  __
--                  / ____/ /   /   | / ___// / / /
--                 / /_  / /   / /| | \__ \/ /_/ /
--                / __/ / /___/ ___ |___/ / __  /
--               /_/   /_____/_/  |_/____/_/ /_/
--
--                NO-PACK / SPEED MODE
--                Native Neovim. Zero third-party neovim plugins.
--                Dotfiles by Sunwook Hwang
-- ============================================================================
-- Neovim 0.12+; language servers and formatters are optional external tools.
-- Copy this file with the adjacent lua/ and colors/ directories.
if vim.fn.has("nvim-0.12") == 0 then
	error("This nopack config requires Neovim 0.12 or newer")
end

-- Resolve symlinks so direct -u launches find this profile's modules too.
local config_file = vim.uv.fs_realpath(debug.getinfo(1, "S").source:sub(2))
local config_root = vim.fs.dirname(config_file)
vim.opt.runtimepath:prepend(config_root)
require("state").config_root = config_root

-- Preserve initialization order; shared functions are defined before events run.
-- One failing module (e.g. Neovim's own vim.lsp creating its log dir in a read-only state
-- home) reports its error and the rest still load.
for _, mod in ipairs({
	"options", "bigfile", "keymaps", "theme", "statusline", "indent",
	"explorer", "completion", "navigation", "buffers", "project", "jobs",
	"pickers", "search", "editing", "terminal", "session", "dashboard",
	"git", "project_watch", "format", "tags", "lsp", "outline",
	"diagnostics", "syntax", "context", "breadcrumbs", "whichkey",
}) do
	local ok, err = pcall(require, mod)
	if not ok then
		vim.schedule(function()
			vim.notify("config module " .. mod .. " failed: " .. tostring(err), vim.log.levels.ERROR)
		end)
	end
end

-- FLASH integration; reusable peerpad code lives in lua/peerpad/.
require("peerpad.config")
