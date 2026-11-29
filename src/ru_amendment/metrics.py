"""Quantitative scan of Russian academic prose.

Every number produced here is a countable fact about the text. Nothing in this
module estimates a probability of AI generation, and nothing pretends to
reproduce a detector score.
"""

from __future__ import annotations

import re
import statistics
from typing import Dict, List

from .reader import Document, body_of, split_bibliography

# Abbreviations whose full stop must not split a sentence.
_ABBR = r"(?:т\.\s?е|т\.\s?д|т\.\s?п|др|г|гг|вв|им|с|см|рис|табл|напр|проф|акад|ср)\."

CAUSAL = [
    "поскольку", "поэтому", "вследствие чего", "в результате", "так что",
    "тогда как", "при том что", "в силу", "в связи с этим", "тем самым",
    "следовательно", "таким образом", "в свою очередь", "вместе с тем",
    "иными словами", "это означает", "при этом", "однако", "причём",
]

FORMULA = [
    "состоит в том, что", "представляет собой", "сводится к", "заключается в",
    "является", "выступает", "оказывается", "обусловлен", "определяется тем",
]

METADISC = [
    "рассматривается в статье", "в статье рассматривается", "обосновывается",
    "показано, что", "следует отметить", "необходимо отметить", "важно понимать",
    "важно отметить", "в данной работе", "в настоящей статье", "как известно",
    "стоит подчеркнуть", "обратим внимание",
]

ORDINAL = [
    r"\bПерв(ый|ое|ая)\s*[:.]", r"\bВтор(ой|ое|ая)\s*[:.]",
    r"\bТрет(ий|ье|ья)\s*[:.]", r"\bВо-первых\b", r"\bВо-вторых\b",
    r"\bВ-третьих\b", r"\bВ-четвёртых\b", r"\bВ-четвертых\b",
    r"\b(два|две|три|четыре)\s+(вывода|положения|принципа|направления|массива|этапа|задачи)",
]

HEDGES = [
    "как правило", "в большинстве случаев", "по данным", "в ряде случаев",
    "в ряде работ", "по-видимому", "предположительно", "может", "возможно",
    "остаётся неясным", "не позволяет судить", "как показывает",
]


def _mask(text: str) -> str:
    t = re.sub(_ABBR, lambda m: m.group(0).replace(".", "\u00b7"), text)
    return re.sub(
        r"\b([А-ЯЁA-Z])\.(?=\s?(?:[А-ЯЁA-Z]\.)?\s?[А-ЯЁA-Z][а-яёa-z])",
        lambda m: m.group(1) + "\u00b7",
        t,
    )


def sentences(text: str) -> List[str]:
    """Split into sentences. A newline is a hard boundary: table rows must not merge."""
    out = []
    for line in text.split("\n"):
        line = line.strip()
        if not line:
            continue
        masked = _mask(re.sub(r"[ \t]+", " ", line))
        for part in re.split(r'(?<=[.!?\u2026\u3002])\s*(?=[«"(\u2014A-ZА-ЯЁ\u4e00-\u9fff0-9])', masked):
            part = part.strip()
            if len(part.split()) > 1 and re.search(r"[.!?\u2026\u3002][»\")\]]?$", part):
                out.append(part)
    return out


def wc(text: str) -> int:
    return len(re.findall(r"[^\s]+", text))


def _count(pattern: str, text: str) -> int:
    return len(re.findall(pattern, text, re.I))


def _density(n: int, words: int) -> float:
    return round(1000.0 * n / words, 1) if words else 0.0


