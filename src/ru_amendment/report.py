"""Render the diagnosis as Markdown, HTML or .docx."""

from __future__ import annotations

import html as _html
import re
from pathlib import Path
from typing import Dict, List, Optional

from .gates import Gate
from .markers import Marker

SIGNAL_RU = {
    "uniform_sentence_length": "Однородная длина предложений",
    "even_sentence_length": "Сглаженная длина предложений",
    "dense_connectives": "Плотные связки",
    "moderate_connectives": "Умеренные связки",
    "contrastive_saturated": "Насыщенность противопоставлениями",
    "contrastive_frequent": "Частые противопоставления",
    "ordinal_scaffolding": "Порядковая леса",
    "metadiscourse": "Метадискурс",
    "formula_predicates": "Шаблонные сказуемые",
    "zero_author_stance": "Нулевая авторская позиция",
    "low_specificity": "Мало конкретных привязок",
    "typography_density": "Плотность типографики",
}

DISCLAIMER = (
    "Отчёт не воспроизводит процент детектора и не предсказывает его: веса модели, "
    "обучающий корпус и пороги не публикуются. Все числа ниже — измеряемые признаки текста, "
    "а не вероятность генерации."
)


def _fmt_table(rows: List[List[str]], header: List[str]) -> str:
    out = ["| " + " | ".join(header) + " |", "|" + "|".join(["---"] * len(header)) + "|"]
    for r in rows:
        out.append("| " + " | ".join(str(c).replace("\n", " ") for c in r) + " |")
    return "\n".join(out)


def markdown(
    meta: Dict,
    scan: Dict,
    sig: List[Dict],
    marks: List[Marker],
    gates: Optional[List[Gate]] = None,
    comparison: Optional[List[Dict]] = None,
    placeholders: Optional[List[str]] = None,
) -> str:
    L: List[str] = []
    A = L.append

    A(f"# Диагностика: {meta.get('title') or Path(meta['path']).name}")
    A("")
    A(
        f"Файл: `{Path(meta['path']).name}`　·　слов: {scan['size']['words_body']}　·　"
        f"предложений в теле: {scan['size']['sentences_body']}　·　"
        f"сносок: {scan['size']['footnotes']}　·　таблиц: {scan['size']['tables']}"
    )
    A("")
    A(f"> {DISCLAIMER}")
    A("")

    A("## 1. Сигналы")
    A("")
    if sig:
        rows = [[SIGNAL_RU.get(s["name"], s["name"]), s["value"], s["strength"]] for s in sig]
        A(_fmt_table(rows, ["Сигнал", "Измерение", "Сила"]))
    else:
        A("Явных сигналов не обнаружено.")
    A("")
    A(
        "Пороги эвристические: публичного корпуса для калибровки нет. "
        "Сигнал указывает, где смотреть, а не каким будет балл."
    )
    A("")

    A("## 2. Измерения")
    A("")
    sl = scan["sentence_length"]
    A(
        f"- Длина предложения: среднее {sl['mean']}, SD {sl['sd']}, CV {sl['cv']}, "
        f"максимум {sl['max']} слов"
    )
    A("- Распределение: " + ", ".join(f"{k}: {v}" for k, v in sl["bins"].items()))
    A(f"- Связки: {sum(scan['connectives'].values())} шт.")
    A(
        f"- Противопоставления: {scan['templates']['contrast_а_не']} (`а не`) + "
        f"{scan['templates']['contrast_не_X_а_Y']} (`не X, а Y`)"
    )
    A(f"- Порядковая леса: {scan['templates']['ordinal']}")
    A(
        f"- Авторская позиция: первое лицо {scan['stance']['first_person']}, "
        f"оценочные глаголы {scan['stance']['author_claim']}"
    )
    A(
        f"- Конкретика: проценты {scan['specificity']['percent']}, годы "
        f"{scan['specificity']['years']}, страницы {scan['specificity']['page_refs']}, "
        f"ссылки в скобках {scan['specificity']['citations']}"
    )
    A(
        f"- Типографика: ё {scan['typography']['yo_density']}‰, "
        f"«» {scan['typography']['guillemets_density']}‰, "
        f"— {scan['typography']['emdash_density']}‰"
    )
    A("")
    A(
        "Типографика выделена отдельно: ё, «» и длинное тире требуются ГОСТ Р 7.0.5. "
        "Замена этих символов формально снижает один из признаков, но создаёт расхождение "
        "между поданной и итоговой версией — не рекомендуется."
    )
    A("")

    A("## 3. Помеченные фрагменты")
    A("")
    if not marks:
        A("Фрагментов, требующих правки, не найдено.")
    for i, m in enumerate(marks, 1):
        A(f"### {i}. {m.title_ru}　({m.severity}, {m.words} слов)")
        A("")
        A(f"> {m.sentence}")
        A("")
        A(f"**Почему помечено.** {m.mechanism_ru}")
        A("")
        A(f"**Что делать.** {m.action_ru}")
        A("")

    if comparison:
        A("## 4. До и после")
        A("")
        rows = [[c["name"], c["before"], c["after"], f"{c['delta']:+}"] for c in comparison]
        A(_fmt_table(rows, ["Показатель", "Было", "Стало", "Δ"]))
        A("")
        A(
            "Снижение показателя не равно снижению балла детектора. "
            "Обратный рост (например, `-ся` после разбивки) фиксируется как есть."
        )
        A("")

    if gates:
        A("## 5. Контроль качества")
        A("")
        rows = [[g.code, g.title, g.status, g.detail] for g in gates]
        A(_fmt_table(rows, ["Код", "Проверка", "Статус", "Детали"]))
        A("")
        A("`FAIL` означает, что правку нельзя отдавать: изменены факты, термины или ссылки.")
        A("")

    if placeholders:
        A("## 6. Места, которые должен заполнить автор")
        A("")
        for p in placeholders:
            A(f"- `{p}`")
        A("")
        A(
            "Эти места оставлены пустыми намеренно: выдуманное число или ссылка вреднее, "
            "чем стилистическая неровность."
        )
        A("")

    A("---")
    A("")
    A(
        "Ограничения: 1) процент детектора не воспроизводим извне; 2) пороги — эвристика; "
        "3) один признак не определяет результат (зафиксирован случай: CV 0,71, плотная "
        "терминология, 11 ссылок с страницами — и всё равно 71,56 % «сильных признаков»)."
    )
    return "\n".join(L)


