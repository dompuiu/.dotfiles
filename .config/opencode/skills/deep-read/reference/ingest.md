# Ingesting a book

Goal: `source/00-index.md` plus one file per chapter, sized so a chapter is one
context read (8k–25k chars).

## Dependencies

- `.epub` — needs: **nothing** — Python stdlib reads the zip, OPF spine and
  XHTML
- `.txt` `.md` `.html` — needs: nothing
- `.pdf` — needs: **marker** (best) **or** `pymupdf4llm` **or** `pdftotext`
  (poppler) **or** the `pypdf` module; install: `uv tool install marker-pdf` ·
  `pip install pymupdf4llm` · `sudo apt install poppler-utils` ·
  `pip install pypdf`
- `.mobi` `.azw3` — needs: `mobi` module, `kindleunpack`, or Calibre; install:
  `pip install mobi`

Do not assume Calibre. It is a fallback for Kindle formats only; the script
never needs it for EPUB or text. If a dependency is missing, the script says
which one — install that, or fall back to reading the file yourself.

## Fast path

```bash
python ~/.config/opencode/skills/deep-read/scripts/split_chapters.py \
  "book.epub" --out ./<slug>
```

Prints a table of chapters; show the count and total length, nothing else.

- `--out` — default: `./<slug>` under `$PWD`; use: workspace root
- `--title` — default: filename; use: index heading
- `--max-chars` — default: `25000`; use: split oversized chapters at a paragraph
  boundary
- `--min-chars` — default: `400`; use: merge one-line stubs (TOC entries, part
  dividers)
- `--pdf-engine` — default: `auto`; use `marker`, `pymupdf`, `pdftotext`, or
  `pypdf` to force one. `auto` = marker if on PATH, else pymupdf4llm, pdftotext,
  pypdf

## How it decides chapter boundaries

1. EPUB spine order, then `<h1>`/`<h2>` tags become markdown headings (`#`,
   `##`).
2. Headings that a later heading repeats or extends are treated as a table of
   contents and dropped (`chapter 1` before `chapter 1 why we read`).
3. It splits on whichever level's median section is closest to ~12k chars, so a
   book with parts-over-chapters splits on chapters, not parts.
4. Sections shorter than `--min-chars` with fewer than two paragraphs are merged
   forward once.

If the result looks wrong — 300 chapters, or 1 — say so in one line and fix the
split by hand rather than quizzing on garbage.

## If the script finds no chapters

Epub with no headings, or a PDF with no structure. Then:

1. Get the real chapter list from the epub's `toc.ncx` / `nav.xhtml`, or the
   PDF's bookmarks (`pdfinfo`).
2. Read the file yourself with the read tool, 20–30 pages per call.
3. Write `source/NN-slug.md` by hand — first line `# NN · Chapter Title`, then
   the text. Keep the chapter's opening and closing paragraphs verbatim; the
   middle may be verbatim too, never paraphrased.
4. Write `source/00-index.md` in the script's shape:

```md
# <Book title>

| ch  | title       | chars |
| --- | ----------- | ----- |
| 01  | Why we read | 12480 |
```

## PDF, in order of preference

1. **marker** (`uv tool install marker-pdf`) — Datalab's converter, the best
   output: layout, headings, tables, formulas, and it OCRs scans itself. The
   script calls `marker_single … --stdout` and uses its markdown. CPU works but
   models download on the first run; a long book takes minutes, not seconds.
2. **pymupdf4llm** (`pip install pymupdf4llm`) — fast, pure Python, real `#`
   headings from font sizes. Retries with OCR (`force_ocr`) when a page comes
   back empty and Tesseract is installed. On new Pythons without an
   `onnxruntime` wheel, pin `pymupdf4llm==0.3.4`.
3. `pdftotext book.pdf book.txt` — best prose reflow, no Python deps, but no
   headings: the split falls back to chapter-title regexes.
4. The read tool on the PDF directly — best fidelity, costs context. 20–30 pages
   per call, write each chapter file as you finish it.
5. `pypdf` — only for clean single-column PDFs; table-heavy pages come out
   scrambled.

Never paste more than one chapter of book text into the conversation.

## Scanned books

If extraction yields garbage or near-empty files, say so in one line and stop.
Fixes, in order: use marker, which OCRs scans itself; or install Tesseract and
rerun with `--pdf-engine pymupdf`; or `ocrmypdf` a copy first. Do not improvise a
summary of a book you could not read.

## Keeping chapters cheap to re-read

Later sessions grep instead of re-reading:

```bash
rg -n "hindsight|forecast" ./<slug>/source/03-illusion.md
```

Read a window around the hit (`-C 8`), not the whole chapter.
