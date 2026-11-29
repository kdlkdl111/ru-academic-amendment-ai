# ru-academic-amendment-ai

**Diagnose and de-mechanise Russian academic prose — without inventing a single fact.**

A command-line tool for authors of Russian academic texts (ВАК articles, dissertations, conference papers, coursework) who need to remove predictable, template-like phrasing while keeping the science intact. It measures. It marks. It rewrites with an LLM under hard constraints. Then it **refuses its own output** if a number, term or citation changed.

```
$ ru-amend scan article.docx
words       2283 (body) / 2685 (total)
sentences   74 (body) · 238 periods (the denominator a detector reports)
length      mean 29.6 · sd 17.7 · cv 0.6 · max 68
connectives 30
contrastive 8 (+7)
ordinal     5
stance      first person 0 · claims 0
typography  ё 14.5‰ · «» 6.1‰ · — 14.5‰

signals
  [high  ] dense_connectives          30 = 13.1 ‰
  [high  ] contrastive_saturated      15
  [high  ] zero_author_stance         0 / 0
```

---

## What this is not

There is no "AI score" here, and there never will be. The weights, training corpus and thresholds of detectors such as Антиплагиат are not public; any tool that prints a percentage claiming to reproduce them is making it up. This project prints **countable facts** and names the fragments a reader — or a classifier — would find predictable.

That distinction matters in practice. In a verified case, a text with sentence-length CV 0.71, dense domain terminology and eleven page-referenced footnotes was still scored **71.56 % "strong AI features"**. Single indicators do not determine the outcome. Anyone promising otherwise is selling something.

## What this is

Three capabilities that are genuinely mechanical:

1. **Measurement.** Sentence-length distribution, connective density, contrastive constructions, ordinal scaffolding, author stance, specificity anchors, typographic density. Same splitter every time, so before/after numbers are comparable.
2. **Localisation.** Fragments are marked with a code, a mechanism and an action — not with "sounds like AI".
3. **Gates.** Eight deterministic checks between the original and the revision. If the revision invents `42 %`, drops `[Каленчук, 2020]`, or quietly converts `ё` to `е`, the gate fails and the revision must not be delivered.

Plus an optional LLM pass that rewrites marked fragments only, and whose every proposal is re-validated before it is applied.

## Install

```bash
git clone https://github.com/kdlkdl111/ru-academic-amendment-ai.git
cd ru-academic-amendment-ai
python3 -m pip install -e .
```

Python 3.9+. No required dependencies — `.docx` is read with the standard library. Optional extras:

```bash
pip install -e ".[docx]"   # .docx report output
pip install -e ".[dev]"    # pytest
```

## Quickstart

```bash
# 1. measure
ru-amend scan manuscript.docx

# 2. locate fragments and write a report (.md, .html, .docx)
ru-amend mark manuscript.docx -o out/report -f all

# 3. rewrite marked fragments (needs an API key, see below)
export RU_AMEND_API_KEY=sk-...
ru-amend rewrite manuscript.docx -o manuscript_revised.txt

# 4. prove nothing was invented
ru-amend gate manuscript.docx manuscript_revised.txt

# 5. show before/after, including the numbers that got worse
ru-amend compare manuscript.docx manuscript_revised.txt
```

`ru-amend gate` exits with code `1` when a gate fails, so it drops straight into CI:

```yaml
- run: ru-amend gate draft.docx revised.docx
```

### Commands

| Command | Purpose |
|---|---|
| `scan FILE [--json]` | Counts and signals; no writing |
| `mark FILE [-o BASE] [-f md\|html\|docx\|all]` | Fragment report |
| `gate ORIG REV [--json]` | G1–G8 checks, exit 1 on FAIL |
| `rewrite FILE [--limit N] [--dry-run]` | LLM pass over marked fragments |
| `compare BEFORE AFTER [--json]` | Indicator deltas |

## Quality gates

| Code | Check | Blocks delivery |
|---|---|---|
| G1 | No invented numbers | yes |
| G2 | Conclusion not re-argued (similarity proxy) | warning |
| G3 | Terminology, quoted terms, phonetic examples preserved | yes |
| G4 | Citations, page references and footnotes intact | yes |
| G5 | Hedges (`как правило`, `по данным`…) preserved | warning |
| G6 | Missing data marked as `【дополнить: …】` | — |
| G7 | Both files measured with one rule set | — |
| G8 | `ё`, `«»`, em dash untouched | yes |

G8 exists because of a real conflict: those three characters are required by ГОСТ Р 7.0.5, and a published experiment showed that replacing them alone can drop a detector's score from 63.86 % to 0 %. That is a detector artefact, not an editing improvement. This tool reports the density and **does not** touch the characters. Turning them into `е`, `""` and `-` leaves you with a submission version that no longer matches the final one.

## LLM rewriting

Any OpenAI-compatible endpoint works:

```bash
export RU_AMEND_API_BASE=https://api.openai.com/v1
export RU_AMEND_MODEL=gpt-4o-mini
export RU_AMEND_API_KEY=sk-...
```

Inspect the prompts without spending tokens:

```bash
ru-amend rewrite manuscript.docx --dry-run
```

The system prompt forbids new facts, changes in certainty, term substitution and tampering with typography, and requires a `【дополнить: …】` placeholder when a fact the author alone can supply is missing. Every returned fragment is then checked locally: new numbers, lost citations, lost quoted terms, or a replacement that grew more than 2.5× is **rejected and reported**, leaving the original sentence in place.

Rewriting style is the model's job. Not fabricating is this tool's job.

## The skill pack (`skill/`)

The repository also ships the editorial rulebook as an agent skill — `SKILL.md` plus four references — for use in WorkBuddy / Claude-style agent environments:

```
skill/
├── SKILL.md                     # triggers, inputs, 7-step workflow, gates, anti-patterns
├── references/01-detection-model.md   # what detectors actually measure
├── references/02-marker-list.md       # 13 marker patterns with Russian examples
├── references/03-rewrite-rules.md     # techniques and hard constraints
├── references/04-qc-checklist.md      # pre-delivery checklist
└── assets/report-template.md
```

To install as a user-level skill:

```bash
cp -R skill ~/.workbuddy/skills/ru-academic-amendment-ai
```

## Calibration and honesty

- Thresholds are heuristics. No public Russian corpus baseline exists, so `CV < 0.55` means "rhythm is unusually even", not "will be flagged".
- Detectors drift by version. The same text moved 30–35 points between monthly releases in one reported case.
- Report denominators are unreliable: in a verified report, 153 of 286 "sentences" came from the bibliography while it occupied 14.3 % of characters. Aggregate percentages are diluted by reference-list fragments.
- Therefore: `ru-amend` never converts measurements into a predicted score. If you need to challenge a result, ask for the per-section feature breakdown, not a total.

## Ethics

This tool is for authors whose own writing was flagged. It is not for laundering generated text past an examiner. The line is not technical — it is whether the judgements in the text are the author's. The tool enforces this indirectly: it refuses to invent the facts that make a text specific, and it reports every fragment the author still has to fill in.

## Contributing

Issues and pull requests welcome, particularly:

- marker patterns from real Russian academic texts (with the fragment, anonymised)
- additional gates (e.g. reference-list numbering, `Там же` resolution)
- language coverage for the report output

Run tests with `pytest -q`.

## License

MIT.
