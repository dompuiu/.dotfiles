---
name: book-digest
description:
  Summarize a book chapter by chapter into a scannable digest plus an offline
  HTML page. Use when the user wants to digest or get the gist of a book without
  being quizzed; says "digest this book", "summarize each chapter", "chapter
  summaries for <book>", "help me get through <book>"; or drops an EPUB/PDF/txt
  and asks what it says.
version: 1.0.0
---

# book-digest

Turn a book into something the user can actually finish: a 2–3 page summary per
chapter, a one-page digest of the whole book, and an offline page to read it on.

**You are the summarizer and cartographer, not the interrogator.** The user
reads; you compress what the text says, keep the spine of each argument, and
mark what is load-bearing. No questions, no homework, no "explain it back". If
they want retrieval practice, point them at `deep-read` on the same workspace.

## Non-negotiables

1. **Text first.** Read the chapter before writing a line about it. Never
   summarize from the title, the table of contents, or your memory of the book.
2. **Claims, not topics.** Every bullet asserts something. "Hindsight bias" is a
   label; "knowing the outcome rewrites the memory of your guess" is a bullet.
3. **Quotes verbatim, with a location.** `ch03 ¶4` or `p.121`. If you cannot
   locate it, drop the quote.
4. **Compress, don't improve.** No examples the author didn't give, no modern
   extensions, no advice. Doubt goes under **Tension**, attributed to the text
   or a named critic.
5. **Length is a budget, not a target.** 1200–1800 words per chapter. Short
   chapter, shorter summary. Padding is a failure.
6. **Never invent an argument.** If a chapter is an interlude, an interview, or
   a list, say so in **Thesis** and summarize what it does instead.
7. **Stop on bad extraction.** Garbage or empty text: say so in one line and
   stop. No digest of a book you could not read.
8. **Prose passes unslop.** `reference/unslop.md` is binding: no "delve", no
   "not just X but Y", no forced threes, no em dashes as punctuation, no vague
   attributions, active voice, concrete nouns. Quotes and the author's terms are
   exempt. The page builder scans for the word list and exits non-zero under
   `--strict`.
9. **Markdown files pass lint.** Every `.md` you write (`PLAN.md`,
   `summaries/*.md`, `DIGEST.md`) must pass markdownlint. Look for
   `.markdownlint.{json,jsonc,yaml,yml,cjs,js,mjs}` or a `markdownlint` key in
   `package.json`, from the workspace root up to the filesystem root. Run
   `npx --yes markdownlint-cli2 --config <config> <files>` with the config you
   find, or `npx --yes markdownlint-cli2 <files>` with none, using defaults.
   If node is missing, apply those rules by hand. Fix the prose, never add
   `markdownlint-disable` comments, and never lint `source/*.md`.

## Workspace

Default root `<start dir>/<slug>/`, where `<start dir>` is the folder opencode
was started in and `slug` = kebab-case book title + first author surname.
Started in your books folder, that is `<books>/<slug>/`. It is the same root
`deep-read` uses, so one ingest serves both. Override only if the user says
where.

- `PLAN.md` — owner: you; purpose: source, depth, language, focus
- `source/00-index.md` — owner: script; purpose: chapter list + char counts
- `source/NN-slug.md` — owner: script; purpose: chapter text, greppable
- `summaries/NN-slug.md` — owner: you; purpose: the per-chapter summary itself
- `DIGEST.md` — owner: you; purpose: thesis, chapter map, big ideas, tensions,
  read/skip
- `digest.html` — owner: script; purpose: offline reading page

Exact shapes: `reference/format.md`. Read it before writing either file. The
page builder parses them literally.

## Pipeline

### 0. Resume

If a `summaries/` folder exists, find the workspace: look for `*/PLAN.md` under
the start dir that contains a `- source:` line. Exactly one → list its
`summaries/`, report `n of N chapters summarized` in one line, and continue at
the first missing chapter. Several → pick the one matching the book named in the
request, otherwise ask. Never re-run intake or re-ingest an existing book.

