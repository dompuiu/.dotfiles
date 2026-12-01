# Workspace artifact formats

`scripts/build_digest.py` parses these literally. Bold labels at the start of a
line are section boundaries; a missing label simply means that block does not
render. Paragraphs inside a block are separated by blank lines; `-` lines become
bullets; `>` lines become a quote.

Chapter ids: `01`, `02`, … zero-padded. A heading may be
`## 03 · The Illusion of Understanding` or `## ch03 — The Illusion...`; both
parse to `ch03`. Always use the id from `source/NN-slug.md`.

## summaries/NN-slug.md

One file per chapter. 1200–1800 words. Labels must be exactly these, in this
order.

```md
## 03 · The Illusion of Understanding

**Answers:** why experts are confidently wrong about their own judgement
**Thesis:** Knowing an outcome makes us believe we could have predicted it.

**The argument**

The chapter opens by separating confidence from accuracy, then shows that the
separation survives training. Its load-bearing move is the 1972 forecasting
study: the experts were not lying, their memories were editing themselves.

The second move generalizes the result from forecasting to explanation. If the
same people cannot say what would change their mind, the claim is unfalsifiable
rather than merely wrong.

What the chapter does not do is show that the bias is correctable. That step is
deferred to chapter 7, and it is the reason the chapter reads as harsher than
the book it belongs to.

**Key ideas**

- Confidence is a feeling of fluency, not a measurement of accuracy.
- Knowing the outcome rewrites the memory of the earlier guess, so the guess
  feels closer to the answer than it was.
- Experts are worse than novices at detecting their own errors, because they
  explain faster.

**Evidence**

- The 1972 forecasting study: 284 experts, 27,000 predictions, no better than
  chance.
- The tapped-tank experiment: subjects who heard the answer could not
  reconstruct their prior reasoning.

**Concepts**

- **Hindsight bias.** Once the outcome is known, the memory of the prior
  judgement drifts toward it.
- **Illusion of validity.** Coherence of a story is mistaken for evidence that
  it is true.

**Tension**

The chapter assumes subjects report their prior confidence honestly, and it
compares retrospective confidence across decades without a control. A critic
would say the effect is real but the size is inflated by that design.

**Quote**

> We are not aware of the ease with which our minds construct a coherent story
> out of whatever evidence is at hand.
>
> — ch03 ¶4

**So what**

This is the premise the rest of the book uses: if confidence cannot be trusted,
the book has to supply a substitute for it. Chapter 7 is where that promise is
tested.

**Skim**

- Confidence tracks fluency, not accuracy.
- Hindsight rewrites the memory of your guess.
- Experts explain faster and therefore miss their own errors more often.
- The chapter defers the fix to chapter 7.
```

Rules the parser cares about:

- A bullet is one line. Keep each under ~30 words; wrap long ones into a new
  bullet or cut.
- Quote lines start with `>`. The citation is the last `> — <location>` line.
  Without a citation the quote still renders, but do not ship one.
- Only `**bold**`, `*italic*` and `` `code` `` are interpreted inline.
- Em dashes and typographic quotes are fine; the parser does not touch them.

## DIGEST.md

Written after the chapter summaries. `##` headings are matched by name,
case-insensitive; unknown headings render as ordinary prose, so you may add
`## Open questions`.

```md
# DIGEST — Thinking, Fast and Slow

## Thesis

The mind runs two systems. One is fast, associative, and confident. The other is
slow, effortful, and lazy. Most errors in judgement happen when the fast system
answers a question it was not asked and the slow system endorses the answer.

## Chapter map

| ch  | title                       | takeaway                          |
| --- | --------------------------- | --------------------------------- |
| 01  | The characters of the story | Two systems; you mistake one.     |
| 02  | Attention and effort        | Effort is a budget, spent slowly. |
| 03  | The lazy controller         | Self-control shares one reserve.  |

## Big ideas

1. **Substitution.** A hard question is silently replaced by an easy one, and
   you never notice the swap.
2. **WYSIATI.** What you see is all there is; the mind builds a coherent story
   from whatever is present.
3. **Regression to the mean.** Extremes are followed by less extreme values for
   boring statistical reasons.

## How it fits

Parts one and two build the vocabulary the later chapters spend. Part three is
where the book turns prescriptive, and it is the only part that argues with
itself: chapter 20's advice contradicts chapter 12's diagnosis.

## Read / skip

- **Read closely:** chapters 1–3, 12, 20–24.
- **Safe to skim:** the conversation transcripts in part five.
- **Skip if you know the literature:** the priming chapter, which the author
  later partly retracted.
```

The `Chapter map` table drives the reading order and the one-line takeaway on
each chapter card. `Big ideas` renders as a numbered list; bullets anywhere else
render as bullets.

## Writing rules

Prose follows `unslop.md`. It is binding, not advice.

- Never apply it to quoted text, the author's terms, or a location citation.
- A concept entry is a bold term ending in a period, then the definition:
  `**Hindsight bias.** Once the outcome is known, ...`. The period is what keeps
  it from reading as a label that repeats itself.
- No em dashes in prose. A colon introduces a list or an example; elsewhere use
  a period.
- One name per thing across all chapters. If the book calls it "system 1", do
  not rotate to "the fast mind".
- `build_digest.py` scans these files for the banned vocabulary and prints
  warnings. `--strict` exits non-zero, which is what you want before declaring
  the digest finished.
