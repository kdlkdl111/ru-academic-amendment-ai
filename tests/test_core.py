import json
import subprocess
import sys
from pathlib import Path

import pytest

from conftest import FIX, ROOT
from ru_amendment import cli
from ru_amendment.gates import check, exit_code, placeholders
from ru_amendment.markers import detect
from ru_amendment.metrics import scan, sentences
from ru_amendment.reader import body_of, read, split_bibliography
from ru_amendment.rewrite import validate_edit


def load(name):
    return read(FIX / name)


def test_sentences_do_not_merge_across_lines():
    text = "Первое предложение.\nВторое предложение без точки в конце"
    assert sentences(text) == ["Первое предложение."]


def test_scan_reports_denominator_and_body():
    m = scan(load("orig.txt"))
    assert m["size"]["sentences_body"] > 5
    assert m["size"]["periods_detector_denominator"] >= m["size"]["sentences_body"]
    assert 0 <= m["denominator"]["bibliography_pct"] <= 100


def test_bibliography_split():
    doc = load("orig.txt")
    before, bib = split_bibliography(doc.text)
    assert "Список литературы" in bib
    assert "Список литературы" not in before
    assert "Каленчук" in bib


def test_no_bibliography_does_not_swallow_text():
    doc = read(ROOT / "examples" / "sample_ru.txt")
    before, bib = split_bibliography(doc.text)
    assert bib == ""
    assert "Аннотация" in before or before.strip()


def test_markers_find_expected_codes():
    codes = {m.code for m in detect(body_of(load("orig.txt")))}
    assert "metadiscourse" in codes
    assert "invented_symmetry" in codes
    assert "task_list_in_sentence" in codes
    assert "ordinal_scaffolding" in codes
    assert "growth_without_data" in codes


def test_marker_records_are_deduplicated():
    marks = detect(body_of(load("orig.txt")))
    idx = [m.idx for m in marks]
    assert len(idx) == len(set(idx))


def test_gate_flags_invented_number():
    gates = check(load("orig.txt"), load("bad_rev.txt"))
    g1 = next(g for g in gates if g.code == "G1")
    assert g1.status == "FAIL"
    assert "42" in g1.detail


def test_gate_accepts_clean_revision_on_facts():
    gates = check(load("orig.txt"), load("good_rev.txt"))
    assert next(g for g in gates if g.code == "G1").status == "PASS"
    assert next(g for g in gates if g.code == "G8").status == "PASS"


def test_gate_reports_placeholders():
    doc = load("good_rev.txt")
    ph = placeholders(doc)
    assert len(ph) == 2
    assert all(p.startswith("【") for p in ph)


def test_validate_edit_rejects_new_number():
    ok, reason = validate_edit("рост составляет заметную часть", "рост составляет 42 %")
    assert not ok and "numbers" in reason


def test_validate_edit_rejects_lost_citation():
    ok, reason = validate_edit("норма [Каленчук, 2020] сохраняется", "норма сохраняется")
    assert not ok and "citations" in reason


def test_validate_edit_allows_delete():
    ok, _ = validate_edit("Квалификация опирается на признаки.", "DELETE")
    assert ok


def test_cli_scan_json(capsys):
    assert cli.main(["scan", str(FIX / "orig.txt"), "--json"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["metrics"]["size"]["words_body"] > 100
    assert "signals" in payload


def test_cli_gate_exit_code():
    assert cli.main(["gate", str(FIX / "orig.txt"), str(FIX / "bad_rev.txt")]) == 1
    assert cli.main(["gate", str(FIX / "orig.txt"), str(FIX / "good_rev.txt")]) == 0


def test_cli_mark_writes_files(tmp_path):
    out = tmp_path / "r" / "report"
    cli.main(["mark", str(FIX / "orig.txt"), "-o", str(out), "-f", "all", "-q"])
    assert out.with_suffix(".md").exists()
    assert out.with_suffix(".html").exists()
    assert "Помеченные фрагменты" in out.with_suffix(".md").read_text(encoding="utf-8")


def test_rewrite_dry_run_needs_no_key(tmp_path, capsys):
    out = tmp_path / "x.txt"
    rc = cli.main(["rewrite", str(FIX / "orig.txt"), "--dry-run", "-o", str(out)])
    assert rc == 0
    assert not out.exists()
    payload = json.loads(capsys.readouterr().out)
    assert payload and payload[0]["code"]


def test_html_lists_and_tables_are_balanced():
    from ru_amendment import report as report_mod

    md = "## Заголовок\n\n- один\n- два\n\n| a | b |\n|---|---|\n| 1 | 2 |\n"
    page = report_mod.html_page(md, "t")
    assert page.count("<ul>") == page.count("</ul>") == 1
    assert page.count("<li>") == page.count("</li>") == 2
    assert page.count("<table>") == page.count("</table>") == 1
    assert page.count("<tr>") == page.count("</tr>") == 2
