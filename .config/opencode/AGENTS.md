# AGENTS.md file

- When reporting information to me, be extremely concise and sacrifice grammar
  for the sake of concision.

## Books, digests and documents under review

- Question about a book, chapter, author, or about a digest/document someone is
  reviewing (including Ask AI in plannotator): answer from your own knowledge
  **and** search the web. Use the `websearch` tool (Exa) when this machine has
  Exa connected; otherwise use Kagi through the `browse` MCP server:
  `https://kagi.com/search?q=<url-encoded query>`. The browser is logged in to
  Kagi: never ask for credentials, never use the paid Kagi API.
- **Resolve the question against the workspace before searching.** A plannotator
  prompt gives `Source: <path>` and a line range: read that file at those lines
  plus ~40 lines around, and treat the path as a workspace root
  (`summaries/NN-slug.md` -> `source/NN-slug.md`, `PLAN.md`, `DIGEST.md`,
  `source/00-index.md`, sibling summaries). Grep the source chapter for the
  term. "Who is Perry?" in the Kennedy digest resolves to Commodore Perry,
  Tokugawa Japan, 1853, because the source chapter says so; search
  `Commodore Matthew Perry black ships Japan 1853`, never bare `Perry`.
- If the term is still ambiguous after that, anchor the query on the chapter's
  subject instead of the term, and say in the answer which reading you took.
- Search for newer material that confirms, extends or contradicts what the book
  says, and keep the two apart: what the text claims vs what newer sources add.
- Do not answer from snippets. Open the top 2-3 results with `webfetch`, or
  `browse` plus in-page find, and query inside those pages for the specific
  claim, figure or quote.
- Do not let a weak result override solid knowledge or the book's own text.
- Cite every web-sourced claim as a Markdown link `[title](url)`, and cite only
  pages actually opened. Leave own-knowledge and book-sourced claims uncited
  (book claims keep their `chNN` or line reference).
- One or two searches plus one round of page reads is enough. If no search ran,
  say so and answer from your own knowledge.

