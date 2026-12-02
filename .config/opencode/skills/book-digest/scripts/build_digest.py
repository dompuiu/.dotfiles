#!/usr/bin/env python3
"""Build a self-contained digest.html from a book-digest workspace.

    python build_digest.py ./my-book               # writes digest.html
    python build_digest.py ./my-book --open
    python build_digest.py ./my-book --merge       # also FULL-DIGEST.md

Reads PLAN.md, DIGEST.md and summaries/*.md; emits one HTML file with no
external requests. Read-state lives in this browser only.
"""

from __future__ import annotations

import argparse
import datetime
import html
import re
import sys
import webbrowser
from pathlib import Path

# ---------------------------------------------------------------- parsing

SECTION = re.compile(r"(?m)^##\s+(.+?)\s*$")
LABEL = re.compile(r"(?m)^\*\*(.+?)\*\*\s*:?\s*$")
HEAD_LABEL = re.compile(r"(?m)^#{2,6}\s+(.+?)\s*$")
LABELS = {
    "answers", "thesis", "the argument", "key ideas", "evidence",
    "concepts", "tension", "quote", "so what", "skim",
}
CH_NUM = re.compile(r"^(?:ch(?:apter)?\s*)?0*(\d{1,3})\b", re.IGNORECASE)
BULLET = re.compile(r"^[-*]\s+(.*)$")
ORDERED = re.compile(r"^\d+[.)]\s+(.*)$")
RULE_ROW = re.compile(r"^:?-{2,}:?$")


def esc(value: str) -> str:
    return html.escape(value or "", quote=True)


def inline(value: str) -> str:
    """Escape, then allow **bold**, *italic* and `code`."""
    out = esc(value.strip())
    out = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", out)
    out = re.sub(r"(?<!\*)\*([^*\s][^*]*?)\*(?!\*)", r"<i>\1</i>", out)
    out = re.sub(r"`([^`]+)`", r"<code>\1</code>", out)
    return out