def scan(doc: Document) -> Dict:
    """Return a dict of measured features. Never returns an AI percentage."""
    body = body_of(doc)
    prec_bib, bib = split_bibliography(doc.text)
    flat = " ".join(doc.text.split())
    body_flat = " ".join(body.split())
    words = wc(body_flat)

    sents = sentences(body)
    lengths = [wc(s) for s in sents]
    mean = statistics.mean(lengths) if lengths else 0.0
    sd = statistics.pstdev(lengths) if len(lengths) > 1 else 0.0
    cv = (sd / mean) if mean else 0.0

    bins = [(1, 12), (13, 20), (21, 28), (29, 40), (41, 10**4)]
    dist = {f"{a}-{min(b, 200)}": sum(1 for x in lengths if a <= x <= b) for a, b in bins}

    tpl = {
        "contrast_а_не": _count(r"\bа не\b", body_flat),
        "contrast_не_X_а_Y": _count(r"\bне\s+[^,.;]{2,40},\s*а\b", body_flat),
        "copula_есть": _count(r"\bесть\b", body_flat),
        "formula": {k: _count(k, body_flat) for k in FORMULA if _count(k, body_flat)},
        "metadiscourse": {k: _count(k, body_flat) for k in METADISC if _count(k, body_flat)},
        "ordinal": sum(_count(p, body_flat) for p in ORDINAL),
    }

    typo = {
        "yo": body_flat.count("ё") + body_flat.count("Ё"),
        "guillemets": body_flat.count("«"),
        "emdash": body_flat.count("—"),
        "hyphen_as_dash": _count(r"\s-\s", body_flat),
    }

    return {
        "size": {
            "chars": len(flat),
            "words_total": wc(flat),
            "periods_detector_denominator": flat.count(".") + flat.count("!") + flat.count("?"),
            "sentences_body": len(sents),
            "words_body": words,
            "footnotes": len(doc.footnotes),
            "tables": doc.tables,
        },
        "sentence_length": {
            "mean": round(mean, 1),
            "sd": round(sd, 1),
            "cv": round(cv, 2),
            "max": max(lengths) if lengths else 0,
            "bins": dist,
            "over_60": [s for s in sents if wc(s) >= 60][:10],
        },
        "connectives": {k: _count(k, body_flat) for k in CAUSAL if _count(k, body_flat)},
        "templates": tpl,
        "stance": {
            "first_person": _count(r"\b(мы|наш\w*|нами|нас)\b", body_flat),
            "author_claim": _count(r"\b(автор|полагаем|считаем|представляется)\b", body_flat),
            "reflexive_verbs": _count(r"\b\w+ся\b", body_flat),
            "reflexive_density": _density(_count(r"\b\w+ся\b", body_flat), words),
        },
        "specificity": {
            "percent": _count(r"\d+[,.]\d+\s*%", body_flat),
            "years": _count(r"\b(?:19|20)\d\d\b", body_flat),
            "page_refs": _count(r"\bс\.\s*\d+", body_flat),
            "citations": _count(r"\[[^\]]{3,60}\]", body_flat),
            "doi_or_url": _count(r"DOI|https?://", body_flat),
            "quoted_terms": _count(r"«[^»]{2,40}»", body_flat),
        },
        "typography": {
            "yo": typo["yo"],
            "yo_density": _density(typo["yo"], words),
            "guillemets": typo["guillemets"],
            "guillemets_density": _density(typo["guillemets"], words),
            "emdash": typo["emdash"],
            "emdash_density": _density(typo["emdash"], words),
            "hyphen_as_dash": typo["hyphen_as_dash"],
        },
        "denominator": {
            "before_bibliography_pct": min(100.0, round(100.0 * len(prec_bib) / len(flat), 1)) if flat else 0.0,
            "bibliography_pct": min(100.0, round(100.0 * len(bib) / len(flat), 1)) if flat else 0.0,
        },
        "hedges": {k: _count(k, body_flat) for k in HEDGES if _count(k, body_flat)},
    }


