"""Per-1M-token USD pricing estimates with optional user overrides.

Reads optional overrides from ~/.config/omarchy/agents/pricing.json:
  { "model-substring": { "input": 3.0, "output": 15.0, "cacheRead": 0.3, "cacheWrite": 3.75 } }
"""

from __future__ import annotations

import json
import os

# (input, output, cache_read, cache_write) in USD per 1M tokens.
DEFAULT_PRICING = {
    "claude": [
        ("opus-4-0", (15.0, 75.0, 1.5, 18.75)),
        ("opus-4-1", (15.0, 75.0, 1.5, 18.75)),
        ("opus", (5.0, 25.0, 0.5, 6.25)),
        ("sonnet", (3.0, 15.0, 0.3, 3.75)),
        ("haiku", (1.0, 5.0, 0.1, 1.25)),
        ("", (3.0, 15.0, 0.3, 3.75)),
    ],
    "codex": [
        ("gpt-6.2-sol", (2.5, 15.0, 0.25, 0.0)),
        ("gpt-6.1-sol", (2.5, 15.0, 0.25, 0.0)),
        ("gpt-6.1-terra", (1.25, 10.0, 0.125, 0.0)),
        ("gpt-5.6-terra", (1.25, 10.0, 0.125, 0.0)),
        ("gpt-6-luna", (0.25, 2.0, 0.025, 0.0)),
        ("codex-auto-review", (0.25, 2.0, 0.025, 0.0)),
        ("mini", (0.25, 2.0, 0.025, 0.0)),
        ("gpt-5.4", (2.5, 10.0, 0.25, 0.0)),
        ("gpt-5", (2.0, 10.0, 0.2, 0.0)),
        ("", (2.0, 10.0, 0.2, 0.0)),
    ],
    "antigravity": [
        ("neon-high", (2.0, 12.0, 0.2, 0.0)),
        ("neon-medium", (1.25, 10.0, 0.125, 0.0)),
        ("neon", (1.25, 10.0, 0.125, 0.0)),
        ("carbon", (0.3, 2.5, 0.03, 0.0)),
        ("pro", (1.25, 10.0, 0.125, 0.0)),
        ("flash", (0.15, 0.6, 0.015, 0.0)),
        ("", (1.25, 10.0, 0.125, 0.0)),
    ],
    "opencode": [
        ("opus", (5.0, 25.0, 0.5, 6.25)),
        ("sonnet", (3.0, 15.0, 0.3, 3.75)),
        ("free", (0.0, 0.0, 0.0, 0.0)),
        ("", (1.0, 5.0, 0.1, 0.0)),
    ],
    "fireworks": [
        ("kimi-k3.1-pro", (0.9, 3.0, 0.225, 0.0)),
        ("kimi-k3", (0.6, 2.5, 0.15, 0.0)),
        ("qwen3.8-max", (0.9, 2.7, 0.225, 0.0)),
        ("glm-5.3-flash", (0.2, 0.8, 0.05, 0.0)),
        ("glm-5.3", (0.6, 2.2, 0.15, 0.0)),
        ("deepseek-v4", (0.56, 1.68, 0.14, 0.0)),
        ("minimax-m3", (0.3, 1.2, 0.075, 0.0)),
        ("", (0.5, 1.5, 0.125, 0.0)),
    ],
}


def load_overrides(home: str | None = None, env: dict | None = None) -> dict:
    env = env if env is not None else os.environ
    xdg = str(env.get("XDG_CONFIG_HOME") or "").strip()
    base = os.path.expanduser(xdg) if xdg else os.path.join(home or os.path.expanduser("~"), ".config")
    path = os.path.join(base, "omarchy", "agents", "pricing.json")
    try:
        with open(path, encoding="utf-8") as handle:
            raw = json.load(handle)
    except (OSError, ValueError):
        return {}
    if not isinstance(raw, dict):
        return {}
    overrides = {}
    for key, val in raw.items():
        if not isinstance(val, dict):
            continue
        try:
            overrides[str(key).lower()] = (
                float(val.get("input", 0.0)),
                float(val.get("output", 0.0)),
                float(val.get("cacheRead", 0.0)),
                float(val.get("cacheWrite", 0.0)),
            )
        except (TypeError, ValueError):
            continue
    return overrides


def rates_for(provider: str, model: str, overrides: dict | None = None) -> tuple[float, float, float, float]:
    low = str(model or "").lower()
    if overrides:
        if low in overrides:
            return overrides[low]
        for pat, rate in overrides.items():
            if pat and pat in low:
                return rate
    for pat, rate in DEFAULT_PRICING.get(provider, [("", (1.0, 5.0, 0.1, 0.0))]):
        if not pat or pat in low:
            return rate
    return (1.0, 5.0, 0.1, 0.0)


def estimate_cost(provider: str, model: str, inp: int, out: int, cache_read: int, cache_write: int,
                  overrides: dict | None = None) -> float:
    r_in, r_out, r_cr, r_cw = rates_for(provider, model, overrides)
    return (inp * r_in + out * r_out + cache_read * r_cr + cache_write * r_cw) / 1_000_000.0
