"""Command line interface: ru-amend."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import __version__
from .gates import check, exit_code, placeholders
from .markers import detect, summarize
from .metrics import compare, scan, signals
from .reader import body_of, read
from . import report as report_mod
from .rewrite import Config, rewrite


def _eprint(*a):
    print(*a, file=sys.stderr)


def _load(path: str):
    try:
        return read(path)
    except (FileNotFoundError, ValueError) as exc:
        _eprint(f"error: {exc}")
        raise SystemExit(2)


def cmd_scan(args) -> int:
    doc = _load(args.file)
    doc_body = body_of(doc)
    m = scan(doc)
    sig = signals(m)
    if args.json:
        print(json.dumps(
            {"file": str(doc.path), "metrics": m, "signals": sig,
             "markers": len(detect(doc_body))},
            ensure_ascii=False, indent=2))
        return 0
    s = m["size"]
    print(f"file        {doc.path.name}")
    print(f"words       {s['words_body']} (body) / {s['words_total']} (total)")
    print(f"sentences   {s['sentences_body']} (body) · {s['periods_detector_denominator']} periods "
          f"(the denominator a detector reports)")
    print(f"footnotes   {s['footnotes']} · tables {s['tables']}")
    sl = m["sentence_length"]
    print(f"length      mean {sl['mean']} · sd {sl['sd']} · cv {sl['cv']} · max {sl['max']}")
    print("bins        " + "  ".join(f"{k}:{v}" for k, v in sl["bins"].items()))
    print(f"connectives {sum(m['connectives'].values())}")
    print(f"contrastive {m['templates']['contrast_а_не']} (+{m['templates']['contrast_не_X_а_Y']})")
    print(f"ordinal     {m['templates']['ordinal']}")
    print(f"stance      first person {m['stance']['first_person']} · claims {m['stance']['author_claim']}")
    print(f"typography  ё {m['typography']['yo_density']}‰ · «» {m['typography']['guillemets_density']}‰ "
          f"· — {m['typography']['emdash_density']}‰")
    print()
    if sig:
        print("signals")
        for x in sig:
            print(f"  [{x['strength']:6}] {x['name']:26} {x['value']}")
    else:
        print("signals     none")
    print()
    print("note: counts only — no AI percentage is estimated or implied.")
    return 0


def cmd_mark(args) -> int:
    doc = _load(args.file)
    m = scan(doc)
    marks = detect(body_of(doc))
    sig = signals(m)
    md = report_mod.markdown(
        {"path": str(doc.path), "title": args.title or doc.path.stem},
        m, sig, marks,
        placeholders=placeholders(doc),
    )
    if args.out:
        base = Path(args.out)
        if base.suffix:
            base = base.with_suffix("")
        paths = report_mod.write(md, base, args.format, args.title or doc.path.stem)
        for p in paths:
            print(p)
    else:
        print(md)
    if args.quiet:
        return 0
    cnt = summarize(marks)
    _eprint(f"marked {len(marks)} fragments (high {cnt['high']}, medium {cnt['medium']})")
    return 0


def cmd_gate(args) -> int:
    orig = _load(args.original)
    rev = _load(args.revised)
    gates = check(orig, rev)
    code = exit_code(gates)
    if args.json:
        print(json.dumps([g.to_dict() for g in gates], ensure_ascii=False, indent=2))
        return code
    width = max(len(g.title) for g in gates) + 2
    for g in gates:
        print(f"{g.code:3} {g.title:{width}} {g.status:4}  {g.detail}")
    print()
    print("FAIL blocks delivery: facts, terms or citations changed." if code else
          "no blocking issue found.")
    return code


def cmd_rewrite(args) -> int:
    doc = _load(args.file)
    body = body_of(doc)
    marks = detect(body)
    if not marks:
        _eprint("nothing to rewrite: no markers found")
        return 0
    cfg = Config.from_env()
    if not args.dry_run and not cfg.api_key:
        _eprint("error: set RU_AMEND_API_KEY (or OPENAI_API_KEY), or use --dry-run")
        return 2
    revised_text, edits = rewrite(doc.text, marks, cfg, limit=args.limit, dry_run=args.dry_run)
    out = Path(args.out or (doc.path.with_name(doc.path.stem + "_revised" + doc.path.suffix)))
    if args.dry_run:
        print(json.dumps([e.__dict__ for e in edits], ensure_ascii=False, indent=2))
        _eprint(f"dry run: {len(edits)} prompt(s); nothing written")
        return 0
    out.write_text(revised_text, encoding="utf-8")
    applied = sum(1 for e in edits if e.accepted)
    rejected = [e for e in edits if not e.accepted]
    _eprint(f"written {out} · applied {applied} · rejected {len(rejected)}")
    for e in rejected:
        _eprint(f"  rejected [{e.code}] {e.reason}")
    if rejected:
        _eprint("rejected edits were left unchanged on purpose — see rewrite.validate_edit")
    return 0


def cmd_compare(args) -> int:
    a = _load(args.before)
    b = _load(args.after)
    rows = compare(scan(a), scan(b))
    if args.json:
        print(json.dumps(rows, ensure_ascii=False, indent=2))
        return 0
    width = max(len(r["name"]) for r in rows) + 2
    print(f"{'indicator':{width}}{'before':>10}{'after':>10}{'delta':>10}")
    for r in rows:
        print(f"{r['name']:{width}}{r['before']:>10}{r['after']:>10}{r['delta']:>10}")
    print()
    print("A lower indicator is not a lower detector score. Rising values are shown as they are.")
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="ru-amend",
        description="Diagnose and rewrite predictable phrasing in Russian academic prose. "
                    "Reports countable features only — never an AI percentage.",
    )
    p.add_argument("--version", action="version", version=f"ru-amend {__version__}")
    sub = p.add_subparsers(dest="command", required=True)

    s = sub.add_parser("scan", help="measure the text")
    s.add_argument("file")
    s.add_argument("--json", action="store_true")
    s.set_defaults(func=cmd_scan)

    s = sub.add_parser("mark", help="locate fragments and write a report")
    s.add_argument("file")
    s.add_argument("-o", "--out", help="output base path (extension added per format)")
    s.add_argument("-f", "--format", default="md", choices=["md", "html", "docx", "all"])
    s.add_argument("-t", "--title")
    s.add_argument("-q", "--quiet", action="store_true")
    s.set_defaults(func=cmd_mark)

    s = sub.add_parser("gate", help="run quality gates between original and revision")
    s.add_argument("original")
    s.add_argument("revised")
    s.add_argument("--json", action="store_true")
    s.set_defaults(func=cmd_gate)

    s = sub.add_parser("rewrite", help="rewrite marked fragments with an LLM (OpenAI-compatible)")
    s.add_argument("file")
    s.add_argument("-o", "--out")
    s.add_argument("--limit", type=int, help="rewrite at most N fragments")
    s.add_argument("--dry-run", action="store_true", help="print prompts, call nothing")
    s.set_defaults(func=cmd_rewrite)

    s = sub.add_parser("compare", help="before/after indicator table")
    s.add_argument("before")
    s.add_argument("after")
    s.add_argument("--json", action="store_true")
    s.set_defaults(func=cmd_compare)

    return p


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
