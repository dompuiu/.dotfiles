#!/usr/bin/env python3
"""Build a self-contained study.html from a deep-read workspace.

    python build_page.py ~/books/my-book           # writes ~/books/my-book/study.html
    python build_page.py ~/books/my-book --open

Reads PLAN.md, MAP.md, NOTES.md, QUESTIONS.md and PROGRESS.md; emits one HTML
file with no external requests. Everything is self-graded in localStorage.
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
CH_NUM = re.compile(r"^(?:ch(?:apter)?\s*)?0*(\d{1,3})\b", re.IGNORECASE)


def esc(value: str) -> str:
    return html.escape(value or "", quote=True)


def inline(value: str) -> str:
    """Escape, then allow **bold** and `code`."""
    out = esc(value.strip())
    out = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", out)
    out = re.sub(r"`([^`]+)`", r"<code>\1</code>", out)
    return out


def read(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8", errors="replace")
    except FileNotFoundError:
        return ""


def sections(text: str) -> list[tuple[str, str]]:
    """Split on '## ' headings -> [(heading, body)]."""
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
        rest = title[m.end():].lstrip(" ·:.—-–\t")
        return rest or title
    return title


def parse_map(text: str) -> dict[str, dict]:
    out: dict[str, dict] = {}
    for heading, body in sections(text):
        fields: dict[str, str] = {}
        last = None
        for line in body.splitlines():
            m = re.match(r"^\*\*(.+?):\*\*\s*(.*)$", line.strip())
            if m:
                last = m.group(1).strip()
                fields[last] = m.group(2).strip()
            elif last and line.strip():
                fields[last] = f"{fields[last]} {line.strip()}".strip()
        out[chapter_id(heading)] = {"title": chapter_title(heading), "fields": fields}
    return out


def parse_notes(text: str) -> dict[str, dict]:
    out: dict[str, dict] = {}
    for heading, body in sections(text):
        bullets, teach = [], ""
        for line in body.splitlines():
            s = line.strip()
            m = re.match(r"^\*\*Teach-back:\*\*\s*(.*)$", s)
            if m:
                teach = m.group(1).strip().strip('"')
            elif s.startswith(("- ", "* ")):
                bullets.append(s[2:].strip())
        out[chapter_id(heading)] = {
            "title": chapter_title(heading),
            "bullets": bullets,
            "teach": teach,
        }
    return out


def parse_questions(text: str) -> dict[str, list[dict]]:
    out: dict[str, list[dict]] = {}
    for heading, body in sections(text):
        qs = []
        blocks = re.split(r"(?m)^###\s+(\w+)\s*$", body)
        current: dict[str, str] = {}
        for i in range(1, len(blocks), 2):
            key = blocks[i].strip().lower()
            value = blocks[i + 1].strip() if i + 1 < len(blocks) else ""
            current[key] = value
            if key == "meta":
                qs.append(build_question(current))
                current = {}
        out[chapter_id(heading)] = qs
    return out


def build_question(raw: dict[str, str]) -> dict:
    q = {"q": raw.get("q", ""), "a": raw.get("a", ""), "level": "recall", "mastery": 0,
         "misses": 0, "asked": ""}
    for pair in raw.get("meta", "").split("|"):
        if ":" not in pair:
            continue
        key, value = pair.split(":", 1)
        key, value = key.strip().lower(), value.strip()
        if key in {"mastery", "misses"}:
            try:
                q[key] = int(float(value))
            except ValueError:
                pass
        elif key in {"level", "asked"}:
            q[key] = value
    return q


def parse_progress(text: str) -> tuple[list[dict], str]:
    rows: list[dict] = []
    header: list[str] = []
    for line in text.splitlines():
        s = line.strip()
        if not s.startswith("|"):
            continue
        cells = [c.strip() for c in s.strip("|").split("|")]
        if all(re.fullmatch(r":?-{2,}:?", c or "-") for c in cells):
            continue
        if not header:
            header = [c.lower() for c in cells]
            continue
        row: dict[str, str | float] = dict(zip(header, cells))
        if not row.get("ch"):
            continue
        try:
            row["mastery"] = float(str(row.get("mastery", "0") or 0))
        except ValueError:
            row["mastery"] = 0.0
        rows.append(row)
    nxt = ""
    m = re.search(r"(?ms)^##\s+Next\s*\n(.*)$", text)
    if m:
        nxt = " ".join(line.strip() for line in m.group(1).strip().splitlines() if line.strip())
    return rows, nxt


def parse_index(text: str) -> dict[str, dict]:
    """Chapter list from source/00-index.md, used before MAP.md exists."""
    out: dict[str, dict] = {}
    for line in text.splitlines():
        s = line.strip()
        if not s.startswith("|"):
            continue
        cells = [c.strip() for c in s.strip("|").split("|")]
        if len(cells) < 2 or not cells[0].isdigit():
            continue
        out[f"ch{int(cells[0]):02d}"] = {"title": cells[1], "fields": {}}
    return out


def parse_plan(text: str) -> list[tuple[str, str]]:
    items = []
    for line in text.splitlines():
        m = re.match(r"^[-*]\s+([^:]+):\s*(.+)$", line.strip())
        if m:
            items.append((m.group(1).strip(), m.group(2).strip()))
    return items


# ---------------------------------------------------------------- render

LEVELS = ["recall", "inference", "objection", "application"]


def score_class(mastery: int) -> str:
    if mastery >= 4:
        return "m-good"
    if mastery >= 2:
        return "m-mid"
    return "m-bad"


def study_card(cid: str, data: dict) -> str:
    m = data["map"]
    n = data["notes"]
    qs = data["questions"]
    title = m.get("title") or n.get("title") or cid
    num = re.sub(r"^ch", "", cid)
    meta = []
    if qs:
        asked = max((q["asked"] for q in qs if q["asked"]), default="")
        meta.append(f"{len(qs)} questions")
        if asked:
            meta.append(f"last {esc(asked)}")
    rows = []
    for key, value in m.get("fields", {}).items():
        if key.lower() == "predicted":
            continue
        rows.append(f"<dt>{esc(key)}</dt><dd>{inline(value)}</dd>")
    notes_html = ""
    if n.get("bullets"):
        notes_html = "<h3>My words</h3><ul>" + "".join(
            f"<li>{inline(b)}</li>" for b in n["bullets"]
        ) + "</ul>"
    teach_html = (
        f"<blockquote><span>teach-back</span>{inline(n['teach'])}</blockquote>"
        if n.get("teach")
        else ""
    )
    if not rows and not notes_html:
        body = '<p class="empty">Not read yet.</p>'
    else:
        body = (f'<dl>{"".join(rows)}</dl>' if rows else "") + notes_html + teach_html
    score = ""
    if qs:
        avg = sum(q["mastery"] for q in qs) / len(qs)
        score = f'<span class="pill {score_class(round(avg))}">{avg:.1f}</span>'
    return f"""<article class="card" id="{cid}">
