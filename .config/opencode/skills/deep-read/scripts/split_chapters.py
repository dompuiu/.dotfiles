#!/usr/bin/env python3
"""Split a book into per-chapter text files for the deep-read skill.

    python split_chapters.py book.epub --out ./my-book
    python split_chapters.py book.epub          # writes ./<slug>/ under $PWD

EPUB is read with the standard library only (zip + OPF spine + XHTML), so macOS
and WSL/Ubuntu need nothing but Python 3.9+. TXT/MD are read directly. PDF prefers
Datalab's marker (`uv tool install marker-pdf`) when it is on PATH, then PyMuPDF
4llm (`pip install pymupdf4llm`), then `pdftotext`, then `pypdf`; pick one with
`--pdf-engine`. Both markdown paths keep real headings and OCR scanned pages
(Tesseract for 4llm; marker ships its own). MOBI/AZW3 need `ebook-convert` or
`kindleunpack` if you happen to have them; otherwise convert to EPUB first.

Writes source/NN-slug.md plus source/00-index.md and prints a table.
"""

from __future__ import annotations

import argparse
import contextlib
import io
import math
import posixpath
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile
from html.parser import HTMLParser
from pathlib import Path
from typing import NoReturn
from urllib.parse import unquote

TEXT_FORMATS = {".txt", ".md", ".markdown", ".text"}
HTML_FORMATS = {".html", ".htm", ".xhtml"}
KINDLE_FORMATS = {".mobi", ".azw3", ".azw", ".prc"}

MARKER_HINT = (
    "Install a PDF extractor:\n"
    "  uv tool install marker-pdf      (best quality; downloads models on first run)\n"
    "  pip install pymupdf4llm         (fast, real headings, OCRs scans with Tesseract)\n"
    "  sudo apt install poppler-utils  (or: brew install poppler)\n"
    "  pip install pypdf\n"
    "Or read the PDF with the agent's read tool and write source/NN-*.md by hand."
)

MD_HEADING = re.compile(r"^(#{1,2})\s+(.+?)\s*#*\s*$")
WORD_HEADING = re.compile(
    r"^(chapter|part|prologue|epilogue|introduction|conclusion|preface|foreword|"
    r"afterword|appendix|interlude|book\s+(?:one|two|three|four|five|i|ii|iii|iv|v))\b",
    re.IGNORECASE,
)
NUM_HEADING = re.compile(r"^(\d{1,2})[.)]?\s+([A-Z][^.!?]{2,70})$")

WORD_NUMBERS = {
    "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7,
    "eight": 8, "nine": 9, "ten": 10, "eleven": 11, "twelve": 12, "thirteen": 13,
    "fourteen": 14, "fifteen": 15, "sixteen": 16, "seventeen": 17, "eighteen": 18,
    "nineteen": 19, "twenty": 20,
}

BLOCK_TAGS = {
    "p", "div", "section", "article", "blockquote", "tr", "table", "ul", "ol",
    "figure", "figcaption", "pre", "hr", "dl", "dd", "dt", "header", "footer",
}
SKIP_TAGS = {"script", "style", "head", "title", "svg", "math"}


def die(msg: str) -> NoReturn:
    print(f"error: {msg}", file=sys.stderr)
    raise SystemExit(1)


# ------------------------------------------------------------ xhtml -> text


