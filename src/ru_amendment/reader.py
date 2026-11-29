"""Reading Russian academic manuscripts: .docx (stdlib only), .txt, .md."""

from __future__ import annotations

import re
import zipfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import List, Optional

SUPPORTED = {".docx", ".txt", ".md", ".markdown", ".text"}


@dataclass
class Document:
    path: Path
    text: str
    footnotes: List[str] = field(default_factory=list)
    paragraphs: List[str] = field(default_factory=list)
    tables: int = 0
    kind: str = "txt"

    @property
    def words(self) -> int:
        return len(self.text.split())

    @property
    def chars(self) -> int:
        return len(self.text)


def _xml_text(xml: str) -> str:
    return "".join(re.findall(r"<w:t[^>]*>([^<]*)</w:t>", xml))


def read_docx(path: Path) -> Document:
    with zipfile.ZipFile(path) as z:
        names = z.namelist()
        doc = z.read("word/document.xml").decode("utf-8", "ignore")
        fn = (
            z.read("word/footnotes.xml").decode("utf-8", "ignore")
            if "word/footnotes.xml" in names
            else ""
        )

    paragraphs = []
    for p in re.findall(r"<w:p[ >].*?</w:p>", doc, re.S):
        paragraphs.append(_xml_text(p).strip())

    notes = []
    for m in re.finditer(
        r'<w:footnote[^>]*w:id="(-?\d+)"[^>]*>(.*?)</w:footnote>', fn, re.S
    ):
        t = re.sub(r"\s+", " ", _xml_text(m.group(2))).strip()
        if t:
            notes.append(t)

    return Document(
        path=path,
        text="\n".join(paragraphs),
        footnotes=notes,
        paragraphs=[p for p in paragraphs if p],
        tables=len(re.findall(r"<w:tbl>", doc)),
        kind="docx",
    )


def read(path: "str | Path") -> Document:
    """Read a manuscript. Raises FileNotFoundError / ValueError with a clear message."""
    p = Path(path).expanduser()
    if not p.exists():
        raise FileNotFoundError(f"file not found: {p}")
    if p.suffix.lower() not in SUPPORTED:
        raise ValueError(
            f"unsupported format {p.suffix!r}; supported: {', '.join(sorted(SUPPORTED))}"
        )
    if p.suffix.lower() == ".docx":
        doc = read_docx(p)
    else:
        text = p.read_text(encoding="utf-8", errors="ignore")
        doc = Document(
            path=p,
            text=text,
            paragraphs=[l.strip() for l in text.split("\n") if l.strip()],
            kind="txt",
        )
    if doc.words < 30:
        raise ValueError(
            f"only {doc.words} words found — check that the file contains text "
            f"(scanned PDFs and images are not supported)"
        )
    return doc


# ---------------------------------------------------------------- sections

BIB_HEADS = (
    "список литературы",
    "литература",
    "библиографический список",
    "список источников",
    "references",
    "bibliography",
)

FRONT_HEADS = ("аннотация", "abstract", "введение", "introduction", "ключевые слова")


def split_bibliography(text: str) -> "tuple[str, str]":
    """Return (text before bibliography, bibliography)."""
    lines = text.split("\n")
    for i, line in enumerate(lines):
        low = line.strip().lower().lstrip("0123456789. ")
        if len(line) < 60 and any(low.startswith(h) for h in BIB_HEADS):
            return "\n".join(lines[:i]), "\n".join(lines[i:])
    return text, ""


def body_start(text: str) -> int:
    lines = text.split("\n")
    for head in FRONT_HEADS:
        for i, line in enumerate(lines):
            if line.strip().lower().lstrip("*# ").startswith(head):
                return i
    for i, line in enumerate(lines):
        if len(line.split()) > 30:
            return i
    return 0


def body_of(doc: Document) -> str:
    """Body = from the abstract/introduction to the bibliography."""
    lines = doc.text.split("\n")
    body = "\n".join(lines[body_start(doc.text):])
    return split_bibliography(body)[0]
