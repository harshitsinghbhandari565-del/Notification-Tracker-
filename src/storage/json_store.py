# =============================================================================
# Git-backed JSON state store (PROJECT_HANDOFF.md §9.1, ADR-03).
# Reads/writes state/master_state.json, content_hashes.json, alert_ledger.json.
# Atomic writes (tmp file + os.replace); tolerant of missing/corrupt files.
# =============================================================================
from __future__ import annotations

import json
import os
import re
from datetime import datetime
from pathlib import Path
from typing import Any, Optional

from ..config import get_state_dir
from ..fingerprint import sha256_text

_PRINTABLE_RE = re.compile(r"[\x00-\x1f\x7f]")


class JSONStore:
    """Reader/writer for the three state files."""

    def __init__(self, state_dir: Optional[Path] = None) -> None:
        self.state_dir = Path(state_dir) if state_dir else get_state_dir()
        self.state_dir.mkdir(parents=True, exist_ok=True)

    # -- paths ----------------------------------------------------------------
    @property
    def master_state_path(self) -> Path:
        return self.state_dir / "master_state.json"

    @property
    def content_hashes_path(self) -> Path:
        return self.state_dir / "content_hashes.json"

    @property
    def alert_ledger_path(self) -> Path:
        return self.state_dir / "alert_ledger.json"

    # -- generic helpers ------------------------------------------------------
    @staticmethod
    def _read_json(path: Path) -> Any:
        if not path.exists():
            return {}
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            return {}

    @staticmethod
    def _write_json(path: Path, data: Any) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(path.suffix + ".tmp")
        tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(tmp, path)

    # -- master state ---------------------------------------------------------
    def read_master_state(self) -> dict:
        return self._read_json(self.master_state_path)

    def write_master_state(self, data: dict) -> None:
        self._write_json(self.master_state_path, data)

    # -- content hashes -------------------------------------------------------
    def read_hashes(self) -> dict:
        return self._read_json(self.content_hashes_path)

    def write_hashes(self, hashes: dict) -> None:
        self._write_json(self.content_hashes_path, hashes)

    # -- alert ledger ---------------------------------------------------------
    # Canonical key per handoff §9.1: `dispatched_fingerprints`. For backward
    # tolerance, reads accept the legacy `fingerprints` key as well.

    @staticmethod
    def _ledger_fingerprints(ledger: dict) -> dict:
        dps = ledger.get("dispatched_fingerprints")
        if isinstance(dps, dict) and dps:
            return dps
        fps = ledger.get("fingerprints")
        if isinstance(fps, dict):
            return fps
        return {}

    def read_ledger(self) -> dict:
        return self._read_json(self.alert_ledger_path)

    def write_ledger(self, ledger: dict) -> None:
        self._write_json(self.alert_ledger_path, ledger)

    def dispatched_seen(self, fingerprint: str) -> bool:
        """True if a fingerprint is recorded with dispatched==true."""
        ledger = self.read_ledger()
        entry = self._ledger_fingerprints(ledger).get(fingerprint)
        return bool(entry) and bool(entry.get("dispatched"))

    def marker_seen(self, fingerprint: str, marker: str = "processed") -> bool:
        ledger = self.read_ledger()
        entry = self._ledger_fingerprints(ledger).get(fingerprint)
        return bool(entry) and entry.get("marker") == marker

    def mark(self, fingerprint: str, info: dict, marker: str = "processed") -> None:
        ledger = self.read_ledger()
        ledger.setdefault("dispatched_fingerprints", {})[fingerprint] = {
            "marker": marker,
            "created_at": datetime.now().astimezone().isoformat(),
            **info,
        }
        self.write_ledger(ledger)
