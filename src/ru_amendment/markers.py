"""Fragment-level marker detection: where the text is most predictable, and why."""

from __future__ import annotations

import re
from dataclasses import dataclass, asdict
from typing import Dict, List

from .metrics import METADISC, ORDINAL, sentences, wc

SEVERITY_ORDER = {"high": 0, "medium": 1, "low": 2}

# When several markers hit the same sentence, the more specific one is kept:
# "four infinitives in a row" says more than "the sentence is long".
PRIORITY = {
    "task_list_in_sentence": 0,
    "metadiscourse": 0,
    "invented_symmetry": 0,
    "unsourced_negation": 0,
    "tautology": 0,
    "growth_without_data": 1,
    "ordinal_scaffolding": 1,
    "contrastive_doubling": 2,
    "template_predicate": 2,
    "long_chain": 3,
}

# Sentences that only announce the structure instead of carrying content.
PURE_META = [
    r"^Квалификация\b.*\bназванн\w+ выше",
    r"^Следствия, вытекающие",
    r"^Перейдём к",
    r"^Рассмотрим\b",
    r"^Как было показано",
    r"^Остановимся на",
    r"^Следует сказать, что",
    r"^Необходимо подчеркнуть",
    r"^В данной (работе|статье) (рассматривается|описывается|анализируется)",
    r"^Цель (работы|статьи) состоит в том",  # duplicated later in the same paragraph
]

# Symmetric classifications invented for balance.
SYMMETRY = [
    r"образует (два|три) (массива|направления|линии|подхода)",
    r"распределяются сходным образом",
    r"образуют (два|три) (блока|русла|группы)",
    r"делятся на (два|три)",
]

# Universal negations used as a novelty claim, with no search scope attached.
NEGATION = [
    r"ни в одной из (работ|статей)",
    r"в литературе отсутствует",
    r"не поставлено как самостоятельная задача",
    r"не рассматривается как",
    r"\bвпервые\b",
]

# Growth claims without a number.
GROWTH = [
    r"растущ\w+ (часть|число|доля)",
    r"всё большее (число|количество)",
    r"неуклонно (растёт|увеличивается)",
    r"широко распространено",
    r"играет важную роль",
]

# Template predicates.
PREDICATES = [
    r"сводится к",
    r"представляет собой",
    r"состоит в том, что",
    r"заключается в",
    r"определяется тем, что",
]

TAUTOLOGY = r"\b(\w{6,})\b[^.!?]{0,40}\b\1\b"


@dataclass
class Marker:
    code: str
    severity: str
    title_ru: str
    sentence: str
    mechanism_ru: str
    action_ru: str
    words: int = 0
    idx: int = 0

    def to_dict(self) -> Dict:
        return asdict(self)


def _find(patterns: List[str], text: str) -> List[str]:
    return [p for p in patterns if re.search(p, text, re.I)]


def _mk(code, sev, title, sent, mech, act, idx) -> Marker:
    return Marker(
        code=code,
        severity=sev,
        title_ru=title,
        sentence=sent,
        mechanism_ru=mech,
        action_ru=act,
        words=wc(sent),
        idx=idx,
    )


