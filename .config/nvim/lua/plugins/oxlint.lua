-- LazyVim's oxc extra configures the oxlint LSP server but only installs
-- oxfmt through Mason. Install oxlint as well so mason-lspconfig enables it.
-- nvim-lspconfig still prefers a project-local node_modules/.bin/oxlint.
return {
  "mason-org/mason.nvim",
  opts = { ensure_installed = { "oxlint" } },
}
