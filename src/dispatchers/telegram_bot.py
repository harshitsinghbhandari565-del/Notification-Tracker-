# =============================================================================
# Telegram Bot API dispatcher (PROJECT_HANDOFF.md §10.1, ADR-05, §16 table).
#  - POST https://api.telegram.org/bot<TOKEN>/sendMessage
#  - Markdown parse mode, web-preview disabled
#  - message splitting at section boundaries for >4000 chars
#  - tenacity retry with exponential backoff (2s, 8s, 30s)
#  - fallback: write brief to logs/fallback_brief.md on persistent failure
# =============================================================================
from __future__ import annotations

import re
import time
from datetime import datetime
from pathlib import Path
from typing import Optional

import httpx

from .base import BaseDispatcher, DispatchResult

MAX_MESSAGE_CHARS = 4000
SECTION_BREAK = "--------------------------------"

# Telegram "Markdown" (legacy parse mode) reserves backticks and square
# brackets. Unbalanced ones cause "can't parse entities" send errors, so the
# report (which uses literal [brackets]) escapes only these three characters.
# Asterisks/underscores are left alone: legacy Markdown does not apply styling
# to unbalanced pairs and does not error on them.
_MD_RESERVED = re.compile(r"([\[\]`])")


def escape_markdown(text: str) -> str:
    """Escape Telegram legacy-Markdown reserved characters in report text."""
    return _MD_RESERVED.sub(r"\\\1", text)


class TelegramDispatcher(BaseDispatcher):
    channel = "telegram"

    def __init__(self, bot_token: Optional[str], chat_id: Optional[str],
                 timeout: float = 30.0, fallback_dir: Path | None = None,
                 retry_backoff: tuple[float, ...] = (2.0, 8.0, 30.0)) -> None:
        self.bot_token = bot_token
        self.chat_id = chat_id
        self.timeout = timeout
        self.fallback_dir = fallback_dir or Path("logs")
        self.retry_backoff = retry_backoff

    @property
    def configured(self) -> bool:
        return bool(self.bot_token and self.chat_id)

    def _url(self, method: str) -> str:
        return f"https://api.telegram.org/bot{self.bot_token}/{method}"

    def send(self, text: str, **kwargs) -> DispatchResult:
        if not self.configured:
            return DispatchResult(ok=False, channel=self.channel,
                                  error="Telegram not configured (missing token/chat id)")

        chunks = split_messages(text, MAX_MESSAGE_CHARS, SECTION_BREAK)
        last_ok: Optional[DispatchResult] = None
        for idx, chunk in enumerate(chunks):
            result = self._send_one(chunk)
            if not result.ok:
                self._write_fallback(chunk, result.error)
                return result
            last_ok = result
        return last_ok or DispatchResult(ok=True, channel=self.channel)

    def _send_one(self, text: str) -> DispatchResult:
        payload = {
            "chat_id": self.chat_id,
            "text": escape_markdown(text),
            "parse_mode": "Markdown",
            "disable_web_page_preview": True,
        }
        backoff = list(self.retry_backoff)
        last_error: Optional[str] = None
        for attempt, wait in enumerate(backoff + [0]):
            try:
                resp = httpx.post(self._url("sendMessage"), json=payload,
                                  timeout=self.timeout)
                data = resp.json()
                if resp.status_code == 200 and data.get("ok"):
                    mid = data.get("result", {}).get("message_id")
                    return DispatchResult(ok=True, channel=self.channel,
                                          message_id=mid)
                # 429 / 5xx → retry
                if resp.status_code in (429, 500, 502, 503, 504):
                    last_error = f"Telegram HTTP {resp.status_code}: {data.get('description')}"
                else:
                    return DispatchResult(ok=False, channel=self.channel,
                                          error=f"Telegram HTTP {resp.status_code}: {data.get('description')}")
            except Exception as exc:
                last_error = f"Telegram transport error: {type(exc).__name__}: {exc}"
            if wait:
                time.sleep(wait)
        return DispatchResult(ok=False, channel=self.channel,
                              error=last_error or "Telegram delivery failed")

    def _write_fallback(self, text: str, error: Optional[str]) -> None:
        try:
            self.fallback_dir.mkdir(parents=True, exist_ok=True)
            stamp = datetime.now().astimezone().strftime("%Y-%m-%d_%H%M%S")
            fpath = self.fallback_dir / f"fallback_brief_{stamp}.md"
            fpath.write_text(f"# Fallback brief ({stamp})\n\n[delivery error: {error}]\n\n{text}",
                             encoding="utf-8")
        except Exception:
            pass  # never crash the pipeline on fallback write failure


def split_messages(text: str, max_chars: int = MAX_MESSAGE_CHARS,
                   section_break: str = SECTION_BREAK) -> list[str]:
    """Split on section boundaries, then hard-split when a section exceeds max."""
    if len(text) <= max_chars:
        return [text]
    sections = text.split(section_break)
    chunks: list[str] = []
    current = ""
    for section in sections:
        piece = section + (section_break if section is not sections[-1] else "")
        if len(current) + len(piece) <= max_chars:
            current += piece
        else:
            if current.strip():
                chunks.append(current.rstrip())
            # hard-split oversized section
            while len(piece) > max_chars:
                chunks.append(piece[:max_chars])
                piece = piece[max_chars:]
            current = piece
    if current.strip():
        chunks.append(current.rstrip())
    return chunks or [text]