class XhtmlText(HTMLParser):
    """Flatten XHTML into markdown-ish text, keeping h1/h2 as real headings."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.buf: list[str] = []
        self.skip = 0
        self.in_heading = 0

    def handle_starttag(self, tag, attrs):
        if tag in SKIP_TAGS:
            self.skip += 1
            return
        if self.skip:
            return
        if len(tag) == 2 and tag[0] == "h" and tag[1].isdigit():
            self.in_heading = int(tag[1])
            self.buf.append("\n\n" + "#" * min(self.in_heading, 2) + " ")
        elif tag == "li":
            self.buf.append("\n- ")
        elif tag == "br":
            self.buf.append("\n")
        elif tag in BLOCK_TAGS:
            self.buf.append("\n\n")

    def handle_endtag(self, tag):
        if tag in SKIP_TAGS:
            self.skip = max(0, self.skip - 1)
            return
        if self.skip:
            return
        if len(tag) == 2 and tag[0] == "h" and tag[1].isdigit():
            self.in_heading = 0
            self.buf.append("\n\n")
        elif tag in BLOCK_TAGS:
            self.buf.append("\n\n")

    def handle_data(self, data):
        if self.skip or self.in_heading < 0:
            return
        text = re.sub(r"\s+", " ", data)
        if not text.strip():
            if self.buf and not self.buf[-1].endswith(("\n", " ")):
                self.buf.append(" ")
            return
        if self.in_heading and self.buf and self.buf[-1].endswith("# "):
            text = text.lstrip()
        self.buf.append(text)

    def text(self) -> str:
        raw = "".join(self.buf)
        raw = re.sub(r"[ \t]+\n", "\n", raw)
        raw = re.sub(r"\n{3,}", "\n\n", raw)
        return raw.strip()


def html_to_text(markup: str) -> str:
    parser = XhtmlText()
    parser.feed(markup)
    parser.close()
    return parser.text()


# ------------------------------------------------------------ containers


def epub_to_text(path: Path) -> str:
    with zipfile.ZipFile(path) as zf:
        names = zf.namelist()
        lookup = {n.lower(): n for n in names}

        def read(name: str) -> str:
            real = lookup.get(name.lower())
            if real is None:
                raise KeyError(name)
            return zf.read(real).decode("utf-8", "replace")

        opf = None
        try:
            container = read("META-INF/container.xml")
            m = re.search(r'full-path\s*=\s*"([^"]+)"', container, re.IGNORECASE)
            if m:
                opf = unquote(m.group(1))
        except KeyError:
            pass
        if not opf:
            opf = next((n for n in names if n.lower().endswith(".opf")), None)

        if not opf:
            docs = sorted(n for n in names if n.lower().endswith(tuple(HTML_FORMATS)))
            return "\n\n".join(html_to_text(read(d)) for d in docs)

        opf_text = read(opf)
        base = posixpath.dirname(opf)
        items: dict[str, tuple[str, str]] = {}
        for tag in re.findall(r"<item\b[^>]*>", opf_text, re.IGNORECASE):
            item_id = re.search(r'\bid\s*=\s*"([^"]+)"', tag)
            href = re.search(r'\bhref\s*=\s*"([^"]+)"', tag)
            media = re.search(r'media-type\s*=\s*"([^"]+)"', tag)
            if item_id and href:
                items[item_id.group(1)] = (
                    unquote(href.group(1)),
                    media.group(1).lower() if media else "",
                )

        order = [m.group(1) for m in re.finditer(r'<itemref\b[^>]*\bidref\s*=\s*"([^"]+)"', opf_text, re.IGNORECASE)]
        if not order:
            order = [k for k, (_, media) in items.items() if "html" in media]

        parts: list[str] = []
        for item_id in order:
            href, media = items.get(item_id, ("", ""))
            if not href:
                continue
            if media and "html" not in media and "xml" not in media:
                continue
            target = posixpath.normpath(posixpath.join(base, href.split("#")[0]))
            try:
                body = html_to_text(read(target))
            except KeyError:
                continue
            if body.strip():
                parts.append(body)
        return "\n\n".join(parts)


def strip_image_placeholders(md: str) -> str:
    """Drop PyMuPDF's image markers and empty image links; keep prose and tables."""
    md = re.sub(r"\*\*==> picture \[[^\]]*\] intentionally omitted <==\*\*", "", md)
    md = re.sub(r"!\[[^\]]*\]\([^)]*\)", "", md)
    return re.sub(r"\n{3,}", "\n\n", md)


def join_wrapped_lines(md: str) -> str:
    """Reflow blocks where the extractor kept one paragraph per source line."""
    special = re.compile(r"^(#{1,6}\s|\||[-*+]\s|\d+[.)]\s|>|```)")
    blocks: list[str] = []
    for block in md.split("\n\n"):
        lines = [line.strip() for line in block.split("\n") if line.strip()]
        if len(lines) > 1 and not any(special.match(line) for line in lines):
            block = " ".join(lines)
            block = re.sub(r"(?<=[a-z])- (?=[a-z])", "", block)  # de-hyphenate
        blocks.append(block)
    return "\n\n".join(blocks)


def pdf_via_pymupdf(path: Path) -> str | None:
    """Markdown with real headings via PyMuPDF 4llm. None if unavailable."""
    try:
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            import pymupdf4llm  # type: ignore
    except ImportError:
        return None

    def convert(**kwargs) -> str | None:
        try:
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                return pymupdf4llm.to_markdown(str(path), **kwargs)
        except TypeError:  # older/newer releases take different kwargs
            return None
        except Exception:
            return None

    md = convert()
    if md is not None and len(md.strip()) < 500 and shutil.which("tesseract"):
        md = convert(force_ocr=True) or md
    if not md:
        return None

    md = join_wrapped_lines(strip_image_placeholders(md))
    md = re.sub(r"(?m)^(#{1,6})\s+\*\*(.+?)\*\*\s*$", r"\1 \2", md)
    md = re.sub(r"(?m)^(#{1,6}\s[^\n]+)\n(?=\S)", r"\1\n\n", md)
    return md.strip() or None