def signals(m: Dict) -> List[Dict]:
    """Turn measurements into named signals with thresholds.

    Thresholds are heuristics derived from the shape of Russian academic prose.
    There is no public corpus baseline, so they locate fragments to review —
    they do not predict a detector score.
    """
    out = []
    cv = m["sentence_length"]["cv"]
    if cv and cv < 0.55:
        out.append(dict(name="uniform_sentence_length", value=f"CV={cv}", strength="high"))
    elif cv and cv < 0.7:
        out.append(dict(name="even_sentence_length", value=f"CV={cv}", strength="medium"))

    conn = sum(m["connectives"].values())
    dens = _density(conn, m["size"]["words_body"])
    if dens >= 8:
        out.append(dict(name="dense_connectives", value=f"{conn} = {dens} ‰", strength="high"))
    elif conn:
        out.append(dict(name="moderate_connectives", value=f"{conn} = {dens} ‰", strength="medium"))

    t = m["templates"]
    contrast = t["contrast_а_не"] + t["contrast_не_X_а_Y"]
    if contrast >= 10:
        out.append(dict(name="contrastive_saturated", value=str(contrast), strength="high"))
    elif contrast >= 5:
        out.append(dict(name="contrastive_frequent", value=str(contrast), strength="medium"))

    if t["ordinal"] >= 3:
        out.append(dict(name="ordinal_scaffolding", value=str(t["ordinal"]), strength="high"))
    if sum(t["metadiscourse"].values()) >= 3:
        out.append(dict(name="metadiscourse", value=str(sum(t["metadiscourse"].values())), strength="high"))
    if sum(t["formula"].values()) >= 6:
        out.append(dict(name="formula_predicates", value=str(sum(t["formula"].values())), strength="medium"))

    s = m["stance"]
    if s["first_person"] == 0 and s["author_claim"] == 0:
        out.append(dict(name="zero_author_stance", value="0 / 0", strength="high"))

    spec = m["specificity"]
    if spec["page_refs"] + spec["citations"] + spec["percent"] < 5:
        out.append(dict(name="low_specificity", value="< 5 anchors", strength="medium"))

    ty = m["typography"]
    if ty["yo_density"] > 10 or ty["guillemets_density"] > 6 or ty["emdash_density"] > 12:
        out.append(
            dict(
                name="typography_density",
                value=f"ё {ty['yo_density']}‰ / «» {ty['guillemets_density']}‰ / — {ty['emdash_density']}‰",
                strength="medium",
            )
        )
    return out


def compare(before: Dict, after: Dict) -> List[Dict]:
    """Side-by-side delta of key indicators. Deltas are not a 'improvement score'."""
    rows = [
        ("words_body", before["size"]["words_body"], after["size"]["words_body"], 0),
        ("sentences", before["size"]["sentences_body"], after["size"]["sentences_body"], 0),
        ("mean_sentence", before["sentence_length"]["mean"], after["sentence_length"]["mean"], 1),
        ("cv", before["sentence_length"]["cv"], after["sentence_length"]["cv"], 2),
        ("max_sentence", before["sentence_length"]["max"], after["sentence_length"]["max"], 0),
        ("connectives", sum(before["connectives"].values()), sum(after["connectives"].values()), 0),
        (
            "contrastive",
            before["templates"]["contrast_а_не"] + before["templates"]["contrast_не_X_а_Y"],
            after["templates"]["contrast_а_не"] + after["templates"]["contrast_не_X_а_Y"],
            0,
        ),
        ("copula_есть", before["templates"]["copula_есть"], after["templates"]["copula_есть"], 0),
        ("ordinal", before["templates"]["ordinal"], after["templates"]["ordinal"], 0),
        (
            "metadiscourse",
            sum(before["templates"]["metadiscourse"].values()),
            sum(after["templates"]["metadiscourse"].values()),
            0,
        ),
        ("first_person", before["stance"]["first_person"], after["stance"]["first_person"], 0),
        ("reflexive_per_mille", before["stance"]["reflexive_density"], after["stance"]["reflexive_density"], 1),
        ("yo_per_mille", before["typography"]["yo_density"], after["typography"]["yo_density"], 1),
        ("emdash_per_mille", before["typography"]["emdash_density"], after["typography"]["emdash_density"], 1),
    ]
    result = []
    for name, a, b, nd in rows:
        if nd:
            a, b = round(a, nd), round(b, nd)
        result.append(dict(name=name, before=a, after=b, delta=round(b - a, nd) if nd else b - a))
    return result
