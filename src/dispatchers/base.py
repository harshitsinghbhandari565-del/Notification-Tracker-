# =============================================================================
# Dispatcher abstraction (PROJECT_HANDOFF.md §10).
# =============================================================================
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Optional


@dataclass
class DispatchResult:
    ok: bool
    channel: str
    message_id: Optional[str] = None
    error: Optional[str] = None
    fallback: bool = False


class BaseDispatcher(ABC):
    channel: str = "base"

    @abstractmethod
    def send(self, text: str, **kwargs) -> DispatchResult:
        raise NotImplementedError

    @property
    def configured(self) -> bool:
        return False
