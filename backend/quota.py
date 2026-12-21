"""Quota awareness for the Chief Auditor: 429 detection, per-model daily caps, cooldowns, fallback routing.

All state is in memory. A backend restart forgets the counters, but a real 429 from the provider
puts the model straight back into cooldown, so the worst case is one extra rejected call per model.
"""
import os
import re
import time
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Dict, List, Optional

import httpx
import openai


def env_flag(name: str, default: bool = False) -> bool:
    raw = os.getenv(name)
    if raw is None or not raw.strip():
        return default
    return raw.strip().lower() in ("1", "true", "yes", "on")


def _csv(name: str) -> List[str]:
    return [p.strip() for p in os.getenv(name, "").split(",") if p.strip()]


def _caps(raw: str) -> Dict[str, int]:
    caps: Dict[str, int] = {}
    for part in raw.split(","):
        name, _, value = part.partition("=")
        if name.strip() and value.strip().isdigit():
            caps[name.strip()] = int(value)
    return caps


# --- Config (all overridable through .env) ---------------------------------------------------------
# Master switch. Off by default: ingested work is saved as AUDIT_DEFERRED and no LLM is called until
# you turn this on or press "Run audit" on a single submission.
AUTO_AUDIT_ENABLED = env_flag("MERLIN_AUTO_AUDIT", False)
# Tried in order after GEMINI_MODEL when the previous one is out of quota. Check the exact model IDs
# against your Gemini API model list before relying on them.
FALLBACK_MODELS = _csv("GEMINI_FALLBACK_MODELS")
# Models allowed to receive image attachments. Everything else gets a text-only prompt.
VISION_MODELS = set(_csv("GEMINI_VISION_MODELS"))
# "model=requests_per_day" pairs, counted per Pacific calendar day. Unlisted models have no local cap.
DAILY_CAPS = _caps(os.getenv("MODEL_DAILY_CAPS", "gemini-helium=20"))
# One short wait-and-retry on a per-minute 429; anything longer moves on to the next model.
MAX_429_WAIT_SECONDS = float(os.getenv("AUDIT_429_MAX_WAIT_SECONDS", "20"))
MAX_429_RETRIES_PER_MODEL = int(os.getenv("AUDIT_429_RETRIES_PER_MODEL", "1"))
DEFAULT_COOLDOWN_SECONDS = float(os.getenv("AUDIT_COOLDOWN_SECONDS", "900"))
# Background re-audit of AUDIT_DEFERRED rows (only runs while auto-audit is on).
DEFERRED_RETRY_SECONDS = int(os.getenv("AUDIT_DEFERRED_RETRY_SECONDS", "1800"))
DEFERRED_MAX_PER_TICK = int(os.getenv("AUDIT_DEFERRED_MAX_PER_TICK", "2"))

_PACIFIC = timezone(timedelta(hours=-8))  # fixed offset: close enough for a conservative daily reset


class QuotaDeferred(Exception):
    """Every model in the chain is out of quota or unavailable right now."""

    def __init__(self, reason: str, retry_after_seconds: Optional[float] = None):
        super().__init__(reason)
        self.reason = reason
        self.retry_after_seconds = retry_after_seconds


def _status_code(exc: BaseException) -> Optional[int]:
    code = getattr(exc, "status_code", None)
    if isinstance(code, int):
        return code
    response = getattr(exc, "response", None)
    code = getattr(response, "status_code", None)
    return code if isinstance(code, int) else None


def is_quota_error(exc: BaseException) -> bool:
    """HTTP 429 / RESOURCE_EXHAUSTED from the provider."""
    return _status_code(exc) == 429 or "RESOURCE_EXHAUSTED" in str(exc).upper() or "Error code: 429" in str(exc)


