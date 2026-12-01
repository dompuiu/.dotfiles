# Ingesting a book

The splitter is shared with `deep-read`: one script, one workspace layout.

```bash
python ~/.config/opencode/skills/deep-read/scripts/split_chapters.py \
  "<book>" --out ~/books/<slug>
```

Goal: `source/00-index.md` plus one file per chapter, sized so a chapter is one
context read (8k–25k chars).

- `--out` — default: `~/books/<slug>`; use: workspace root
- `--title` — default: filename; use: index heading
- `--max-chars` — default: `25000`; use: split oversized chapters at a paragraph
  boundary
- `--min-chars` — default: `400`; use: merge one-line stubs (TOC entries, part
  dividers)

## Formats

- `.epub` — needs: nothing; Python stdlib reads the zip, OPF spine and XHTML
- `.txt` `.md` `.html` — needs: nothing
- `.pdf` — needs: `pdftotext` (poppler) **or** the `pypdf` module; install:
  `sudo apt install poppler-utils` · `brew install poppler` ·
  `pip install pypdf`
- `.mobi` `.azw3` — needs: `mobi` module, `kindlepack`, or Calibre; install:
  `pip install mobi`

Do not assume Calibre. If a dependency is missing the script names it. Install
that, or extract the text yourself.

## When the split looks wrong

The script prints a chapter table. If it reports 300 chapters or 1, the split is
garbage: fix the boundaries by hand before summarizing. A digest of the wrong
sections is worse than no digest.

- Get the real chapter list from the EPUB's `toc.ncx` / `nav.xhtml`, or the
  PDF's bookmarks (`pdfinfo`).
- Write `source/NN-slug.md` yourself: first line `# NN · Chapter Title`, then
  the text, verbatim.
- Write `source/00-index.md` as a table: `| ch | title | chars |`.

## Extraction failures

If text comes out scrambled, encoded wrong, or nearly empty, say so in one line
and stop. Scanned books need OCR (`ocrmypdf`), a separate install, not something
to improvise around. Never write a chapter summary from a chapter you could not
read.

## Re-reading cheaply

Later sessions grep instead of re-reading:

```bash
rg -n "hindsight|forecast" ~/books/<slug>/source/03-illusion.md
```

Read a window around the hit (`-C 8`), not the whole chapter.
