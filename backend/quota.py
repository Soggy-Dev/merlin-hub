"""Quota awareness for the Chief Auditor: 429 detection, per-model daily caps, cooldowns, fallback routing.

The daily counts are in the database (usage.py), so a restart does not reset them. Every request counts before it is
sent, also one that fails and every retry. Cooldowns are in memory: after a restart a model that Google refused may be
tried once more, and that request counts too.
"""
import os
import re
import time
from dataclasses import dataclass, replace  # noqa: F401
from datetime import datetime, time as clock, timedelta, timezone
from typing import Dict, List, Optional, Tuple
from zoneinfo import ZoneInfo

import httpx
import openai
from sqlalchemy.exc import SQLAlchemyError

import merlin_router
import usage


def env_flag(name: str, default: bool = False) -> bool:
    raw = os.getenv(name)
    if raw is None or not raw.strip():
        return default
    return raw.strip().lower() in ("1", "true", "yes", "on")


def _csv(name: str, default: str = "") -> List[str]:
    return [p.strip() for p in os.getenv(name, default).split(",") if p.strip()]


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
# Tried in order after GEMINI_MODEL when that one is out of quota or refuses. When all are out, the audit is put off; nothing else is
# tried. Check the exact model IDs against your Gemini API model list before relying on them.
FALLBACK_MODELS = _csv("GEMINI_FALLBACK_MODELS", "gemini-4-hydrogen")
TIMEOUT_SECONDS = 300  # how long one request may take: with high thinking an answer can need minutes, and a paid one that is given up on may still be billed
# Models allowed to receive image attachments. Everything else gets a text-only prompt.
VISION_MODELS = set(_csv("GEMINI_VISION_MODELS"))
# "model=requests_per_day" pairs, counted from midnight to midnight Pacific time, when Google resets its own count.
DAILY_CAPS = _caps(os.getenv("MODEL_DAILY_CAPS", "gemini-helium=20,gemini-4-hydrogen=20"))
# For a Gemini model that is not in the list, so none is ever without a cap.
DEFAULT_DAILY_CAP = int(os.getenv("MODEL_DAILY_CAP_DEFAULT", "20"))
# One short wait-and-retry on a per-minute 429; anything longer moves on to the next model.
MAX_429_WAIT_SECONDS = float(os.getenv("AUDIT_429_MAX_WAIT_SECONDS", "20"))
MAX_429_RETRIES_PER_MODEL = int(os.getenv("AUDIT_429_RETRIES_PER_MODEL", "1"))
DEFAULT_COOLDOWN_SECONDS = float(os.getenv("AUDIT_COOLDOWN_SECONDS", "900"))
# The only models that run on the paid key: Helium, and Neon when the owner presses its button. Neither is ever swapped for another.
_PAID = merlin_router.SETTINGS.get("metered_api", {})  # under v2 they are named in config/merlin.toml
PAID_MODEL, PAID_BEST = _PAID.get("model", "gemini-helium"), _PAID.get("best_model", "gemini-4-neon")

_PACIFIC = ZoneInfo("America/Los_Angeles")  # with summer time, as Google counts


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


def hide_keys(said: str) -> str:
    """No key may reach a log, an entry or a page, whatever a provider writes back."""
    for name in ("GEMINI_API_KEY", "GEMINI_PAID_API_KEY"):
        key = os.getenv(name, "").strip()
        said = said.replace(key, "[key]") if len(key) > 7 else said
    return re.sub(r"\bAIza[\w-]+|\bAQ\.[\w-]+", "[key]", said)


def problem(exc: BaseException) -> str:
    """What went wrong with a request, in the provider's own words where it gave any. Shown on the entry, so never with a key in it."""
    if isinstance(exc, (openai.APITimeoutError, httpx.TimeoutException, TimeoutError)):
        return f"no answer within {TIMEOUT_SECONDS} seconds"
    if isinstance(exc, (openai.APIConnectionError, httpx.TransportError, ConnectionError)):
        return "the connection failed"
    body, code = getattr(exc, "body", None), _status_code(exc)
    body = body[0] if isinstance(body, list) and body else body
    inner = body.get("error", body) if isinstance(body, dict) else {}
    said = " ".join(str((inner.get("message") if isinstance(inner, dict) else "") or "").split())
    said = hide_keys(said)
    said = said if len(said) <= 200 else said[:199].rsplit(" ", 1)[0] + "…"
    return ": ".join(filter(None, [f"HTTP {code}" if code else type(exc).__name__, said]))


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


def next_daily_reset(now: Optional[datetime] = None) -> datetime:
    """The next midnight in Pacific time, in UTC. Also right on the days the clocks change."""
    today = (now or datetime.now(timezone.utc)).astimezone(_PACIFIC).date()
    return datetime.combine(today + timedelta(days=1), clock.min, tzinfo=_PACIFIC).astimezone(timezone.utc)


def seconds_until_daily_reset(now: Optional[datetime] = None) -> float:
    now = now or datetime.now(timezone.utc)
    return (next_daily_reset(now) - now).total_seconds()


@dataclass
class ModelChoice:
    name: str
    vision: bool  # may receive image attachments
    local: bool = False  # Ollama: no quota accounting
    paid: bool = False  # goes out on the paid key, see spend.py
    spoken: bool = False  # the owner asked for it aloud, so it may use what the free key keeps for that

    @property
    def key(self) -> str:
        """The name it is counted under: the same model on the two keys has two counts."""
        return f"paid:{self.name}" if self.paid else self.name

    @property
    def said(self) -> str:
        return f"{self.name} on the paid key" if self.paid else self.name