def detect(body: str) -> List[Marker]:
    """Return markers found in the body, ordered by severity then position."""
    marks: List[Marker] = []
    for i, s in enumerate(sentences(body)):
        n = wc(s)

        if _find(PURE_META, s):
            marks.append(_mk(
                "metadiscourse", "high", "Нулевая метадискурсивная фраза", s,
                "Предложение сообщает, что будет сказано дальше, и не несёт содержания. "
                "Генерируемый текст заполняет такими фразами стыки абзацев.",
                "Удалить целиком; следующее предложение уже содержит содержание.", i))

        long_chain = n >= 55 and s.count(",") >= 4
        if long_chain:
            marks.append(_mk(
                "long_chain", "high", "Длинная цепь подчинения", s,
                f"{n} слов, {s.count(',')} запятых, несколько придаточных подряд: "
                "ход каждого придаточного предсказан предыдущим.",
                "Разбить по схеме «факт → следствие → различие» на 2–3 предложения.", i))

        infinitives = len(re.findall(r",\s+(?:и\s+)?[а-яё]+ть\b", s))
        if infinitives >= 3:
            marks.append(_mk(
                "task_list_in_sentence", "high", "Перечень задач внутри предложения", s,
                f"{infinitives} инфинитива в сочинительной цепочке: список задач не удалён, "
                "а сжат в абзац. Детектор читает последовательность слов, а не вёрстку.",
                "Каждую задачу — отдельным предложением, с разной синтаксической рамкой.", i))

        contrast = len(re.findall(r"\bа не\b|\bно не\b", s))
        if contrast >= 2:
            marks.append(_mk(
                "contrastive_doubling", "medium", "Двойное противопоставление в одном предложении", s,
                "Два противопоставления подряд делают ход мысли предсказуемым.",
                "Оставить одно; второе переписать как утверждение.", i))

        if _find(SYMMETRY, s):
            marks.append(_mk(
                "invented_symmetry", "high", "Симметричная классификация", s,
                "Классификация построена ради симметрии; основание деления не указано.",
                "Убрать рамку «образует два X», писать каждый поток своим глаголом.", i))

        if _find(NEGATION, s) and not re.search(r"\[[^\]]{3,80}\]", s):
            marks.append(_mk(
                "unsourced_negation", "high", "Всеобщее отрицание без источника", s,
                "Утверждение об отсутствии работ без указания корпуса и критериев отбора.",
                "Сохранить тезис (это носитель новизны), добавить корпус и критерии отбора.", i))

        if _find(GROWTH, s) and not re.search(r"\d", s):
            marks.append(_mk(
                "growth_without_data", "medium", "Рост без числа", s,
                "Утверждение о росте без количественных данных — самое слабое место "
                "обзорной части.",
                "Подставить число с источником; если его нет — снять оценочность.", i))

        if _find(PREDICATES, s):
            marks.append(_mk(
                "template_predicate", "medium", "Шаблонное сказуемое", s,
                "Именное сказуемое-связка вместо действия.",
                "Заменить глаголом или прямой номинативной конструкцией.", i))

        if any(re.search(p, s) for p in ORDINAL):
            marks.append(_mk(
                "ordinal_scaffolding", "high", "Порядковая леса", s,
                "Нумерация выводов или положений задаёт ритм, характерный для генерации.",
                "Снять номера, оставить содержательные утверждения.", i))

        m = re.search(TAUTOLOGY, s)
        if m and m.group(1).lower() not in ("который", "которая", "которые", "поэтому"):
            marks.append(_mk(
                "tautology", "high", "Тавтология, поданная как вывод", s,
                f"Повтор корня «{m.group(1)}» в пределах фразы: форма вывода без содержания.",
                "Удалить; если абзац опустеет — присоединить к соседнему.", i))

    # De-duplicate: keep the most severe marker per sentence.
    best: Dict[int, Marker] = {}
    for mk in marks:
        cur = best.get(mk.idx)
        key = (SEVERITY_ORDER[mk.severity], PRIORITY.get(mk.code, 9))
        if cur is None:
            best[mk.idx] = mk
            continue
        cur_key = (SEVERITY_ORDER[cur.severity], PRIORITY.get(cur.code, 9))
        if key < cur_key:
            best[mk.idx] = mk
    ordered = sorted(best.values(), key=lambda m: (SEVERITY_ORDER[m.severity], m.idx))
    return ordered


def summarize(marks: List[Marker]) -> Dict[str, int]:
    out = {"high": 0, "medium": 0, "low": 0}
    for m in marks:
        out[m.severity] = out.get(m.severity, 0) + 1
    return out
