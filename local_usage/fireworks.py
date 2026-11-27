"""Local Fireworks token usage read from Omarchy's cached Fireworks billing rows."""

from __future__ import annotations

import glob
import json
import os
import re
from datetime import datetime, timezone

from . import scan


def _cache_files(home: str, env: dict) -> list[str]:
    xdg = str(env.get("XDG_CACHE_HOME") or "").strip()
    base = os.path.expanduser(xdg) if xdg else os.path.join(home, ".cache")
    pattern = os.path.join(base, "omarchy", "agent-usage", "fireworks-usage-*.json")
    return sorted(glob.glob(pattern), key=lambda p: os.path.getmtime(p), reverse=True)


def _model_name(row: dict) -> str:
    group = row.get("group") if isinstance(row.get("group"), dict) else {}
    raw = group.get("model_name") or row.get("modelName") or "unknown"
    name = str(raw).rstrip("/").split("/")[-1] or "unknown"
    return re.sub(r"(?<=\d)p(?=\d)", ".", name)


def _int(value) -> int:
    if isinstance(value, bool) or value is None:
        return 0
    try:
        n = int(float(value))
        return n if 0 <= n < 10**14 else 0
    except (TypeError, ValueError, OverflowError):
        return 0


def _timestamp(raw: str) -> float | None:
    if not raw:
        return None
    try:
        parsed = datetime.fromisoformat(str(raw).replace("Z", "+00:00"))
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)
        return parsed.timestamp()
    except (ValueError, OverflowError):
        return None


def query(home: str, env: dict) -> scan.Query:
    def run(cutoff: float):
        files = _cache_files(home, env)
        if not files:
            return
        try:
            with open(files[0], encoding="utf-8") as handle:
                data = json.load(handle)
        except (OSError, ValueError):
            return
        rows = data.get("serverlessCosts") if isinstance(data, dict) else None
        if not isinstance(rows, list):
            return
        for row in rows:
            if not isinstance(row, dict):
                continue
            start_raw = str(row.get("startTime") or "")
            ts = _timestamp(start_raw)
            if ts is None or ts < cutoff:
                continue
            model = _model_name(row)
            prompt = _int(row.get("promptTokens"))
            cached = min(prompt, _int(row.get("cachedPromptTokens")))
            uncached = _int(row.get("uncachedPromptTokens"))
            if "uncachedPromptTokens" not in row:
                uncached = max(0, prompt - cached)
            output = _int(row.get("completionTokens"))
            if uncached + cached + output <= 0:
                continue
            yield {
                "key": f"fireworks:{start_raw}:{model}",
                "ts": ts,
                "session": start_raw[:10],
                "model": model,
                "input": uncached,
                "cache_read": cached,
                "cache_write": 0,
                "output": output,
                "reasoning": 0,
            }

    return scan.Query("fireworks", run)