def is_transient_provider_error(exc: BaseException) -> bool:
    """Provider overloaded, briefly down (5xx), timed out or unreachable. Worth deferring, never a content discrepancy."""
    # APIConnectionError covers APITimeoutError; neither carries a status code.
    if isinstance(exc, (openai.APIConnectionError, httpx.TransportError, TimeoutError, ConnectionError)):
        return True
    code = _status_code(exc)
    if code == 408:
        return True
    return (code is not None and 500 <= code < 600) or bool(re.search(r"Error code: 5\d\d", str(exc)))


def is_model_unavailable(exc: BaseException) -> bool:
    """Unknown/retired model ID (404): skip this model for the day instead of failing the audit."""
    return _status_code(exc) == 404


def is_daily_quota(exc: BaseException) -> bool:
    text = str(exc).lower()
    return "perday" in text or "per day" in text or "daily" in text


def retry_after_seconds(exc: BaseException) -> Optional[float]:
    response = getattr(exc, "response", None)
    headers = getattr(response, "headers", None)
    if headers is not None:
        raw = headers.get("retry-after")
        if raw:
            try:
                return float(raw)
            except ValueError:
                pass
    match = re.search(r"retry(?:Delay)?\W{0,6}(?:in\s+)?(\d+(?:\.\d+)?)\s*s", str(exc), re.IGNORECASE)
    return float(match.group(1)) if match else None


def _pacific_day(now: Optional[datetime] = None) -> str:
    return (now or datetime.now(timezone.utc)).astimezone(_PACIFIC).strftime("%Y-%m-%d")


def seconds_until_daily_reset() -> float:
    now = datetime.now(timezone.utc).astimezone(_PACIFIC)
    tomorrow = (now + timedelta(days=1)).replace(hour=0, minute=0, second=5, microsecond=0)
    return (tomorrow - now).total_seconds()


class ModelBudget:
    def __init__(self) -> None:
        self._calls: Dict[str, Dict[str, int]] = {}  # model -> {pacific day: calls}
        self._cooldown_until: Dict[str, float] = {}  # model -> monotonic deadline

    def record_call(self, model: str) -> None:
        today = _pacific_day()
        # Keep only today's counter so the dict never grows.
        self._calls[model] = {today: self._calls.get(model, {}).get(today, 0) + 1}

    def calls_today(self, model: str) -> int:
        return self._calls.get(model, {}).get(_pacific_day(), 0)

    def cooldown_remaining(self, model: str) -> float:
        return max(0.0, self._cooldown_until.get(model, 0.0) - time.monotonic())

    def available(self, model: str) -> bool:
        cap = DAILY_CAPS.get(model)
        if cap is not None and self.calls_today(model) >= cap:
            return False
        return self.cooldown_remaining(model) <= 0

    def cooldown(self, model: str, seconds: float) -> None:
        self._cooldown_until[model] = time.monotonic() + seconds

    def next_available_in(self, models: List[str]) -> float:
        """Seconds until at least one of these models can be tried again."""
        waits = []
        for model in models:
            cap = DAILY_CAPS.get(model)
            capped = cap is not None and self.calls_today(model) >= cap
            waits.append(max(self.cooldown_remaining(model), seconds_until_daily_reset() if capped else 0.0))
        return min(waits) if waits else 0.0

    def snapshot(self, models: List[str]) -> List[dict]:
        return [
            {
                "model": m,
                "calls_today": self.calls_today(m),
                "daily_cap": DAILY_CAPS.get(m),
                "cooldown_seconds": round(self.cooldown_remaining(m)),
                "available": self.available(m),
            }
            for m in models
        ]


budget = ModelBudget()


@dataclass
class ModelChoice:
    name: str
    vision: bool  # may receive image attachments
    local: bool = False  # Ollama: no quota accounting


def build_chain(primary: str, has_gemini_key: bool, local_model: str) -> List[ModelChoice]:
    if not has_gemini_key:
        return [ModelChoice(local_model, vision=True, local=True)]
    names = [primary] + [m for m in FALLBACK_MODELS if m != primary]
    vision = VISION_MODELS or {primary}
    return [ModelChoice(n, vision=n in vision) for n in names]
