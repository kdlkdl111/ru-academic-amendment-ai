# Skill pack

The editorial rulebook behind the CLI, packaged for agent environments that load
`SKILL.md` from a skills directory (WorkBuddy, Claude-style agents).

```
skill/
├── SKILL.md                      triggers, inputs, 7-step workflow, G1–G8, anti-patterns
├── references/
│   ├── 01-detection-model.md     what detectors actually measure; report denominator problem
│   ├── 02-marker-list.md         13 marker patterns with Russian examples
│   ├── 03-rewrite-rules.md       techniques and four hard constraints
│   └── 04-qc-checklist.md        pre-delivery checklist
└── assets/report-template.md     report scaffold
```

## Install as a user-level skill

```bash
cp -R skill ~/.workbuddy/skills/ru-academic-amendment-ai
```

The skill calls the CLI for measurement. Install it once:

```bash
python3 -m pip install -e .
```

## Difference between the two layers

| Layer | Who uses it | What it does |
|---|---|---|
| `skill/` | an agent in a chat session | judgement: which fragment to change, what the mechanism is, when not to touch the text |
| `src/ru_amendment` | a human at a terminal, or CI | measurement, localisation, LLM pass, gates |

The gates live in code on purpose: judgement can be argued with, an invented
percentage cannot.