CSS = """
:root{--bg:#fbfbfa;--fg:#1c1c1a;--mut:#6b6b66;--line:#e4e4df;--hi:#b3261e;--md:#9a6a00;}
*{box-sizing:border-box}
body{margin:0;padding:48px 24px;background:var(--bg);color:var(--fg);
font:16px/1.65 -apple-system,"Segoe UI",Roboto,"Helvetica Neue",Arial,sans-serif}
main{max-width:820px;margin:0 auto}
h1{font-size:26px;line-height:1.3;margin:0 0 8px}
h2{font-size:18px;margin:36px 0 12px;padding-bottom:6px;border-bottom:1px solid var(--line)}
h3{font-size:15px;margin:24px 0 6px}
blockquote{margin:8px 0;padding:10px 14px;border-left:3px solid var(--line);
color:var(--fg);background:#fff}
p{margin:8px 0}
table{border-collapse:collapse;width:100%;margin:12px 0;font-size:14px}
th,td{border:1px solid var(--line);padding:6px 9px;text-align:left;vertical-align:top}
th{background:#f2f2ee;font-weight:600}
code{font:13px/1.5 ui-monospace,SFMono-Regular,Menlo,monospace;background:#f2f2ee;
padding:1px 5px;border-radius:3px}
.meta{color:var(--mut);font-size:14px}
@media(prefers-color-scheme:dark){:root{--bg:#161615;--fg:#e8e8e4;--mut:#9a9a94;
--line:#33332f;--hi:#ff8a80;--md:#e0b357}blockquote{background:#1e1e1c}th{background:#22221f}
code{background:#22221f}}
"""


