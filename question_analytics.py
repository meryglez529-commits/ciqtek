"""
Online question analytics utilities.

Use JSONL append-only logs to capture real traffic and support
periodic intent-example refresh.
"""
from __future__ import annotations

import json
import os
import re
import threading
from datetime import datetime, timezone
from pathlib import Path


_LOCK = threading.Lock()


def normalize_question(text: str) -> str:
    text = (text or "").strip().lower()
    # Keep Chinese/English/numbers; collapse everything else to spaces.
    text = re.sub(r"[^a-z0-9\u4e00-\u9fff]+", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text


def _is_enabled() -> bool:
    return os.getenv("QUESTION_LOG_ENABLED", "1").strip() not in {"0", "false", "False"}


def _log_path() -> Path:
    raw = os.getenv("QUESTION_LOG_PATH", "logs/question_events.jsonl")
    return Path(raw)


def log_question_event(
    *,
    message: str,
    session_id: str,
    intent: str,
    confidence: str,
    product_line: str,
    models: list[str] | None,
) -> None:
    if not _is_enabled():
        return

    path = _log_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    event = {
        "ts": datetime.now(timezone.utc).isoformat(),
        "session_id": session_id,
        "message": message,
        "normalized_question": normalize_question(message),
        "intent": intent,
        "confidence": confidence,
        "product_line": product_line,
        "models": models or [],
    }

    line = json.dumps(event, ensure_ascii=False) + "\n"
    with _LOCK:
        with path.open("a", encoding="utf-8") as f:
            f.write(line)