def read(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8", errors="replace")
    except FileNotFoundError:
        return ""


def sections(text: str) -> list[tuple[str, str]]:
    chunks = SECTION.split(text)
    out = []
    for i in range(1, len(chunks), 2):
        out.append((chunks[i].strip(), chunks[i + 1] if i + 1 < len(chunks) else ""))
    return out


def chapter_id(title: str) -> str:
    m = CH_NUM.match(title)
    if m:
        return f"ch{int(m.group(1)):02d}"
    return "ch-" + re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")[:24]


def chapter_title(title: str) -> str:
    m = CH_NUM.match(title)
    if m:
        return title[m.end():].lstrip(" ·:.—-–\t") or title
    return title


def normalize_labels(text: str) -> str:
    """Turn `## The argument` style heading labels back into **The argument**."""
    def repl(m: re.Match) -> str:
        title = m.group(1).strip().rstrip(":")
        if re.sub(r"\s+", " ", title).lower() in LABELS:
            return f"**{title}**"
        return m.group(0)

    return HEAD_LABEL.sub(repl, text)


def blocks(body: str) -> list[tuple[str, str]]:
    """Split a chapter body on **Label** lines -> [(label, text)]."""
    parts = LABEL.split(body)
    out: list[tuple[str, str]] = []
    head = parts[0].strip()
    if head:
        out.append(("", head))
    for i in range(1, len(parts), 2):
        label = re.sub(r"\s+", " ", parts[i]).strip().rstrip(":")
        text = parts[i + 1].strip() if i + 1 < len(parts) else ""
        out.append((label, text))
    return out


def md(text: str) -> str:
    """Small markdown subset: paragraphs, bullets, ordered lists, quotes."""
    lines = text.splitlines()
    out: list[str] = []
    i = 0
    while i < len(lines):
        s = lines[i].strip()
        if not s:
            i += 1
            continue

        if s.startswith(">"):
            quote = []
            while i < len(lines) and lines[i].strip().startswith(">"):
                quote.append(lines[i].strip()[1:].lstrip())
                i += 1
            while quote and not quote[-1].strip():
                quote.pop()
            cite = ""
            if quote and re.match(r"^[—–-]\s+", quote[-1].strip()):
                cite = re.sub(r"^[—–-]\s+", "", quote.pop().strip())
            while quote and not quote[-1].strip():
                quote.pop()
            body = " ".join(x for x in quote if x.strip())
            cite_html = f"<cite>{inline(cite)}</cite>" if cite else ""
            out.append(f"<blockquote><p>{inline(body)}</p>{cite_html}</blockquote>")
            continue

        if BULLET.match(s):
            items = []
            while i < len(lines):
                cur = lines[i].strip()
                if m := BULLET.match(cur):
                    items.append(m.group(1))
                elif items and cur and not cur.startswith(">") and not ORDERED.match(cur):
                    items[-1] += " " + cur
                else:
                    break
                i += 1
            out.append("<ul>" + "".join(f"<li>{inline(x)}</li>" for x in items) + "</ul>")
            continue

        if ORDERED.match(s):
            items = []
            while i < len(lines):
                cur = lines[i].strip()
                if m := ORDERED.match(cur):
                    items.append(m.group(1))
                elif items and cur and not cur.startswith(">") and not BULLET.match(cur):
                    items[-1] += " " + cur
                else:
                    break
                i += 1
            out.append("<ol>" + "".join(f"<li>{inline(x)}</li>" for x in items) + "</ol>")
            continue

        para = []
        while i < len(lines):
            cur = lines[i].strip()
            if not cur or cur.startswith(">") or BULLET.match(cur) or ORDERED.match(cur):
                break
            para.append(cur)
            i += 1
        out.append(f"<p>{inline(' '.join(para))}</p>")
    return "\n".join(out)


def table(text: str) -> str:
    rows: list[list[str]] = []
    for line in text.splitlines():
        s = line.strip()
        if not s.startswith("|"):
            continue
        cells = [c.strip() for c in s.strip("|").split("|")]
        if all(RULE_ROW.fullmatch(c or "-") for c in cells):
            continue
        rows.append(cells)
    if not rows:
        return ""
    head, body = rows[0], rows[1:]
    thead = "".join(f"<th>{inline(c)}</th>" for c in head)
    tbody = "".join(
        "<tr>" + "".join(f"<td>{inline(c)}</td>" for c in row) + "</tr>" for row in body
    )
    return f"<table><thead><tr>{thead}</tr></thead><tbody>{tbody}</tbody></table>"


def plan_items(text: str) -> list[tuple[str, str]]:
    items = []
    for line in text.splitlines():
        m = re.match(r"^[-*]\s+([^:]+):\s*(.+)$", line.strip())
        if m:
            items.append((m.group(1).strip(), m.group(2).strip()))
    return items


def parse_index(text: str) -> list[dict]:
    rows = []
    for line in text.splitlines():
        s = line.strip()
        if not s.startswith("|"):
            continue
        cells = [c.strip() for c in s.strip("|").split("|")]
        if len(cells) < 2 or not cells[0].isdigit():
            continue
        rows.append({"id": f"ch{int(cells[0]):02d}", "title": cells[1], "summary": None})
    return rows


def parse_summaries(folder: Path) -> dict[str, dict]:
    out: dict[str, dict] = {}
    if not folder.is_dir():
        return out
    for path in sorted(folder.glob("*.md")):
        text = normalize_labels(read(path))
        found = sections(text)
        if found:
            heading, body = found[0]
        else:
            # Heading-style files: `# 03 · Title` then label headings.
            m = re.match(r"(?m)^#\s+(.+?)\s*$", text)
            if not m:
                continue
            heading = m.group(1)
            body = text[m.end():]
        out[chapter_id(heading)] = {
            "title": chapter_title(heading),
            "blocks": blocks(body),
            "words": len(body.split()),
            "file": path.name,
        }
    return out


def parse_digest(text: str) -> dict[str, str]:
    return {heading.lower(): body for heading, body in sections(text)}


def digest_title(text: str) -> str:
    m = re.match(r"(?m)^#\s+(?:DIGEST|Digest)\s*[—–-]\s*(.+?)\s*$", text)
    return m.group(1) if m else ""


def chapter_map(text: str) -> dict[str, dict]:
    """Rows from the DIGEST.md chapter-map table keyed by chapter id."""
    out: dict[str, dict] = {}
    for line in text.splitlines():
        s = line.strip()
        if not s.startswith("|"):
            continue
        cells = [c.strip() for c in s.strip("|").split("|")]
        if len(cells) < 3 or not cells[0].isdigit():
            continue
        out[f"ch{int(cells[0]):02d}"] = {"title": cells[1], "takeaway": cells[2]}
    return out


# ---------------------------------------------------------------- slop scan
# Rules and rationale: reference/unslop.md. Warnings only, unless --strict.

SLOP_WORDS = (
    "additionally", "crucial", "delve", "delves", "enhance", "enhances", "foster",
    "fosters", "landscape", "pivotal", "showcase", "showcases", "testament",
    "underscore", "underscores", "vibrant", "leverage", "leverages", "utilize",
    "utilizes", "robust", "seamless", "holistic", "myriad", "tapestry", "realm",
    "unpack", "unpacks", "navigate", "navigates", "explore", "explores",
    "exploring", "game-changer",
)

SLOP_PHRASES = (
    (r"\bserves as\b", "serves as"),
    (r"\bstands as\b", "stands as"),
    (r"\bboasts\b", "boasts"),
    (r"\bfeatures\b", "features"),
    (r"\bnot just\b", "not just X but Y"),
    (r"\bnot only\b[^.]*\bbut\b", "not only X but Y"),
    (r"\bin order to\b", "in order to"),
    (r"\bit is important to note\b", "filler"),
    (r"\bshed light\b", "shed light"),
    (r"\bexperts (?:believe|say|agree)\b", "vague attribution"),
    (r"\bparadigm\b", "abstract noun"),
    (r"\bnorth star\b", "abstract noun"),
    (r"\bflywheel\b", "abstract noun"),
)

DASH = re.compile(r"\u2014|(?<!\d)\u2013|\u2013(?!\d)")


def slop_scan(text: str, where: str) -> list[tuple[str, int, str]]:
    hits: list[tuple[str, int, str]] = []
    in_quote = False
    for n, raw in enumerate(text.splitlines(), 1):
        s = raw.strip()
        if s.startswith(">"):
            in_quote = True
            continue
        if in_quote:
            if not s:
                in_quote = False
            continue
        if not s or s.startswith("#") or LABEL.fullmatch(s) or RULE_ROW.fullmatch(s):
            continue
        low = s.lower()
        for word in SLOP_WORDS:
            if re.search(rf"\b{re.escape(word)}\b", low):
                hits.append((where, n, word))
        for pattern, label in SLOP_PHRASES:
            if re.search(pattern, low):
                hits.append((where, n, label))
        if DASH.search(s) or re.search(r"\s-\s", s):
            hits.append((where, n, "dash as punctuation"))
    return hits


# ---------------------------------------------------------------- render


def chapter_card(ch: dict) -> str:
    data = ch["summary"]
    title = ch["title"] or (data["title"] if data else ch["id"])
    take = ch.get("takeaway", "")
    words = f'{data["words"]:,} words' if data else "not summarized"
    take_html = f'<p class="take">{inline(take)}</p>' if take else ""

    if data:
        body = []
        for label, text in data["blocks"]:
            if not label:
                body.append(md(text))
            elif label.lower() == "quote":
                body.append(f'<h3>{esc(label)}</h3>{md(text)}')
            else:
                body.append(f'<h3>{esc(label)}</h3>{md(text)}')
        body_html = "\n".join(body)
    else:
        body_html = '<p class="empty">Not summarized yet.</p>'

    num = re.sub(r"^ch", "", ch["id"])
    return f"""<article class="card ch" id="{ch['id']}" data-id="{ch['id']}">
<header class="chead">
<label class="read" title="Mark as read"><input type="checkbox" data-read="{ch['id']}"><span></span></label>
<span class="num">{num}</span>
<h2>{esc(title)}</h2>
<span class="meta">{words}</span>
<button class="fold" type="button" aria-expanded="true" title="Collapse">−</button>
</header>
{take_html}
<div class="sbody">{body_html}</div>
</article>"""


TITLES = {
    "thesis": "Thesis",
    "chapter map": "Chapter map",
    "big ideas": "Big ideas",
    "how it fits": "How it fits",
    "read / skip": "Read / skip",
    "read/skip": "Read / skip",
}


def overview_card(digest: dict[str, str], title: str) -> str:
    order = [k for k in digest if k]
    body = []
    for key in order:
        label = TITLES.get(key, key.capitalize())
        text = digest[key]
        if key in {"chapter map", "chapters"}:
            body.append(f"<h3>{esc(label)}</h3>{table(text)}")
        else:
            body.append(f"<h3>{esc(label)}</h3>{md(text)}")
    if not body:
        body = ['<p class="empty">DIGEST.md is empty. Summarize the chapters first.</p>']
    return f"""<article class="card overview" id="overview">
<header class="chead"><span class="num">§</span><h2>{esc(title)}</h2></header>
<div class="sbody">{''.join(body)}</div>
</article>"""


def build_markdown(root: Path, title: str, digest_text: str, summaries: dict[str, dict]) -> str:
    body = re.sub(r"\A#\s+.*\n+", "", digest_text.strip())
    parts = [f"# {title}\n", body, "\n\n---\n"]
    for cid in sorted(summaries):
        parts.append(f"\n<!-- {summaries[cid]['file']} -->\n")
        parts.append(read(root / "summaries" / summaries[cid]["file"]).strip())
        parts.append("\n\n---\n")
    return "\n".join(parts).rstrip("-\n ") + "\n"


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("workspace", nargs="?", default=".", help="book workspace (default .)")
    ap.add_argument("--out", default=None, help="output file (default <workspace>/digest.html)")
    ap.add_argument("--open", action="store_true", help="open in the default browser")
    ap.add_argument("--merge", action="store_true", help="also write FULL-DIGEST.md")
    ap.add_argument("--strict", action="store_true", help="exit non-zero if slop is found")
    args = ap.parse_args()

    root = Path(args.workspace).expanduser().resolve()
    if not root.is_dir():
        print(f"error: not a directory: {root}", file=sys.stderr)
        raise SystemExit(1)

    plan_text = read(root / "PLAN.md")
    digest_text = read(root / "DIGEST.md")
    index_text = read(root / "source" / "00-index.md")
    summaries = parse_summaries(root / "summaries")
    digest = parse_digest(digest_text)
    map_rows = chapter_map(digest.get("chapter map", "") or digest.get("chapters", ""))

    hits = slop_scan(digest_text, "DIGEST.md")
    for data in summaries.values():
        hits += slop_scan(read(root / "summaries" / data["file"]), data["file"])

    plan = plan_items(plan_text)
    title = (
        digest_title(digest_text)
        or next((v for k, v in plan if k.lower() in {"title", "book"}), "")
        or root.name
    )

    # Order: index first, then any summary the index does not know about.
    order: list[dict] = parse_index(index_text)
    known = {c["id"] for c in order}
    for cid, data in summaries.items():
        if cid not in known:
            order.append({"id": cid, "title": data["title"], "summary": None})

    for ch in order:
        ch["summary"] = summaries.get(ch["id"])
        row = map_rows.get(ch["id"], {})
        ch["title"] = ch["title"] or row.get("title", "")
        ch["takeaway"] = row.get("takeaway", "")

    if not order:
        print(f"error: no source/00-index.md and no summaries/*.md in {root}", file=sys.stderr)
        raise SystemExit(1)

    done = sum(1 for c in order if c["summary"])
    total_words = sum(c["summary"]["words"] for c in order if c["summary"])

    cards = [overview_card(digest, title)] + [chapter_card(c) for c in order]
    toc = "".join(
        f'<li data-id="{c["id"]}"><a href="#{c["id"]}"><span class="n">{re.sub("^ch", "", c["id"])}</span>'
        f'{esc(c["title"] or c["id"])}</a></li>'
        for c in order
    )
    chips = [f"{done} of {len(order)} chapters", f"{total_words:,} words"]
    for key, value in plan[:3]:
        if key.lower() in {"depth", "language", "focus"}:
            chips.append(f"{key}: {value}")
    chip_html = "".join(f'<span class="chip">{esc(c)}</span>' for c in chips)

    page = (
        PAGE.replace("@@TITLE@@", esc(title))
        .replace("@@CHIPS@@", chip_html)
        .replace("@@DONE@@", str(done))
        .replace("@@TOTAL@@", str(len(order)))
        .replace("@@DATE@@", datetime.datetime.now().astimezone().date().isoformat())
        .replace("@@ROOT@@", esc(str(root)))
        .replace("@@TOC@@", toc or '<li class="empty">No chapters.</li>')
        .replace("@@CARDS@@", "\n".join(cards))
    )

    out = Path(args.out).expanduser().resolve() if args.out else root / "digest.html"
    out.write_text(page, encoding="utf-8")
    print(f"wrote {out}")
    print(f"{done}/{len(order)} chapters · {total_words:,} words")

    if args.merge:
        merged = root / "FULL-DIGEST.md"
        merged.write_text(build_markdown(root, title, digest_text, summaries), encoding="utf-8")
        print(f"wrote {merged}")

    if hits:
        for where, line, label in hits[:20]:
            print(f"slop: {where}:{line}  {label}", file=sys.stderr)
        if len(hits) > 20:
            print(f"slop: ... {len(hits) - 20} more", file=sys.stderr)
        print(f"{len(hits)} slop warnings (reference/unslop.md)", file=sys.stderr)
        if args.strict:
            raise SystemExit(1)
    else:
        print("slop: clean")

    if args.open:
        webbrowser.open(out.as_uri())


PAGE = """<!doctype html>
<html lang="en" data-theme="auto"><head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>@@TITLE@@ — digest</title>
<style>
:root{--bg:#fbfaf7;--fg:#16161a;--mut:#6b6b76;--line:#e2dfd8;--card:#fff;--acc:#2f6f4e;--code:#f1efe9}
@media(prefers-color-scheme:dark){:root{--bg:#131316;--fg:#e8e6e1;--mut:#9a9aa4;--line:#2b2b31;--card:#1a1a1f;--acc:#7fc4a0;--code:#232329}}
html[data-theme="dark"]{--bg:#131316;--fg:#e8e6e1;--mut:#9a9aa4;--line:#2b2b31;--card:#1a1a1f;--acc:#7fc4a0;--code:#232329}
html[data-theme="light"]{--bg:#fbfaf7;--fg:#16161a;--mut:#6b6b76;--line:#e2dfd8;--card:#fff;--acc:#2f6f4e;--code:#f1efe9}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--fg);font:16px/1.65 ui-sans-serif,-apple-system,"Segoe UI",Inter,system-ui,sans-serif}
header.top{padding:2.2rem 1.4rem 1rem;max-width:75rem;margin:0 auto}
h1{font-size:clamp(1.6rem,3.4vw,2.3rem);line-height:1.15;margin:0 0 .6rem;letter-spacing:-.02em}
.chips{display:flex;flex-wrap:wrap;gap:.4rem;margin:.3rem 0 .9rem}
.chip{font-size:.72rem;text-transform:uppercase;letter-spacing:.06em;color:var(--mut);border:1px solid var(--line);border-radius:999px;padding:.16rem .58rem}
.bar{height:6px;background:var(--line);border-radius:99px;overflow:hidden;max-width:75rem}
.bar>span{display:block;height:100%;background:var(--acc);border-radius:99px;transition:width .2s}
.barline{display:flex;justify-content:space-between;font-size:.78rem;color:var(--mut);margin:.35rem 0 0;max-width:75rem}
.tools{display:flex;gap:.5rem;align-items:center;margin:.9rem 0 0;flex-wrap:wrap;max-width:75rem}
.tools input{flex:1 1 14rem;font:inherit;font-size:.9rem;padding:.45rem .7rem;border:1px solid var(--line);border-radius:8px;background:var(--card);color:var(--fg)}
.tools input:focus{outline:2px solid var(--acc);outline-offset:1px}
.tools button{font:inherit;font-size:.8rem;background:none;border:1px solid var(--line);color:var(--mut);padding:.34rem .7rem;border-radius:7px;cursor:pointer}
.tools button:hover{color:var(--fg);border-color:var(--fg)}
.wrap{display:grid;grid-template-columns:16rem minmax(0,1fr);gap:2rem;max-width:75rem;margin:0 auto;padding:1.2rem 1.4rem 5rem}
aside{position:sticky;top:1rem;align-self:start;max-height:calc(100vh - 2rem);overflow:auto;font-size:.88rem}
aside h2{font-size:.72rem;text-transform:uppercase;letter-spacing:.08em;color:var(--mut);margin:.2rem 0 .6rem}
aside ol{list-style:none;margin:0;padding:0}
aside li{margin:0}
aside a{display:flex;gap:.55rem;color:var(--mut);text-decoration:none;padding:.28rem .4rem;border-radius:6px;line-height:1.35}
aside a:hover{background:var(--code);color:var(--fg)}
aside li[data-read="1"] a{color:var(--fg)}
aside li[data-read="1"] a::after{content:"✓";color:var(--acc);margin-left:auto}
aside .n{font-variant-numeric:tabular-nums;color:var(--mut);min-width:1.4em}
main{min-width:0}
.card{background:var(--card);border:1px solid var(--line);border-radius:11px;padding:1.2rem 1.4rem;margin:0 0 1.1rem}
.chead{display:flex;align-items:center;gap:.6rem;flex-wrap:wrap}
.chead h2{font-size:1.08rem;margin:0;flex:1 1 auto;line-height:1.3}
.num{color:var(--mut);font-variant-numeric:tabular-nums;font-weight:400;font-size:.95rem}
.meta{font-size:.72rem;color:var(--mut);white-space:nowrap}
.take{margin:.45rem 0 0;color:var(--mut);font-size:.94rem;font-style:italic;max-width:62ch}
.fold{font:inherit;font-size:.9rem;line-height:1;background:none;border:1px solid var(--line);color:var(--mut);width:1.7rem;height:1.7rem;border-radius:6px;cursor:pointer}
.fold:hover{color:var(--fg);border-color:var(--fg)}
.folded .sbody{display:none}
.read{display:inline-flex;cursor:pointer}
.read input{position:absolute;opacity:0;width:0;height:0}
.read span{display:block;width:1.05rem;height:1.05rem;border:1.5px solid var(--line);border-radius:4px;position:relative}
.read input:checked+span{background:var(--acc);border-color:var(--acc)}
.read input:checked+span::after{content:"";position:absolute;left:.3rem;top:.08rem;width:.28rem;height:.55rem;border:solid var(--bg);border-width:0 2px 2px 0;transform:rotate(45deg)}
.read input:focus-visible+span{outline:2px solid var(--acc);outline-offset:2px}
.sbody{margin-top:.9rem}
.sbody h3{font-size:.72rem;text-transform:uppercase;letter-spacing:.08em;color:var(--mut);margin:1.5rem 0 .5rem;padding-bottom:.25rem;border-bottom:1px solid var(--line)}
.sbody h3:first-child{margin-top:.2rem}
.sbody p{margin:.55rem 0;max-width:68ch}
.sbody ul,.sbody ol{margin:.5rem 0;padding-left:1.2rem;max-width:68ch}
.sbody li{margin:.35rem 0}
.sbody b{font-weight:600}
.sbody code{background:var(--code);padding:.05rem .3rem;border-radius:4px;font-size:.9em}
blockquote{margin:.9rem 0;padding:.6rem 1rem;border-left:3px solid var(--acc);background:color-mix(in srgb,var(--code) 60%,transparent);border-radius:0 7px 7px 0}
blockquote p{margin:0;font-style:italic}
blockquote cite{display:block;margin-top:.35rem;font-size:.78rem;font-style:normal;color:var(--mut);letter-spacing:.02em}
table{border-collapse:collapse;width:100%;margin:.7rem 0;font-size:.9rem}
th,td{text-align:left;padding:.4rem .55rem;border-bottom:1px solid var(--line);vertical-align:top}
th{font-size:.72rem;text-transform:uppercase;letter-spacing:.06em;color:var(--mut);font-weight:500}
td:first-child{color:var(--mut);font-variant-numeric:tabular-nums;white-space:nowrap}
.empty{color:var(--mut);font-style:italic;font-size:.92rem}
.overview{border-color:var(--acc)}
footer{max-width:75rem;margin:0 auto;padding:0 1.4rem 3rem;color:var(--mut);font-size:.74rem}
@media(max-width:56rem){.wrap{grid-template-columns:1fr;gap:1rem}aside{position:static;max-height:none;border-bottom:1px solid var(--line);padding-bottom:.8rem}aside ol{columns:2;column-gap:1rem}}
@media(max-width:34rem){aside ol{columns:1}}
@media print{aside,.tools,.fold,.read{display:none}.wrap{display:block;padding:0}.sbody{display:block!important}body{background:#fff;color:#000}.card{break-inside:avoid;border-color:#ccc}a{color:#000}}
</style>
</head>
<body>
<header class="top">
<h1>@@TITLE@@</h1>
<div class="chips">@@CHIPS@@</div>
<div class="bar"><span id="bar" style="width:0%"></span></div>
<div class="barline"><span id="readcount">0 read</span><span>@@DONE@@ / @@TOTAL@@ summarized</span></div>
<div class="tools">
<input id="filter" type="search" placeholder="Filter chapters and summaries…" autocomplete="off">
<button id="foldall" type="button">Collapse all</button>
<button id="theme" type="button" title="Toggle theme">◐</button>
</div>
</header>
<div class="wrap">
<aside>
<h2>Chapters</h2>
<ol id="toc">@@TOC@@</ol>
</aside>
<main>@@CARDS@@</main>
</div>
<footer>Generated @@DATE@@ from @@ROOT@@ · read-state lives in this browser only. Rebuild with <code>build_digest.py</code>.</footer>
<script>
(function(){
  var KEY='book-digest:'+document.title;
  var store={read:{}};
  try{var raw=JSON.parse(localStorage.getItem(KEY)||'{}');if(raw&&typeof raw==='object'){store.read=raw.read||{};store.theme=raw.theme}}catch(e){}
  function save(){try{localStorage.setItem(KEY,JSON.stringify(store))}catch(e){}}

  var cards=[].slice.call(document.querySelectorAll('.card.ch'));
  var tocItems=[].slice.call(document.querySelectorAll('#toc li[data-id]'));
  var boxes=[].slice.call(document.querySelectorAll('input[data-read]'));
  var bar=document.getElementById('bar');
  var count=document.getElementById('readcount');

  function paint(){
    var read=0;
    boxes.forEach(function(b){
      var on=!!store.read[b.dataset.read];
      b.checked=on;
      if(on) read++;
    });
    tocItems.forEach(function(li){
      li.setAttribute('data-read',store.read[li.dataset.id]?'1':'0');
    });
    var pct=cards.length?Math.round(100*read/cards.length):0;
    bar.style.width=pct+'%';
    count.textContent=read+' of '+cards.length+' read';
  }

  document.addEventListener('change',function(e){
    var b=e.target.closest('input[data-read]'); if(!b) return;
    if(b.checked) store.read[b.dataset.read]=true; else delete store.read[b.dataset.read];
    save(); paint();
  });
  paint();

  // fold
  document.addEventListener('click',function(e){
    var f=e.target.closest('.fold'); if(!f) return;
    var card=f.closest('.card');
    var folded=card.classList.toggle('folded');
    f.textContent=folded?'+':'−';
    f.setAttribute('aria-expanded',String(!folded));
  });
  var allFolded=false;
  document.getElementById('foldall').addEventListener('click',function(){
    allFolded=!allFolded;
    cards.forEach(function(card){
      card.classList.toggle('folded',allFolded);
      var f=card.querySelector('.fold');
      if(f){f.textContent=allFolded?'+':'−';f.setAttribute('aria-expanded',String(!allFolded));}
    });
    this.textContent=allFolded?'Expand all':'Collapse all';
  });

  // filter
  var filter=document.getElementById('filter');
  filter.addEventListener('input',function(){
    var q=filter.value.trim().toLowerCase();
    cards.forEach(function(card){
      var hit=!q||card.textContent.toLowerCase().indexOf(q)!==-1;
      card.hidden=!hit;
      if(hit&&q) card.classList.remove('folded');
    });
    tocItems.forEach(function(li){
      var card=document.getElementById(li.dataset.id);
      li.hidden=!!(card&&card.hidden);
    });
  });

  // theme
  var themeBtn=document.getElementById('theme');
  if(store.theme&&store.theme!=='auto') document.documentElement.dataset.theme=store.theme;
  themeBtn.addEventListener('click',function(){
    var cur=document.documentElement.dataset.theme||'auto';
    var next=cur==='dark'?'light':cur==='light'?'auto':'dark';
    if(next==='auto') document.documentElement.removeAttribute('data-theme');
    else document.documentElement.dataset.theme=next;
    store.theme=next; save();
  });

  // open the chapter a hash points at
  function jump(){
    var id=(location.hash||'').slice(1); if(!id) return;
    var card=document.getElementById(id); if(!card) return;
    card.classList.remove('folded');
    var f=card.querySelector('.fold'); if(f){f.textContent='−';f.setAttribute('aria-expanded','true')}
    card.scrollIntoView({block:'start'});
  }
  window.addEventListener('hashchange',jump);
  jump();
})();
</script>
</body></html>
"""

if __name__ == "__main__":
    main()
