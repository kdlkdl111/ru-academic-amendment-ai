"""Optional LLM rewriting, constrained by the rules in the skill pack.

The model is never trusted blindly: every proposed replacement is re-checked for
new numbers, lost citations and lost quotes. A fragment that fails the check is
discarded and reported, not silently applied.
"""

from __future__ import annotations

import json
import os
import re
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple

from .markers import Marker

SYSTEM_PROMPT = """Ты редактор научной статьи на русском языке. Задача: убрать механические, \
предсказуемые ходы, не изменив содержание.

Жёсткие запреты:
1. Не добавлять факты, числа, годы, страницы, ссылки, примеры.
2. Не менять степень уверенности: «как правило» → утверждение, «может» → «делает», \
«планируется» → «выполнено» — запрещено.
3. Не удалять реальные ограничения и указания на источник («по данным…», «в ряде работ…»).
4. Не заменять термины синонимами.
5. Не трогать ё, «», длинное тире.
6. Если для правки нужен факт, которого нет в тексте, вставить placeholder вида 【дополнить: что именно нужно】 и не выдумывать.

Разрешено: удалять фразы, не несущие содержания; разбивать длинные предложения; \
заменять шаблонные сказуемые глаголами; снимать нумерацию выводов, сохраняя сами выводы.

Отвечай только текстом замены. Если предложение нужно удалить целиком — ответь ровно DELETE. \
Никаких пояснений, кавычек и markdown."""


@dataclass
class Config:
    api_base: str = "https://api.openai.com/v1"
    model: str = "gpt-4o-mini"
    api_key: str = ""
    timeout: int = 90

    @classmethod
    def from_env(cls) -> "Config":
        return cls(
            api_base=os.environ.get("RU_AMEND_API_BASE", "https://api.openai.com/v1").rstrip("/"),
            model=os.environ.get("RU_AMEND_MODEL", "gpt-4o-mini"),
            api_key=os.environ.get("RU_AMEND_API_KEY") or os.environ.get("OPENAI_API_KEY", ""),
        )


@dataclass
class Edit:
    code: str
    original: str
    replacement: str
    accepted: bool
    reason: str = ""


def build_messages(marker: Marker, context: str) -> List[Dict[str, str]]:
    user = (
        f"Тип проблемы: {marker.title_ru}\n"
        f"Что именно не так: {marker.mechanism_ru}\n"
        f"Рекомендация: {marker.action_ru}\n\n"
        f"Фрагмент:\n{marker.sentence}\n\n"
        f"Контекст (для согласования рода, числа и терминов):\n{context}\n\n"
        "Дай замену фрагмента."
    )
    return [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": user},
    ]


def _post(cfg: Config, messages: List[Dict[str, str]]) -> str:
    if not cfg.api_key:
        raise RuntimeError(
            "no API key: set RU_AMEND_API_KEY (or OPENAI_API_KEY), "
            "or run with --dry-run to print the prompts only"
        )
    payload = json.dumps(
        {"model": cfg.model, "messages": messages, "temperature": 0.3}, ensure_ascii=False
    ).encode("utf-8")
    req = urllib.request.Request(
        f"{cfg.api_base}/chat/completions",
        data=payload,
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {cfg.api_key}",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=cfg.timeout) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:  # pragma: no cover - network
        body = exc.read().decode("utf-8", "ignore")[:400]
        raise RuntimeError(f"API error {exc.code}: {body}") from exc
    except urllib.error.URLError as exc:  # pragma: no cover - network
        raise RuntimeError(f"network error: {exc.reason}") from exc
    return data["choices"][0]["message"]["content"].strip()


_NUM = re.compile(r"\d+(?:[.,]\d+)?\s*%?")
_CIT = re.compile(r"\[[^\]\[]{3,80}\]")
_QUOTE = re.compile(r"«[^»]{2,40}»")
_PLACEHOLDER = re.compile(r"【[^】]{1,120}】")


def validate_edit(original: str, replacement: str) -> Tuple[bool, str]:
    """Fragment-level guard: reject edits that add facts or lose anchors."""
    if replacement.strip().upper() == "DELETE":
        return True, "fragment removed"
    new_nums = set(_NUM.findall(replacement)) - set(_NUM.findall(original))
    if new_nums:
        return False, f"invented numbers: {', '.join(sorted(new_nums)[:5])}"
    lost_cit = set(_CIT.findall(original)) - set(_CIT.findall(replacement))
    if lost_cit:
        return False, f"lost citations: {', '.join(sorted(lost_cit)[:3])}"
    lost_quote = set(_QUOTE.findall(original)) - set(_QUOTE.findall(replacement))
    if lost_quote:
        return False, f"lost quoted terms: {', '.join(sorted(lost_quote)[:3])}"
    if not replacement.strip():
        return False, "empty replacement"
    if len(replacement.split()) > 2.5 * max(1, len(original.split())) + 10:
        return False, "replacement expanded by more than 2.5x"
    return True, "ok"


def rewrite(
    text: str,
    markers: List[Marker],
    cfg: Config,
    limit: Optional[int] = None,
    dry_run: bool = False,
) -> Tuple[str, List[Edit]]:
    edits: List[Edit] = []
    current = text
    for marker in markers[: limit or len(markers)]:
        if marker.sentence not in current:
            continue
        context = current[max(0, current.find(marker.sentence) - 300): current.find(marker.sentence) + len(marker.sentence) + 300]
        messages = build_messages(marker, context)
        if dry_run:
            edits.append(Edit(marker.code, marker.sentence, json.dumps(messages, ensure_ascii=False), True, "dry-run"))
            continue
        proposal = _post(cfg, messages)
        ok, reason = validate_edit(marker.sentence, proposal)
        if not ok:
            edits.append(Edit(marker.code, marker.sentence, proposal, False, reason))
            continue
        replacement = "" if proposal.strip().upper() == "DELETE" else proposal
        # keep paragraph flow readable after a deletion
        current = current.replace(marker.sentence, replacement.strip())
        edits.append(Edit(marker.code, marker.sentence, replacement, True, "applied"))
    current = re.sub(r"[ \t]{2,}", " ", current)
    current = re.sub(r"\n{3,}", "\n\n", current)
    return current, edits
