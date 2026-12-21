-- Options are automatically loaded before lazy.nvim startup
-- Default options that are always set: https://github.com/LazyVim/LazyVim/blob/main/lua/lazyvim/config/options.lua
-- Add any additional options here

-- WSL: use the Windows clipboard through win32yank.exe. LazyVim clears
-- 'clipboard' when SSH_CONNECTION is set, and herdr --remote inherits it.
if vim.fn.has("wsl") == 1 and vim.fn.executable("win32yank.exe") == 1 then
  vim.g.clipboard = "win32yank"
  vim.opt.clipboard = "unnamedplus"
end