<header><h2><a href="#{cid}"><span class="num">{num}</span>{esc(title)}</a></h2>
<span class="pill">{' · '.join(meta) or 'no questions'}</span>{score}</header>
{body}
</article>"""


def quiz_card(cid: str, index: int, q: dict, chapter: str) -> str:
    qid = f"{cid}-{index}"
    return f"""<div class="card quiz" data-id="{qid}" data-ch="{cid}">
<div class="qhead"><span class="tag">{cid}</span><span class="lvl">{esc(q['level'])}</span>
<span class="score {score_class(q['mastery'])}">{"—" if not q['mastery'] else q['mastery']}/5</span></div>
<p class="qt">{inline(q['q'])}</p>
<button class="reveal">Show answer</button>
<div class="ans" hidden><p>{inline(q['a'])}</p></div>
<div class="grades">
<button data-v="4">solid</button><button data-v="2">shaky</button><button data-v="0">missed</button>
</div>
</div>"""


def is_miss(q: dict) -> bool:
    return q["mastery"] <= 3 or q["misses"] > 0


def synthesis_card(n: dict) -> str:
    bullets = "".join(f"<li>{inline(b)}</li>" for b in n.get("bullets", []))
    return f'<article class="card syn"><h2><span class="num">§</span>Synthesis</h2><ul>{bullets}</ul></article>'


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("workspace", nargs="?", default=".", help="book workspace (default .)")
    ap.add_argument("--out", default=None, help="output file (default <workspace>/study.html)")
    ap.add_argument("--open", action="store_true", help="open in the default browser")
    args = ap.parse_args()

    root = Path(args.workspace).expanduser().resolve()
    if not root.is_dir():
        print(f"error: not a directory: {root}", file=sys.stderr)
        raise SystemExit(1)

    plan_text = read(root / "PLAN.md")
    map_text = read(root / "MAP.md")
    notes_text = read(root / "NOTES.md")
    q_text = read(root / "QUESTIONS.md")
    p_text = read(root / "PROGRESS.md")

    maps: dict[str, dict] = {}
    notes: dict[str, dict] = {}
    questions: dict[str, list] = {}

    if not any([map_text, notes_text, q_text]):
        index_text = read(root / "source" / "00-index.md")
        if not index_text:
            print(f"error: no MAP.md, NOTES.md or QUESTIONS.md in {root}", file=sys.stderr)
            raise SystemExit(1)
        maps = parse_index(index_text)

    plan = parse_plan(plan_text)
    maps = parse_map(map_text) if map_text else maps
    notes = parse_notes(notes_text)
    questions = parse_questions(q_text)
    progress, next_step = parse_progress(p_text)
    synthesis = notes.pop("ch-synthesis", None)

    order = [f"ch{int(r['ch']):02d}" for r in progress if r.get("ch", "").isdigit()]
    for cid in list(maps) + list(notes) + list(questions):
        if cid not in order:
            order.append(cid)
    order = [cid for cid in order if cid in maps or cid in notes or cid in questions]

    chapters = []
    for cid in order:
        chapters.append(
            {
                "id": cid,
                "map": maps.get(cid, {}),
                "notes": notes.get(cid, {}),
                "questions": questions.get(cid, []),
            }
        )

    total_q = sum(len(c["questions"]) for c in chapters)
    total_miss = sum(1 for c in chapters for q in c["questions"] if is_miss(q))
    done = sum(1 for r in progress if r.get("status") == "done")
    total_ch = len(progress) or len(chapters)
    pct = round(100 * done / total_ch) if total_ch else 0
    mastery_vals = [r["mastery"] for r in progress if r.get("mastery")]
    avg = f"{sum(mastery_vals) / len(mastery_vals):.1f}" if mastery_vals else "—"

    title = next((v for k, v in plan if k.lower() in {"title", "book"}), "") or root.name
    if not title:
        title = root.name

    study_html = "\n".join(study_card(c["id"], c) for c in chapters) or '<p class="empty">Nothing mapped yet.</p>'
    if synthesis:
        study_html += "\n" + synthesis_card(synthesis)

    quiz_blocks, miss_blocks = [], []
    for c in chapters:
        cards = [quiz_card(c["id"], i + 1, q, c["id"]) for i, q in enumerate(c["questions"])]
        if not cards:
            continue
        quiz_blocks.append(
            f'<h3 class="group">{esc(c["map"].get("title") or c["notes"].get("title") or c["id"])}</h3>'
            + "\n".join(cards)
        )
        missed = [quiz_card(c["id"], i + 1, q, c["id"]) for i, q in enumerate(c["questions"]) if is_miss(q)]
        if missed:
            miss_blocks.extend(missed)

    quiz_html = "\n".join(quiz_blocks) or '<p class="empty">No questions yet. Read a chapter first.</p>'
    miss_html = "\n".join(miss_blocks) or '<p class="empty">Nothing missed. Suspicious.</p>'

    plan_rows = "".join(f"<dt>{esc(k)}</dt><dd>{inline(v)}</dd>" for k, v in plan)
    syllabus = "".join(
        f'<li><a href="#{c["id"]}">{esc(c["map"].get("title") or c["notes"].get("title") or c["id"])}</a></li>'
        for c in chapters
    )
    plan_html = (
        (f"<dl>{plan_rows}</dl>" if plan_rows else '<p class="empty">No PLAN.md.</p>')
        + (f"<h3>Syllabus</h3><ol class='toc'>{syllabus}</ol>" if syllabus else "")
    )

    chips = [
        f"{len(chapters)} chapters",
        f"{total_q} questions",
        f"{total_miss} misses",
        f"avg mastery {avg}",
    ]
    chip_html = "".join(f'<span class="chip">{esc(c)}</span>' for c in chips)

    page = (
        PAGE.replace("@@TITLE@@", esc(title))
        .replace("@@CHIPS@@", chip_html)
        .replace("@@PCT@@", str(pct))
        .replace("@@DONE@@", str(done))
        .replace("@@TOTAL@@", str(total_ch))
        .replace("@@NEXT@@", inline(next_step) if next_step else "Set the next step in PROGRESS.md.")
        .replace("@@STUDY@@", study_html)
        .replace("@@QUIZ@@", quiz_html)
        .replace("@@MISSES@@", miss_html)
        .replace("@@PLAN@@", plan_html)
        .replace("@@DATE@@", datetime.datetime.now().astimezone().date().isoformat())
        .replace("@@ROOT@@", esc(str(root)))
    )

    out = Path(args.out).expanduser().resolve() if args.out else root / "study.html"
    out.write_text(page, encoding="utf-8")
    print(f"wrote {out}")
    print(f"{len(chapters)} chapters · {total_q} questions · {total_miss} misses · {pct}% done")
    if args.open:
        webbrowser.open(out.as_uri())


PAGE = """<!doctype html>
<html lang="en" data-theme="auto"><head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>@@TITLE@@ — deep-read</title>
<style>
:root{--bg:#fbfaf7;--fg:#16161a;--mut:#6b6b76;--line:#e2dfd8;--card:#fff;--acc:#2f6f4e;--bad:#a3342a;--mid:#8a6413;--good:#2f6f4e;--code:#f1efe9}
@media(prefers-color-scheme:dark){:root{--bg:#131316;--fg:#e8e6e1;--mut:#9a9aa4;--line:#2b2b31;--card:#1a1a1f;--acc:#7fc4a0;--bad:#e07a6e;--mid:#d8ae55;--good:#7fc4a0;--code:#232329}}
html[data-theme="dark"]{--bg:#131316;--fg:#e8e6e1;--mut:#9a9aa4;--line:#2b2b31;--card:#1a1a1f;--acc:#7fc4a0;--bad:#e07a6e;--mid:#d8ae55;--good:#7fc4a0;--code:#232329}
html[data-theme="light"]{--bg:#fbfaf7;--fg:#16161a;--mut:#6b6b76;--line:#e2dfd8;--card:#fff;--acc:#2f6f4e;--bad:#a3342a;--mid:#8a6413;--good:#2f6f4e;--code:#f1efe9}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--fg);font:16px/1.6 ui-sans-serif,-apple-system,"Segoe UI",Inter,system-ui,sans-serif}
header.top{padding:2.4rem 1.4rem 1.2rem;max-width:64rem;margin:0 auto}
h1{font-size:clamp(1.6rem,3.4vw,2.4rem);line-height:1.15;margin:0 0 .6rem;letter-spacing:-.02em}
.chips{display:flex;flex-wrap:wrap;gap:.4rem;margin:.4rem 0 1rem}
.chip{font-size:.74rem;text-transform:uppercase;letter-spacing:.06em;color:var(--mut);border:1px solid var(--line);border-radius:999px;padding:.18rem .6rem}
.bar{height:6px;background:var(--line);border-radius:99px;overflow:hidden}
.bar>span{display:block;height:100%;background:var(--acc);border-radius:99px}
.barline{display:flex;justify-content:space-between;font-size:.78rem;color:var(--mut);margin-top:.4rem}
.next{margin:.9rem 0 0;padding:.7rem .9rem;border-left:2px solid var(--acc);background:var(--card);border-radius:0 6px 6px 0;font-size:.92rem}
nav.tabs{position:sticky;top:0;z-index:10;display:flex;gap:.25rem;padding:.5rem 1.4rem;background:color-mix(in srgb,var(--bg) 92%,transparent);backdrop-filter:blur(8px);border-bottom:1px solid var(--line)}
nav.tabs button{font:inherit;font-size:.86rem;background:none;border:0;color:var(--mut);padding:.42rem .7rem;border-radius:6px;cursor:pointer}
nav.tabs button:hover{background:var(--code);color:var(--fg)}
nav.tabs button.on{background:var(--fg);color:var(--bg)}
nav.tabs #theme{margin-left:auto}
main{max-width:64rem;margin:0 auto;padding:1.4rem 1.4rem 5rem}
h2{font-size:1.05rem;margin:.2rem 0 .8rem}
h3{font-size:.8rem;text-transform:uppercase;letter-spacing:.08em;color:var(--mut);margin:1.4rem 0 .6rem}
h3.group{margin-top:1.8rem}
.card{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:1.1rem 1.2rem;margin:0 0 1rem}
.card>header{display:flex;align-items:baseline;gap:.5rem;flex-wrap:wrap}
.card h2{margin:0;flex:1 1 100%}
.card h2 a{color:inherit;text-decoration:none}
.num{color:var(--mut);font-variant-numeric:tabular-nums;margin-right:.5rem;font-weight:400}
.pill{font-size:.72rem;color:var(--mut);border:1px solid var(--line);border-radius:99px;padding:.1rem .5rem;white-space:nowrap}
.pill.m-good,.score.m-good{color:var(--good)}
.pill.m-mid,.score.m-mid{color:var(--mid)}
.pill.m-bad,.score.m-bad{color:var(--bad)}
dl{display:grid;grid-template-columns:max-content 1fr;gap:.25rem .9rem;margin:.6rem 0 .4rem;font-size:.94rem}
dt{color:var(--mut);font-size:.8rem;text-transform:uppercase;letter-spacing:.04em;padding-top:.15rem}
dd{margin:0}
ul{margin:.3rem 0 .3rem .1rem;padding-left:1.1rem}
li{margin:.2rem 0}
blockquote{margin:.8rem 0 0;padding:.6rem .9rem;border-left:2px solid var(--line);color:var(--mut);font-size:.94rem;font-style:italic}
blockquote span{display:block;font-style:normal;font-size:.7rem;text-transform:uppercase;letter-spacing:.08em;margin-bottom:.2rem}
.empty{color:var(--mut);font-size:.9rem;font-style:italic}
code{background:var(--code);padding:.05rem .3rem;border-radius:4px;font-size:.9em}
/* quiz */
.quiz{margin:0 0 .8rem}
.qhead{display:flex;gap:.5rem;align-items:center;font-size:.72rem;text-transform:uppercase;letter-spacing:.06em;color:var(--mut);font-family:ui-monospace,SFMono-Regular,Menlo,monospace}
.tag{background:var(--code);padding:.05rem .4rem;border-radius:4px}
.score{margin-left:auto;font-weight:600;font-variant-numeric:tabular-nums}
.qt{margin:.6rem 0 .8rem;font-size:1.02rem}
.reveal{font:inherit;font-size:.8rem;background:none;border:1px solid var(--line);color:var(--mut);padding:.28rem .7rem;border-radius:6px;cursor:pointer}
.reveal:hover{border-color:var(--fg);color:var(--fg)}
.ans{margin:.7rem 0 0;padding:.7rem .9rem;background:var(--code);border-radius:8px;font-size:.94rem}
.ans p{margin:0}
.grades{display:flex;gap:.4rem;margin-top:.7rem}
.grades button{font:inherit;font-size:.76rem;background:none;border:1px solid var(--line);color:var(--mut);padding:.24rem .62rem;border-radius:99px;cursor:pointer}
.grades button:hover{color:var(--fg);border-color:var(--fg)}
.grades button.on{background:var(--fg);color:var(--bg);border-color:var(--fg)}
ol.toc{padding-left:1.2rem}
ol.toc a{color:var(--fg);text-decoration:none;border-bottom:1px dotted var(--line)}
footer{max-width:64rem;margin:0 auto;padding:0 1.4rem 3rem;color:var(--mut);font-size:.76rem}
@media print{nav.tabs,.grades,.reveal{display:none}.ans{display:block!important}body{background:#fff;color:#000}.card{break-inside:avoid}}
</style>
</head>
<body>
<header class="top">
<h1>@@TITLE@@</h1>
<div class="chips">@@CHIPS@@</div>
<div class="bar"><span style="width:@@PCT@@%"></span></div>
<div class="barline"><span>@@DONE@@ / @@TOTAL@@ chapters</span><span>@@PCT@@%</span></div>
<p class="next">@@NEXT@@</p>
</header>
<nav class="tabs">
<button data-tab="study" class="on">Study</button>
<button data-tab="quiz">Quiz</button>
<button data-tab="misses">Misses</button>
<button data-tab="plan">Plan</button>
<button id="theme" title="Toggle theme">◐</button>
</nav>
<main>
<section id="tab-study">@@STUDY@@</section>
<section id="tab-quiz" hidden>@@QUIZ@@</section>
<section id="tab-misses" hidden>@@MISSES@@</section>
<section id="tab-plan" hidden>@@PLAN@@</section>
</main>
<footer>Generated @@DATE@@ from @@ROOT@@ · self-grades live in this browser only. Rebuild with <code>build_page.py</code>.</footer>
<script>
(function(){
  var KEY='deep-read:'+document.title;
  var store={};
  try{store=JSON.parse(localStorage.getItem(KEY)||'{}')}catch(e){store={}}

  // tabs
  var tabs=[].slice.call(document.querySelectorAll('nav.tabs button[data-tab]'));
  function show(name){
    tabs.forEach(function(b){b.classList.toggle('on',b.dataset.tab===name)});
    ['study','quiz','misses','plan'].forEach(function(n){
      var el=document.getElementById('tab-'+n); if(el) el.hidden=(n!==name);
    });
    if(location.hash!==name) history.replaceState(null,'','#'+name);
  }
  tabs.forEach(function(b){b.addEventListener('click',function(){show(b.dataset.tab)})});
  show((location.hash||'#study').slice(1));

  // reveal
  document.addEventListener('click',function(e){
    var b=e.target.closest('.reveal'); if(!b) return;
    var ans=b.parentElement.querySelector('.ans');
    ans.hidden=!ans.hidden;
    b.textContent=ans.hidden?'Show answer':'Hide answer';
  });

  // grading
  function paint(){
    document.querySelectorAll('.quiz').forEach(function(card){
      var id=card.dataset.id, v=store[id];
      var span=card.querySelector('.score');
      if(v===undefined||v===null){span.textContent='—';span.className='score';}
      else{span.textContent=v+'/5';span.className='score '+(v>=4?'m-good':v>=2?'m-mid':'m-bad');}
      card.querySelectorAll('.grades button').forEach(function(b){
        b.classList.toggle('on', String(v)===b.dataset.v);
      });
    });
  }
  document.addEventListener('click',function(e){
    var b=e.target.closest('.grades button'); if(!b) return;
    var card=b.closest('.quiz');
    store[card.dataset.id]=Number(b.dataset.v);
    try{localStorage.setItem(KEY,JSON.stringify(store))}catch(err){}
    paint();
  });
  paint();

  // theme
  var themeBtn=document.getElementById('theme');
  var saved=localStorage.getItem('deep-read:theme');
  if(saved) document.documentElement.dataset.theme=saved;
  themeBtn.addEventListener('click',function(){
    var cur=document.documentElement.dataset.theme;
    var next=cur==='dark'?'light':cur==='light'?'auto':'dark';
    if(next==='auto'){document.documentElement.removeAttribute('data-theme')}
    else{document.documentElement.dataset.theme=next}
    localStorage.setItem('deep-read:theme',next);
  });
})();
</script>
</body></html>
"""


if __name__ == "__main__":
    main()