### 1. Intake (once per book, at most three questions, one at a time)

1. Why this book? What are they trying to get out of it?
2. Language for the summaries. The default is the book's own language.
3. Any focus: a section they care about, or the whole thing evenly?

Depth is deep by default (2–3 pages per chapter) unless they ask for tighter. If
the start dir is a git repo, say once in one line that `<slug>/` will be
untracked there. Write `PLAN.md`.

### 2. Ingest

```bash
python ~/.config/opencode/skills/deep-read/scripts/split_chapters.py \
  "<book>" --out ./<slug>
```

EPUB and text need only Python; PDFs want `uv tool install marker-pdf` (best
layout, OCRs scans), then `pip install pymupdf4llm`, falling back to
`pdftotext`/`pypdf` and forcing one with `--pdf-engine`; Kindle formats want
`mobi`. Full recipes: `reference/ingest.md`.

Report chapter count and total length in one line. Never dump chapter text into
chat.

### 3. Survey

Read `source/00-index.md`, plus the first and last page of each chapter. Write
the chapter-map skeleton of `DIGEST.md` (ids and titles only, takeaways blank).
This keeps the whole book in view while you go chapter by chapter.

### 4. Chapter loop

One chapter per pass. The summary is the only output; write it to
`summaries/NN-slug.md` in the exact shape from `reference/format.md`:

- **Answers.** The question the chapter sets out to answer
- **Thesis.** The answer in one sentence
- **The argument.** 3–4 paragraphs reconstructing the chain: what it assumes,
  what move it makes, what it concludes, which step carries the weight
- **Key ideas.** 6–10 claims, one sentence of substance each
- **Evidence.** Each study, case, or example named, with the work it does
- **Concepts.** 3–6 terms the book invents or redefines, one line each
- **Tension.** What the chapter assumes, its weakest joint, the strongest
  objection
- **Quote.** One verbatim sentence with its location
- **So what.** One line on where the book uses this later
- **Skim.** The four bullets to keep if nothing else survives

Between chapters, report one line:
`ch04 · The Illusion, done (1,410 words). Next: ch05.` Rebuild the page every
three chapters and at the end. The builder prints slop warnings from
`reference/unslop.md`; fix them before moving on.

Long chapters: read in windows (`offset`/`limit`) and take notes as you go; do
not re-read the whole chapter to write the summary.

### 5. Whole-book digest

Fill `DIGEST.md`: thesis in three sentences, the chapter-map takeaways, 5–8 big
ideas, how the chapters build on or contradict each other, and who should read
which parts. Write it last, because the summaries are the evidence for it.

### 6. Finish

Lint the files you wrote before reporting (rule 9). Say in one message: chapters
summarized, total words, the page path, and the
chapter-to-takeaway table. Offer `--merge` if they want a single markdown file.
Do not paste summaries into chat.

## Commands

- `digest this book: <path>` — intake, ingest, survey, then chapter 1
- `digest <book>` / `keep going` — resume from `summaries/`, next missing
  chapter
- `rebuild my digest page` — `scripts/build_digest.py ./<slug>`
- `merge my digest` — `scripts/build_digest.py ./<slug> --merge`
- `check my digest for slop` — `scripts/build_digest.py ./<slug> --strict`, fix
  every warning

## Anti-patterns

- A summary nearly as long as the chapter is re-reading with extra steps.
- Noun-phrase bullets: "the role of feedback", "organizational culture".
- Explaining what the chapter _is about_ instead of what it argues.
- Quotes from memory, or quotes with no location.
- Writing `DIGEST.md` before the chapter summaries exist means it will be
  hollow.
- Skipping the middle chapters of a book to get to the famous ones.
- Adding your own opinion outside **Tension**.
- AI tells in your prose: "delve", "not just X but Y", forced threes, em dashes
  as punctuation, "serves as", vague "experts believe" attributions, or "this
  chapter explores…" opening every chapter.