def cap_of(model: ModelChoice) -> Optional[int]:
    """Requests per day. Every Gemini model has a cap, also one that is not listed; the local model has none."""
    return None if model.local else DAILY_CAPS.get(model.key, DEFAULT_DAILY_CAP)


class ModelBudget:
    """Daily caps and cooldowns. The counts are in the database; when it cannot be reached, nothing may be sent."""

    def __init__(self, counts: Optional[usage.Counts] = None) -> None:
        self._counts = counts or (usage.RouterCounts() if merlin_router.V2 else usage.Counts())
        self._cooldown_until: Dict[str, float] = {}  # model -> monotonic deadline
        self._full_at_google: Dict[str, str] = {}  # model -> the day for which Google itself said that it is used up

    def _ask(self, what, *args):
        try:
            return what(*args)
        except SQLAlchemyError as exc:
            print(f"[quota] the daily count is not available: {type(exc).__name__}", flush=True)
            raise QuotaDeferred("the daily request count could not be read, so nothing was sent") from exc
        except (merlin_router.Away, merlin_router.No) as exc:
            raise QuotaDeferred(str(exc)) from exc

    def take(self, model: ModelChoice) -> Optional[str]:
        """Counts one request, before it is sent. Returns the day it counts for, or None when the cap is reached."""
        day = _pacific_day()
        return day if self._ask(self._counts.take, day, model.key, cap_of(model), model.spoken) else None

    def take_named(self, name: str, cap: int) -> bool:
        """Counts one use of a feature that has a daily limit of its own, beside the models' caps."""
        return self._ask(self._counts.take, _pacific_day(), name, cap)

    def record_failure(self, model: ModelChoice, day: str) -> None:
        self._ask(self._counts.failed, day, model.key)

    def _today(self) -> Dict[str, Tuple[int, int]]:
        return self._ask(self._counts.on, _pacific_day())

    def cooldown_remaining(self, model: str) -> float:
        return max(0.0, self._cooldown_until.get(model, 0.0) - time.monotonic())

    def cooldown(self, model: str, seconds: float, google_full: bool = False) -> None:
        self._cooldown_until[model] = time.monotonic() + seconds
        if google_full:
            self._full_at_google[model] = _pacific_day()

    def capped(self, chain: List[ModelChoice]) -> List[ModelChoice]:
        """The models that have used all their requests for today, or may not touch what is left of the free key."""
        today, kept = self._today(), self.kept(chain)
        return [m for m in chain if m in kept or self._full(m, today)]

    @staticmethod
    def _full(m: ModelChoice, today: Dict[str, Tuple[int, int]]) -> bool:
        return cap_of(m) is not None and today.get(m.key, (0, 0))[0] >= cap_of(m)

    def kept(self, chain: List[ModelChoice]) -> List[ModelChoice]:
        """The models that have to wait because the rest of the free key's day is for spoken questions."""
        ask = [m for m in chain if not (m.local or m.paid or m.spoken)]
        left = self._ask(self._counts.left_for_audits) if ask else None
        return ask if left is not None and left <= 0 else []

    def usable(self, chain: List[ModelChoice]) -> List[ModelChoice]:
        full = self.capped(chain)
        return [m for m in chain if m not in full and self.cooldown_remaining(m.key) <= 0]

    def next_available_in(self, chain: List[ModelChoice]) -> float:
        """Seconds until at least one of these models can be tried again."""
        full = self.capped(chain)
        waits = [max(self.cooldown_remaining(m.key), seconds_until_daily_reset() if m in full else 0.0) for m in chain]
        return min(waits) if waits else 0.0

    def limits(self, chain: List[ModelChoice]) -> str:
        """Which daily caps are reached, in plain words. Empty when none is."""
        today = self._today()
        full = [f"The hub's safety limit is reached for {m.said}: {cap_of(m)} requests a day, until midnight in California." for m in chain if self._full(m, today)]
        return " ".join([*full, *(["The hub's safety limit for audits is reached: the rest of the free Gemini key's day is kept for your spoken questions, until midnight in California."] if self.kept(chain) else [])])

    def why_not(self, chain: List[ModelChoice]) -> str:
        """Why each model that cannot be used now is out."""
        full, usable = self.capped(chain), self.usable(chain)
        resting = [f"Google's limit is reached for {m.said}, until midnight in California." if self._full_at_google.get(m.key) == _pacific_day() else f"{m.said} is resting after a refused or failed request." for m in chain if m not in full and m not in usable]
        return " ".join(filter(None, [self.limits(chain), *resting]))

    def snapshot(self, chain: List[ModelChoice]) -> List[dict]:
        today, usable = self._today(), self.usable(chain)
        return [
            {
                "model": m.name,
                "paid": m.paid,
                "calls_today": today.get(m.key, (0, 0))[0],
                "failed_today": today.get(m.key, (0, 0))[1],
                "daily_cap": cap_of(m),
                "cooldown_seconds": round(self.cooldown_remaining(m.key)),
                "available": m in usable,
            }
            for m in chain
        ]


budget = ModelBudget()


def paid_chain(best: bool = False) -> List[ModelChoice]:
    return [ModelChoice(PAID_BEST if best else PAID_MODEL, vision=True, paid=True)]


def build_chain(primary: str, has_gemini_key: bool, local_model: str) -> List[ModelChoice]:
    if not has_gemini_key:
        return [ModelChoice(local_model, vision=True, local=True)]
    names = [primary] + [m for m in FALLBACK_MODELS if m != primary]
    vision = VISION_MODELS or {primary}
    return [ModelChoice(n, vision=n in vision) for n in names]