def pdf_via_marker(path: Path, allow_uvx: bool = True) -> tuple[str | None, str]:
    """Markdown from Datalab's marker. Returns (md, problem)."""
    cmd = shutil.which("marker_single")
    args = [cmd] if cmd else []
    if not args and allow_uvx and shutil.which("uvx"):
        args = ["uvx", "--from", "marker-pdf", "marker_single"]
    if not args:
        return None, "marker_single not on PATH and uvx not installed"

    try:
        res = subprocess.run(
            [*args, str(path), "--stdout"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
    except OSError as exc:
        return None, f"marker failed to start: {exc}"
    if res.returncode != 0:
        detail = (res.stderr or res.stdout or "").strip().splitlines()
        return None, detail[-1] if detail else f"marker exited {res.returncode}"

    md = (res.stdout or "").strip()
    if not md:
        return None, "marker produced no output"
    md = strip_image_placeholders(md)
    return md, ""


def pdf_to_text(path: Path, engine: str = "auto") -> tuple[str, str]:
    if engine == "marker" or engine == "auto":
        md, problem = pdf_via_marker(path, allow_uvx=engine == "marker")
        if md and len(md) >= 500:
            return md, "marker"
        if engine == "marker":
            die(f"marker could not read {path.name}: {problem}\n" + MARKER_HINT)

    if engine in ("auto", "pymupdf"):
        md = pdf_via_pymupdf(path)
        if md and len(md.strip()) >= 500:
            return md, "pymupdf4llm"
        if md:
            return md, "pymupdf4llm"
        if engine == "pymupdf":
            die("pymupdf4llm is not installed. pip install pymupdf4llm")

    if engine in ("auto", "pdftotext"):
        pdftotext = shutil.which("pdftotext")
        if pdftotext:
            out = Path(tempfile.mkstemp(suffix=".txt")[1])
            subprocess.run([pdftotext, str(path), str(out)], check=True, capture_output=True)
            return out.read_text(encoding="utf-8", errors="replace"), "pdftotext"
        if engine == "pdftotext":
            die("pdftotext not found. sudo apt install poppler-utils (or: brew install poppler)")

    try:
        from pypdf import PdfReader  # type: ignore
    except ImportError:
        try:
            from PyPDF2 import PdfReader  # type: ignore
        except ImportError:
            die("no PDF extractor found.\n" + MARKER_HINT)

    reader = PdfReader(str(path))
    pages = [(page.extract_text() or "") for page in reader.pages]
    return "\n\n".join(pages), "pypdf"


def kindle_to_text(path: Path) -> tuple[str, str]:
    if shutil.which("ebook-convert"):
        out = Path(tempfile.mkstemp(suffix=".txt")[1])
        subprocess.run(
            ["ebook-convert", str(path), str(out), "--enable-heuristics"],
            check=True,
            capture_output=True,
        )
        return out.read_text(encoding="utf-8", errors="replace"), "calibre"

    try:
        import mobi  # type: ignore
    except ImportError:
        die(
            "Kindle formats need a converter:\n"
            "  pip install mobi        (or kindleunpack)\n"
            "  ebook-convert           (Calibre, if installed)\n"
            "Simplest: convert to EPUB once, or read it with the agent directly."
        )
    tempdir, _extracted = mobi.extract(str(path))
    for candidate in Path(tempdir).rglob("*.epub"):
        return epub_to_text(candidate), "mobi+pypdf"
    for candidate in Path(tempdir).rglob("*.html"):
        return html_to_text(candidate.read_text(encoding="utf-8", errors="replace")), "mobi"
    die(f"mobi extraction produced nothing usable in {tempdir}")


def to_text(src: Path, pdf_engine: str = "auto") -> tuple[str, str]:
    suffix = src.suffix.lower()

    if suffix in TEXT_FORMATS:
        return src.read_text(encoding="utf-8", errors="replace"), "direct"

    if suffix in HTML_FORMATS:
        return html_to_text(src.read_text(encoding="utf-8", errors="replace")), "html"

    if suffix == ".epub":
        return epub_to_text(src), "epub (stdlib)"

    if suffix == ".pdf":
        return pdf_to_text(src, pdf_engine)
    if suffix in KINDLE_FORMATS:
        return kindle_to_text(src)

    if zipfile.is_zipfile(src):  # misnamed EPUB
        return epub_to_text(src), "epub (stdlib)"

    die(f"unsupported input: {src.suffix}. Supported: .epub .pdf .txt .md .html")


# ------------------------------------------------------------ splitting


def looks_like_heading(line: str) -> tuple[int, str] | None:
    s = line.strip()
    if not (1 <= len(s) <= 90):
        return None
    m = MD_HEADING.match(s)
    if m:
        title = re.sub(r"\s+", " ", m.group(2)).strip()
        if len(title) >= 2:
            return (1 if len(m.group(1)) == 1 else 2), title
    if s.endswith((".", ",", ";", ":")) and not WORD_HEADING.match(s):
        return None
    if WORD_HEADING.match(s) and len(s) <= 70:
        return 1, re.sub(r"\s+", " ", s).strip()
    m = NUM_HEADING.match(s)
    if m:
        return 2, re.sub(r"\s+", " ", s).strip()
    return None


def collect_headings(text: str) -> list[tuple[int, int, int, str]]:
    out: list[tuple[int, int, int, str]] = []
    offset = 0
    for lineno, line in enumerate(text.splitlines(keepends=True)):
        hit = looks_like_heading(line)
        if hit:
            out.append((offset, hit[0], lineno, hit[1]))
        offset += len(line)
    return out


def norm_title(title: str) -> str:
    t = re.sub(r"(?:\s{2,}|[.\u00b7]{2,})\s*\d+$", "", title)  # "title .... 12"
    t = re.sub(r"[^\w\s]+", " ", t.lower())
    return re.sub(r"\s+", " ", t).strip()


def drop_toc(entries):
    """Drop table-of-contents entries: a heading that a later heading repeats
    exactly or extends (`chapter 1` then `chapter 1 why we read`). The body
    heading wins; when the TOC line is the fuller one, its wording is borrowed."""
    norms = [norm_title(e[3]) for e in entries]
    titles = [e[3] for e in entries]
    keep = [True] * len(entries)
    for i, a in enumerate(norms):
        if len(a) < 5:
            continue
        for j in range(i + 1, len(norms)):
            b = norms[j]
            if len(b) >= 5 and (b.startswith(a) or a.startswith(b)):
                keep[i] = False
                if len(a) > len(b):
                    titles[j] = entries[i][3]
                break
    return [(o, lv, ln, titles[i]) for i, (o, lv, ln, _t) in enumerate(entries) if keep[i]]


def choose_level(entries, text_len: int) -> int | None:
    """Split on the heading level whose median section is closest to one read."""
    best: tuple[float, int] | None = None
    for level in (1, 2):
        group = [e for e in entries if e[1] == level]
        if len(group) < 2:
            continue
        sizes = []
        for i, entry in enumerate(group):
            end = group[i + 1][0] if i + 1 < len(group) else text_len
            sizes.append(max(end - entry[0], 1))
        median = sorted(sizes)[len(sizes) // 2]
        score = abs(math.log(median / 12000))
        if best is None or score < best[0]:
            best = (score, level)
    return best[1] if best else None


def slugify(value: str, limit: int = 48) -> str:
    value = re.sub(r"[^\w\s-]", "", value.lower())
    value = re.sub(r"[\s_]+", "-", value).strip("-")
    return (value[:limit].rstrip("-")) or "section"


def chapter_number(title: str, fallback: int) -> int:
    m = re.search(r"\b(?:chapter|part|book)\s+(\d{1,3})\b", title, re.IGNORECASE)
    if m:
        return int(m.group(1))
    m = re.search(r"\b(?:chapter|part|book)\s+(one|two|three|four|five|six|seven|eight|nine|ten)\b", title, re.IGNORECASE)
    if m:
        return WORD_NUMBERS[m.group(1).lower()]
    return fallback


def paragraph_split(body: str, max_chars: int) -> list[str]:
    if len(body) <= max_chars:
        return [body]
    paras = re.split(r"\n\s*\n", body)
    chunks, current = [], ""
    for p in paras:
        if current and len(current) + len(p) + 2 > max_chars:
            chunks.append(current)
            current = p
        else:
            current = f"{current}\n\n{p}" if current else p
    if current:
        chunks.append(current)
    return chunks


def build_sections(text: str, max_chars: int, min_chars: int):
    entries = drop_toc(collect_headings(text))
    level = choose_level(entries, len(text))
    if level:
        group = [e for e in entries if e[1] == level]
        if len(group) >= 2:
            entries = group
    headings = entries

    if len(headings) < 2:
        windows = paragraph_split(text.strip(), max_chars)
        return [(f"Part {i + 1}", w) for i, w in enumerate(windows)]

    sections: list[tuple[str, str]] = []
    front = text[: headings[0][0]].strip()
    if len(front) > 600:
        sections.append(("Front matter", front))

    for i, (offset, _level, _lineno, title) in enumerate(headings):
        end = headings[i + 1][0] if i + 1 < len(headings) else len(text)
        body = text[offset:end]
        first_nl = body.find("\n")
        if first_nl != -1 and MD_HEADING.match(body.split("\n", 1)[0].strip()):
            body = body[first_nl + 1 :]
        sections.append((title, body.strip()))

    # A stub is a TOC line, part divider or one-liner: merge it forward once.
    # Keep the stub's title when it names a chapter and the next heading does not,
    # so "## Chapter 3" followed by "### 3.1 ..." still names chapter 3.
    merged: list[tuple[str, str]] = []
    carry = ""
    carry_title = ""
    just_merged = False
    for title, body in sections:
        if carry or carry_title:
            body = f"{carry}\n\n{body}".strip()
            if carry_title and WORD_HEADING.match(carry_title) and not WORD_HEADING.match(title):
                title = carry_title
            carry = ""
            carry_title = ""
            just_merged = True
        is_stub = len(body) < min_chars and body.count("\n\n") < 2
        if is_stub and not just_merged:
            carry, carry_title = body, title
            continue
        merged.append((title, body))
        just_merged = False
    if carry:
        if merged:
            merged[-1] = (merged[-1][0], f"{merged[-1][1]}\n\n{carry}".strip())
        else:
            merged.append(("Body", carry))

    out: list[tuple[str, str]] = []
    for title, body in merged:
        parts = paragraph_split(body, max_chars)
        if len(parts) == 1:
            out.append((title, body))
        else:
            for n, part in enumerate(parts, 1):
                out.append((f"{title} ({n}/{len(parts)})", part))
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("source", help="path to .epub/.pdf/.txt/...")
    ap.add_argument("--out", default=None, help="workspace root (default ./<slug> in the current directory)")
    ap.add_argument("--title", default=None, help="book title (default: filename)")
    ap.add_argument("--max-chars", type=int, default=25000)
    ap.add_argument("--min-chars", type=int, default=400, help="merge sections shorter than this (TOC lines, part dividers)")
    ap.add_argument(
        "--pdf-engine",
        default="auto",
        choices=("auto", "marker", "pymupdf", "pdftotext", "pypdf"),
        help="PDF extractor. auto: marker if on PATH, else pymupdf4llm, pdftotext, pypdf",
    )
    args = ap.parse_args()

    src = Path(args.source).expanduser().resolve()
    if not src.exists():
        die(f"no such file: {src}")

    title = args.title or src.stem.replace("_", " ").replace("-", " ").strip()
    out_root = Path(args.out).expanduser().resolve() if args.out else Path.cwd() / slugify(title)
    source_dir = out_root / "source"
    source_dir.mkdir(parents=True, exist_ok=True)

    text, how = to_text(src, args.pdf_engine)
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    if len(text.strip()) < 500:
        die("extracted text is nearly empty — scanned PDF? see reference/ingest.md")

    sections = build_sections(text, args.max_chars, args.min_chars)
    if not sections:
        die("could not find any content")

    rows = []
    used: set[int] = set()
    for i, (sec_title, body) in enumerate(sections, 1):
        num = chapter_number(sec_title, i)
        while num in used:
            num += 1
        used.add(num)
        name = f"{num:02d}-{slugify(sec_title)}.md"
        (source_dir / name).write_text(f"# {num:02d} · {sec_title}\n\n{body}\n", encoding="utf-8", newline="\n")
        rows.append((num, sec_title, len(body), name))

    index_lines = [f"# {title}", "", f"Source: `{src}` ({how})", f"Chapters: {len(rows)}", "",
                   "| ch | title | chars | file |", "|---|---|---|---|"]
    for num, sec_title, size, name in rows:
        index_lines.append(f"| {num:02d} | {sec_title.replace('|', '/')} | {size} | {name} |")
    (source_dir / "00-index.md").write_text("\n".join(index_lines) + "\n", encoding="utf-8")

    width = max((len(r[1]) for r in rows), default=10)
    print(f"workspace: {out_root}")
    print(f"source: {src.name} via {how}")
    print(f"{'ch':>3}  {'title':<{width}}  chars")
    for num, sec_title, size, _name in rows:
        print(f"{num:>3}  {sec_title[:width]:<{width}}  {size}")
    print(f"\n{len(rows)} chapters, {sum(r[2] for r in rows)} chars total")


if __name__ == "__main__":
    main()
