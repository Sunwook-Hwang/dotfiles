-- gr acts at once (nowait), but Neovim's built-in grr/gri/grn/gra/grt start with gr too.
-- Typed grr would then run gr and leave "r" pending, so the next key replaced a character.
-- After a nowait gr, the next key is dropped if it is one of those suffixes and comes
-- within 'timeoutlen' (the window in which Vim itself would have read it as part of gr*).
-- So grr = gr, and the buffer is never edited by a stray suffix.
local ns = vim.api.nvim_create_namespace("nopack-gr-suffix")
local generation, suffixes = 0, nil

-- One-key suffixes of the global normal-mode gr* maps (built-in defaults), read once.
local function suffix_set()
	if not suffixes then
		suffixes = {}
		for _, m in ipairs(vim.api.nvim_get_keymap("n")) do
			if #m.lhs == 3 and m.lhs:sub(1, 2) == "gr" then
				suffixes[m.lhs:sub(3)] = true
			end
		end
	end
	return suffixes
end

local function disarm()
	generation = generation + 1
	vim.on_key(nil, ns)
end

local function arm()
	disarm()
	local gen, keys = generation, suffix_set()
	vim.on_key(function(key, typed)
		disarm()
		if keys[typed ~= "" and typed or key] then
			return ""
		end
	end, ns)
	vim.defer_fn(function()
		if gen == generation then
			disarm()
		end
	end, vim.o.timeoutlen)
end

-- Wraps a gr action: run it, then swallow a gr* suffix typed right after.
return function(action)
	return function(...)
		arm()
		return action(...)
	end
end
