local policy = require("buffer_policy")
local shared = require("state")
local gr_guarded = require("gr_suffix")

-- Set file-buffer keymaps when a server attaches; the completion module manages autocompletion.
-- gd/gr/gD/K: direct navigation or lookup; gR/gi/gt: picker; <leader>la/lr/Tr: actions, rename and symbols.
return function(client, buf)
	if not policy.allows(buf) then
		vim.schedule(function()
			if vim.lsp.buf_is_attached(buf, client.id) then
				vim.lsp.buf_detach_client(buf, client.id)
			end
		end)
		return
	end
	-- gd handles provider selection; native tag operations must read the ctags file.
	vim.bo[buf].tagfunc = ""

	local actions = {
		gr = "references",
		gD = "declaration",
		K = "hover",
		["<leader>lr"] = "rename",
	}
	-- Direct jumps stay direct; the original Telescope mappings remain selectable lists.
	for key, method in pairs({ gR = "references", gi = "implementation", gt = "type_definition" }) do
		vim.keymap.set(
			"n",
			key,
			policy.guard(function()
				local win = vim.api.nvim_get_current_win()
				local context = policy.source_context(buf)
				local opts = {
					on_list = function(list)
						if
							policy.allows(buf)
							and policy.source_unchanged(context)
							and vim.api.nvim_get_current_win() == win
							and vim.api.nvim_get_current_buf() == buf
						then
							shared.location_picker(method, list.items)
						end
					end,
				}
				if method == "references" then
					vim.lsp.buf.references(nil, opts)
				else
					vim.lsp.buf[method](opts)
				end
			end),
			{ buf = buf, desc = "Select LSP " .. method }
		)
	end
	for key, action in pairs(actions) do
		local fn = policy.guard(vim.lsp.buf[action])
		-- gr acts at once instead of waiting for the built-in grr/gri/grn/gra/grt.
		local nowait = key == "gr"
		vim.keymap.set(
			"n",
			key,
			nowait and gr_guarded(fn) or fn,
			{ buf = buf, nowait = nowait, desc = "LSP: " .. action }
		)
	end
	vim.keymap.set(
		{ "n", "x" },
		"<leader>la",
		policy.guard(vim.lsp.buf.code_action),
		{ buf = buf, desc = "Code action" }
	)
end
