# Workspace artifact formats

`scripts/build_page.py` parses these files literally. Keep the shapes below;
extra prose inside a chapter section is ignored, but a missing `##` heading
means the content does not appear on the page.

Chapter ids: `01`, `02`, … zero-padded to two digits. A heading may be written
`## 03 · The Illusion of Understanding` or `## ch03 — The Illusion...`; both
parse to `ch03`. Always use the id from `source/NN-slug.md`.

## PLAN.md

```md
# PLAN — <book title>

- source: C:\path\to\book.epub
- author: <name>
- why: <what should be different after finishing>
- prior: <what they already know>
- depth: understand | skim
- budget: 15 min/session
- workspace: C:\Users\<you>\books\<slug>
```

## MAP.md

One `##` section per chapter. Bold keys only; unknown keys render as-is in a
definition list, so you may add `**Tension:**` or `**Counter:**`.

```md
## 03 · The Illusion of Understanding

**Answers:** why experts are confidently wrong about their own judgement
**Claim:** Knowing an outcome makes us believe we could have predicted it.
**Evidence:** the 1972 forecasting study; the tapped-tank experiment
**Assumes:** subjects report honestly and retrospective confidence is comparable
**Falsified by:** a study where hindsight-aware subjects still predict badly
**Predicted:** (survey) the chapter argues confidence is unrelated to accuracy
```

## NOTES.md — the user's words only

```md
## 03 · The Illusion of Understanding

- Hindsight bias: once you know the answer, your memory rewrites your old guess
  as closer to it.
- The book's evidence is older than the claim it carries.

**Teach-back:** "The chapter says experts aren't lying, their memory is editing
itself…"

## Synthesis

- Chapters 3 and 7 disagree about whether feedback fixes overconfidence.
```

Bullets and the optional `**Teach-back:**` line render. `## Synthesis` is
rendered as its own card at the end.

## QUESTIONS.md

Each question is three `###` blocks in fixed order. `Meta` is one line,
`key: value` pairs separated by `|`.

```md
## 03 · The Illusion of Understanding

### Q

Why does knowing the outcome change what you remember about your earlier guess?

### A

Hindsight bias rewrites the memory of the prior judgement, so the guess feels
closer to the answer than it was (ch03 ¶2).

### Meta

level: inference | mastery: 2 | misses: 1 | asked: 2026-11-29

### Q

Name one design change that would reduce hindsight bias in a post-mortem.

### A

Record predictions in writing before the outcome is known.

### Meta

level: application | mastery: 4 | misses: 0 | asked: 2026-11-29
```

- `level` — `recall` | `inference` | `objection` | `application`
- `mastery` — 0–5. 0 untested, 1 wrong, 2–3 partial, 4–5 solid.
- `misses` — integer, incremented every time the user gets it wrong.
- `asked` — ISO date of the last attempt.

Write the entry only after the user answers. Never pre-fill `A` from the text's
wording.

## PROGRESS.md

Exactly one markdown table. Status is `todo` | `reading` | `done` | `review`.
Mastery 0–5, one decimal allowed.

```md
# PROGRESS — <book title>

| ch  | title                         | mastery | status | last       |
| --- | ----------------------------- | ------- | ------ | ---------- |
| 01  | Why we read                   | 4.0     | done   | 2026-11-29 |
| 02  | The illusion of understanding | 2.5     | review | 2026-11-29 |
| 03  | Stories as evidence           | 0.0     | todo   | —          |

## Next

Re-quiz ch02 inference questions, then chapter 4.
```

`## Next` is rendered under the progress bar. Keep it to one or two lines.

## study.html

Generated. Never hand-edit — it is overwritten on the next build. Open with the
default browser; it is fully offline, no CDN, no network.
