local oxfmt_config_files = {
  ".oxfmtrc.json",
  ".oxfmtrc.jsonc",
  "oxfmt.config.ts",
  "oxfmt.config.mts",
}

local function has_oxfmt_config(ctx)
  return vim.fs.find(oxfmt_config_files, { path = ctx.dirname, upward = true })[1] ~= nil
end

-- LazyVim's oxc extra only registers oxfmt for JS/TS/JSON-family filetypes.
-- Cover the other types Oxfmt handles so it matches `pnpm format`.
local oxfmt_filetypes = {
  "css",
  "scss",
  "less",
  "graphql",
  "handlebars",
  "html",
  "markdown",
  "markdown.mdx",
  "toml",
  "yaml",
}

return {
  "stevearc/conform.nvim",
  optional = true,
  opts = function(_, opts)
    opts.formatters = opts.formatters or {}

    local prettier = opts.formatters.prettier
    if type(prettier) == "table" then
      local prettier_condition = prettier.condition
      opts.formatters.prettier = vim.tbl_deep_extend("force", prettier, {
        condition = function(bufnr, ctx)
          if has_oxfmt_config(ctx) then
            return false
          end
          return prettier_condition == nil or prettier_condition(bufnr, ctx)
        end,
      })
    end

    opts.formatters.oxfmt = vim.tbl_deep_extend("force", opts.formatters.oxfmt or {}, {
      condition = function(_, ctx)
        return has_oxfmt_config(ctx)
      end,
    })

    opts.formatters_by_ft = opts.formatters_by_ft or {}
    for _, ft in ipairs(oxfmt_filetypes) do
      opts.formatters_by_ft[ft] = opts.formatters_by_ft[ft] or {}
      if not vim.tbl_contains(opts.formatters_by_ft[ft], "oxfmt") then
        table.insert(opts.formatters_by_ft[ft], "oxfmt")
      end
    end
  end,
}
