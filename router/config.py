"""Reads config/merlin.toml with the owner's own limits over it (settings.py), and keys from .env only at the moment they are used. Refuses to start with settings that would break a rule."""
import importlib.util
import os
import re
import shutil
from pathlib import Path
from typing import Any, Dict

from . import settings

ROOT = Path(__file__).resolve().parent.parent
FILE = ROOT / "config" / "merlin.toml"
OWN = ROOT / "local" / "settings" / "merlin.toml"  # the owner's own limits, never in Git
SHELLS = {".cmd", ".bat", ".ps1", ".sh", ".vbs", ".js"}


class Wrong(Exception):
    """A setting that can't be used, said so that the owner can put it right."""


def load(file: Path | None = None, own: Path | None = None) -> Dict[str, Any]:
    cfg = settings.read(file or os.getenv("MERLIN_CONFIG") or FILE, own or os.getenv("MERLIN_OWN_CONFIG") or OWN)
    check(cfg)
    return cfg


def check(cfg: Dict[str, Any]) -> None:
    accounts = cfg["accounts"]
    if accounts["max_accounts_per_provider"] != 1:
        raise Wrong("accounts.max_accounts_per_provider must be 1")
    for name, n in accounts.items():
        if name != "max_accounts_per_provider" and n > 1:
            raise Wrong(f"{n} accounts are set for {name}; only one per provider is allowed")
    used = [e["account"] for e in cfg["executors"].values()]
    if len(used) != len(set(used)):
        raise Wrong("two executors use the same account")
    grok = cfg["executors"]["grok_cli"]
    if grok["sees_engineering"] or grok["sees_code"] or not set(grok["for"]) <= {"opinion", "research", "live"} or "--no-memory" not in grok["args"] or grok["args"][grok["args"].index("--tools") + 1 if "--tools" in grok["args"] else 0] != "web_search" or any(grok["env"].get(f"GROK_CLAUDE_{x}_ENABLED") != "0" for x in ("AGENTS", "RULES", "SKILLS", "MCPS", "HOOKS")):
        raise Wrong("executors.grok_cli keeps what it is sent, so it never gets drone work or code, and it has no memory, no files of yours and no tool but its search")
    if grok["env"].get("GROK_MAX_RETRIES") != "0" or not 1 <= grok["max_steps"] <= 6:
        raise Wrong("executors.grok_cli: one run per question, without retries (GROK_MAX_RETRIES = \"0\") and with 1 to 6 steps (max_steps)")
    if any(re.match(r"(?:-c|-r|-s|--continue|--resume|--fork\S*|--session-id|--add-dir|--cwd|--worktree)(?:=|$)", a) for a in grok["args"]):
        raise Wrong("executors.grok_cli: every question starts fresh in an empty folder, so no earlier session and no other folder may be named")
    own = cfg["plan_meter"]
    if not 0 <= own["gemini_least_left_pct"] <= 100 or not 0 < own["grok_most_used_pct"] <= 100 or not 0 < own["fresh_sec"] <= 3600 or not 0 <= own["grok_reuse_hours"] <= 24:
        raise Wrong("plan_meter: percentages from 0 to 100, fresh_sec up to 3600 and grok_reuse_hours up to 24")
    if any("skip-permissions" in a or a in ("--yolo", "--always-approve", "--full-auto") or "bypass" in a for e in cfg["executors"].values() for a in e["args"]):
        raise Wrong("no executor may skip its permission questions")
    if any({"chat", "live"} & set(e["for"]) for name, e in cfg["executors"].items() if name not in ("gemini_cli", "grok_cli")):
        raise Wrong("a general question to Merlin goes to Gemini's plan or Grok's, never to Claude or ChatGPT")
    if not cfg["quick"]["url"].startswith("https://generativelanguage.googleapis.com/") or not cfg["quick"]["models"]:
        raise Wrong("quick: the free key is only ever sent to Google, and at least one model must be named")
    if not 0 < cfg["deeper"]["second_after_sec"] <= cfg["deeper"]["first_word_sec"] <= 15:
        raise Wrong("deeper: the second model is asked before the first is given up, and nobody waits longer than 15 seconds")
    if not 0 <= cfg["free_key"]["kept_for_spoken"] <= cfg["free_key"]["per_day"]:
        raise Wrong("free_key: what is kept for spoken questions can't be more than the day has")
    if not 0 <= cfg["tests"]["most_pct"] <= 50:
        raise Wrong("tests.most_pct must leave at least half to the owner")
    cap = cfg["api_cap"]
    if not 0 <= cap["monthly_hard_cap_usd"] <= 100 or not 0 < cap["kill_switch_pct"] <= 100:
        raise Wrong("api_cap: the cap must be 0 to 100 dollars and the kill switch 1 to 100 percent")
    if any(not name.startswith("local_") for name in cap["fallback_audit_order"]):
        raise Wrong("api_cap.fallback_audit_order may only name local models: the paid and the free key never stand in for each other")
    if set(cfg["mode"]["background_allowed_tiers"]) - {"LOCAL_GPU", "METERED_API"}:
        raise Wrong("mode.background_allowed_tiers may only hold LOCAL_GPU and METERED_API")
    if cfg["dlp"]["fail_closed"] is not True:
        raise Wrong("dlp.fail_closed must stay true")
    t = cfg["throttle"]
    if not t["resume_window_pct"] < t["soft_window_pct"] < t["hard_window_pct"] <= 100:
        raise Wrong("throttle: resume, soft and hard must rise in that order")
    if cfg["service"]["host"] not in ("127.0.0.1", "::1"):
        raise Wrong("service.host must be this computer only: 127.0.0.1")
    if re.search(r"(?i)(?<![\d.])e?[1-4](?:\.\d+)?b\b", cfg["local_gpu"]["primary_model"].replace("_", " ")):
        raise Wrong("local_gpu.primary_model reads text from strangers, and a model of 4B or less is too easily misled for that")
    if set(cfg["local_gpu"]["approved_for"]) - {"audit", "web", "entries", "tier0"}:
        raise Wrong("local_gpu.approved_for may hold audit, web, entries and tier0")
    args = cfg["local_gpu"]["server_args"]
    kinds = [args[args.index(k) + 1] if k in args else "f16" for k in ("-ctk", "-ctv")]
    if kinds[0] != kinds[1]:
        raise Wrong("local_gpu.server_args: -ctk and -ctv must be the same, or llama-server silently uses the processor")


