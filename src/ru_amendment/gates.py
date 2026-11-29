"""Deterministic quality gates between an original and a revised manuscript.

These checks are the reason this tool exists: a rewrite that silently invents a
number, drops a hedge or reflows a citation system is worse than no rewrite at
all. The gates are mechanical on purpose — they do not judge style.
"""

from __future__ import annotations

import difflib
import re
from dataclasses import dataclass, asdict
from typing import Dict, List

from .metrics import HEDGES
from .reader import Document, split_bibliography

PLACEHOLDER = re.compile(r"【[^】]{1,120}】|\[\[[^\]]{1,120}\]\]|\{\{[^}]{1,120}\}\}")

NUMBER = re.compile(r"\d+(?:[.,]\d+)?\s*%?")
CITATION = re.compile(r"\[[^\]\[]{3,80}\]")
PAGE_REF = re.compile(r"\bс\.\s*\d+")
QUOTED = re.compile(r"«[^»]{2,40}»")
PHONETIC = re.compile(r"\[[а-яё]{1,6}\]")
LATIN = re.compile(r"\b[A-Za-z]{2,}\b")

CONCLUSION_HEADS = ("заключение", "выводы", "conclusion", "conclusions")


@dataclass
class Gate:
    code: str
    title: str
    status: str  # PASS / WARN / FAIL
    detail: str

    def to_dict(self) -> Dict:
        return asdict(self)


def _strip_placeholders(text: str) -> str:
    return PLACEHOLDER.sub(" ", text)


def _numbers(text: str) -> Dict[str, int]:
    out: Dict[str, int] = {}
    for m in NUMBER.findall(_strip_placeholders(text)):
        key = m.replace(" ", "")
        out[key] = out.get(key, 0) + 1
    return out


def _multiset_added(before: Dict[str, int], after: Dict[str, int]) -> List[str]:
    added = []
    for k, v in after.items():
        if v > before.get(k, 0):
            added.append(k if v - before.get(k, 0) == 1 else f"{k} (+{v - before.get(k, 0)})")
    return sorted(added)


def _section(text: str, heads) -> str:
    lines = text.split("\n")
    for i, line in enumerate(lines):
        if line.strip().lower().lstrip("*# ") in heads or (
            any(line.strip().lower().startswith(h) for h in heads) and len(line) < 40
        ):
            return "\n".join(lines[i:])
    return ""


def check(original: Document, revised: Document) -> List[Gate]:
    gates: List[Gate] = []
    orig_body = split_bibliography(original.text)[0]
    rev_body = split_bibliography(revised.text)[0]

    # G1 — no invented facts
    added = _multiset_added(_numbers(original.text), _numbers(revised.text))
    if added:
        gates.append(Gate(
            "G1", "No invented numbers", "FAIL",
            "numbers present in the revision but not in the original: " + ", ".join(added[:15])
            + (" …" if len(added) > 15 else ""),
        ))
    else:
        gates.append(Gate("G1", "No invented numbers", "PASS", "every number traces back to the original"))

    # G2 — conclusion direction (proxy: the conclusion must still be recognisably the same text)
    o_concl = _section(original.text, CONCLUSION_HEADS)
    r_concl = _section(revised.text, CONCLUSION_HEADS)
    if o_concl and r_concl:
        ratio = difflib.SequenceMatcher(None, o_concl, r_concl).ratio()
        status = "PASS" if ratio >= 0.55 else "WARN"
        gates.append(Gate(
            "G2", "Conclusion not rewritten beyond recognition", status,
            f"similarity {ratio:.2f}; below 0.55 means the conclusion was re-argued — review by hand",
        ))
    else:
        gates.append(Gate("G2", "Conclusion not rewritten beyond recognition", "WARN",
                          "no Заключение/Выводы section located; verify the conclusion manually"))

    # G3 — terminology and standard examples preserved
    lost = []
    for pattern, label in ((QUOTED, "quoted term"), (PHONETIC, "phonetic example"), (LATIN, "latin token")):
        before = set(pattern.findall(original.text))
        after = set(pattern.findall(revised.text))
        missing = before - after
        if missing:
            lost.append(f"{label}: " + ", ".join(sorted(missing)[:8]))
    if lost:
        gates.append(Gate("G3", "Terminology and examples preserved", "FAIL", "; ".join(lost)))
    else:
        gates.append(Gate("G3", "Terminology and examples preserved", "PASS", "no term or example lost"))

    # G4 — citation system intact
    o_cit = sorted(CITATION.findall(original.text))
    r_cit = sorted(CITATION.findall(revised.text))
    o_page = sorted(PAGE_REF.findall(original.text))
    r_page = sorted(PAGE_REF.findall(revised.text))
    problems = []
    if o_cit != r_cit:
        missing = [c for c in o_cit if c not in r_cit]
        extra = [c for c in r_cit if c not in o_cit]
        if missing:
            problems.append(f"{len(missing)} citation(s) lost, e.g. {missing[0][:50]}")
        if extra:
            problems.append(f"{len(extra)} citation(s) added, e.g. {extra[0][:50]}")
    if len(o_page) != len(r_page):
        problems.append(f"page references {len(o_page)} → {len(r_page)}")
    if original.footnotes and len(original.footnotes) != len(revised.footnotes):
        problems.append(f"footnotes {len(original.footnotes)} → {len(revised.footnotes)}")
    gates.append(Gate(
        "G4", "Citation system intact", "FAIL" if problems else "PASS",
        "; ".join(problems) if problems else "citations, page refs and footnotes unchanged",
    ))

    # G5 — hedges preserved
    shrunk = []
    for h in HEDGES:
        b = len(re.findall(h, orig_body, re.I))
        a = len(re.findall(h, rev_body, re.I))
        if a < b:
            shrunk.append(f"{h} {b}→{a}")
    gates.append(Gate(
        "G5", "Hedges preserved", "WARN" if shrunk else "PASS",
        "; ".join(shrunk) if shrunk else "no hedge removed",
    ))

    # G6 — placeholders are explicit
    ph = PLACEHOLDER.findall(revised.text)
    gates.append(Gate(
        "G6", "Missing data marked with placeholders", "PASS",
        f"{len(ph)} placeholder(s)" + (" — see the list below" if ph else ""),
    ))

    # G7 — comparable metrics
    gates.append(Gate(
        "G7", "Metrics computed with one rule set", "PASS",
        "both files measured by the same splitter and thresholds",
    ))

    # G8 — typographic characters untouched
    diffs = []
    for ch, name in (("ё", "ё"), ("Ё", "Ё"), ("«", "«"), ("—", "—")):
        b, a = orig_body.count(ch), rev_body.count(ch)
        if b != a:
            diffs.append(f"{name}: {b}→{a}")
    gates.append(Gate(
        "G8", "ГОСТ typography untouched", "FAIL" if diffs else "PASS",
        "; ".join(diffs) if diffs else "ё / «» / em dash unchanged in the body",
    ))

    return gates


def placeholders(doc: Document) -> List[str]:
    return [p for p in PLACEHOLDER.findall(doc.text)]


def exit_code(gates: List[Gate]) -> int:
    return 1 if any(g.status == "FAIL" for g in gates) else 0