def _md_to_html(md: str) -> str:
    """Minimal Markdown subset renderer: headings, tables, lists, quotes, code, bold."""
    lines = md.split("\n")
    out: List[str] = []
    i = 0
    while i < len(lines):
        line = lines[i]
        if line.startswith("|") and i + 1 < len(lines) and set(lines[i + 1].replace("|", "").strip()) <= {"-", " "}:
            header = [c.strip() for c in line.strip("|").split("|")]
            i += 2
            rows = []
            while i < len(lines) and lines[i].startswith("|"):
                rows.append([c.strip() for c in lines[i].strip("|").split("|")])
                i += 1
            out.append("<table><thead><tr>" + "".join(f"<th>{_inline(c)}</th>" for c in header) + "</tr></thead><tbody>")
            for r in rows:
                out.append("<tr>" + "".join(f"<td>{_inline(c)}</td>" for c in r) + "</tr>")
            out.append("</tbody></table>")
            continue
        if line.startswith("### "):
            out.append(f"<h3>{_inline(line[4:])}</h3>")
        elif line.startswith("## "):
            out.append(f"<h2>{_inline(line[3:])}</h2>")
        elif line.startswith("# "):
            out.append(f"<h1>{_inline(line[2:])}</h1>")
        elif line.startswith("> "):
            out.append(f"<blockquote>{_inline(line[2:])}</blockquote>")
        elif line.startswith("- "):
            if not out or not out[-1].startswith("<ul>"):
                out.append("<ul>")
            out.append(f"<li>{_inline(line[2:])}</li>")
        elif line.startswith("---"):
            out.append("<hr>")
        elif line.strip() == "":
            if out and out[-1] == "<ul>":
                out.append("</ul>")
        else:
            out.append(f"<p>{_inline(line)}</p>")
        i += 1
    if out and out[-1] == "<ul>":
        out.append("</ul>")
    return "\n".join(out)


def _inline(text: str) -> str:
    t = _html.escape(text, quote=False)
    t = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", t)
    t = re.sub(r"`([^`]+)`", r"<code>\1</code>", t)
    return t


def html_page(md: str, title: str) -> str:
    return (
        "<!doctype html><html lang=\"ru\"><head><meta charset=\"utf-8\">"
        f"<meta name=\"viewport\" content=\"width=device-width,initial-scale=1\"><title>{_html.escape(title)}</title>"
        f"<style>{CSS}</style></head><body><main>{_md_to_html(md)}</main></body></html>"
    )


def write(md: str, out_base: Path, fmt: str, title: str) -> List[Path]:
    """Write the report in one or more formats; return the created paths."""
    written = []
    out_base.parent.mkdir(parents=True, exist_ok=True)
    if fmt in ("md", "all"):
        p = out_base.with_suffix(".md")
        p.write_text(md, encoding="utf-8")
        written.append(p)
    if fmt in ("html", "all"):
        p = out_base.with_suffix(".html")
        p.write_text(html_page(md, title), encoding="utf-8")
        written.append(p)
    if fmt in ("docx", "all"):
        p = out_base.with_suffix(".docx")
        _write_docx(md, p)
        written.append(p)
    return written


def _write_docx(md: str, path: Path) -> None:
    try:
        from docx import Document as DocxDocument  # optional dependency
        from docx.shared import Pt
    except ImportError as exc:  # pragma: no cover
        raise ImportError(
            "docx output needs python-docx: pip install 'ru-academic-amendment-ai[docx]'"
        ) from exc

    doc = DocxDocument()
    doc.styles["Normal"].font.name = "Times New Roman"
    doc.styles["Normal"].font.size = Pt(11)
    for line in md.split("\n"):
        if line.startswith("### "):
            doc.add_heading(line[4:], level=3)
        elif line.startswith("## "):
            doc.add_heading(line[3:], level=2)
        elif line.startswith("# "):
            doc.add_heading(line[2:], level=1)
        elif line.startswith("> "):
            p = doc.add_paragraph(line[2:])
            p.paragraph_format.left_indent = Pt(18)
        elif line.startswith("- "):
            doc.add_paragraph(line[2:], style="List Bullet")
        elif line.startswith("|"):
            continue
        elif line.strip():
            doc.add_paragraph(line.replace("**", "").replace("`", ""))
    doc.save(str(path))