def path(value: str) -> Path:
    p = Path(os.path.expandvars(os.path.expanduser(value)))
    return p if p.is_absolute() else ROOT / p


def program(name: str) -> str:
    """The full path of a real program. A .cmd, .bat or .ps1 is refused: Windows would run it through a shell, with the prompt's neighbours on its command line."""
    p = Path(os.path.expandvars(os.path.expanduser(name)))
    if p.is_absolute() or len(p.parts) > 1:
        found = str(p if p.is_absolute() else ROOT / p) if (p if p.is_absolute() else ROOT / p).is_file() else ""
    else:
        found = shutil.which(name if p.suffix or os.name != "nt" else f"{name}.exe") or _winget(p.stem)
    if not found:
        raise FileNotFoundError(f"{name} isn't installed")
    if Path(found).suffix.lower() in SHELLS:
        raise Wrong(f"{Path(found).name} is a script that Windows runs through a shell; give the path of the real .exe in config/merlin.toml")
    return found


def _winget(name: str) -> str:
    """Where winget puts a portable program, for programs that were started before the PATH changed."""
    base = Path(os.getenv("LOCALAPPDATA", "")) / "Microsoft" / "WinGet" / "Packages"
    return next((str(f) for f in base.glob(f"*/{name}.exe")), "") if base.is_dir() else ""


def from_hub(name: str):
    """A module of the hub that needs nothing but Python itself. Its folder isn't a package, so it is loaded by its path."""
    spec = importlib.util.spec_from_file_location(f"merlin_hub_{name}", ROOT / "backend" / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def secret(name: str) -> str:
    """One value of .env. Never kept, printed or logged by whoever asks for it."""
    if os.getenv(name):
        return os.environ[name].strip()
    file = ROOT / ".env"
    for line in file.read_text(encoding="utf-8", errors="replace").splitlines() if file.exists() else []:
        m = re.match(rf"\s*{re.escape(name)}\s*=\s*(.*?)\s*$", line)
        if m:
            return m[1].strip("\"'")
    return ""


def paid_key(cfg: Dict[str, Any]) -> tuple[str, str]:
    """(key, why it can't be used). The key of the paid project, only if it is there and isn't the free one."""
    m = cfg["metered_api"]
    paid, free = secret(m["key_env"]), secret(m["free_key_env"])
    if not paid:
        return "", "there is no paid Gemini key yet"
    if paid == free:
        return "", "the paid key in .env is the same as the free one"
    return (paid, "") if m["enabled"] else ("", "the paid key isn't switched on yet (metered_api.enabled in config/merlin.toml)")


def hide(text: str) -> str:
    """No key may reach a log, a file or an answer, whatever a program writes back."""
    for name in ("GEMINI_API_KEY", "GEMINI_PAID_API_KEY", "MERLIN_INGEST_SECRET", "XAI_API_KEY"):
        key = secret(name)
        text = text.replace(key, "[key]") if len(key) > 7 else text
    return re.sub(r"\bAIza[\w-]+|\bAQ\.[\w-]+|\bsk-[\w-]{12,}", "[key]", text)
