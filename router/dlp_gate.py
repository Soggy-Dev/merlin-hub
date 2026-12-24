"""Everything that would leave this computer passes here first. If it can't be checked, it doesn't leave.

What is found decides where it may still go:
  secret, finance, export   nowhere: no cloud model, on no key
  cad                       only to the paid Gemini key and the plans with sees_engineering, and only for an audit or a second opinion
  code                      not to a plan with sees_code = false
Nothing found is ever written down: only which rule matched.
"""
import json
import os
import re
import subprocess
import tempfile
import tomllib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Dict, List

from . import config

LOCAL, PAID, FREE = "local", "metered_api", "gemini_free"
QUIET = getattr(subprocess, "CREATE_NO_WINDOW", 0)

WORDS = config.from_hub("routing")  # the hub's own lists of words: there is one of each
CODE = re.compile(r"```|^\s*(?:def|class) \w+.*:\s*$|^\s*(?:from [\w.]+ )?import [\w.{* ]+|^\s*(?:export |async )*(?:function|const|let|var|interface) \w+|^\s*#include\b|=>\s*\{|\bSELECT\b.+\bFROM\b|\b[\w-]+\.(?:py|tsx?|jsx?|cpp|hpp|ino|rs|go|java|cs|sql|ps1|sh|toml)\b|[A-Z]:\\\\?\w+", re.M)
PLAID = re.compile(r"\baccess-(?:production|sandbox|development)-[0-9a-f-]{20,}")  # a key to a bank connection


@dataclass
class Verdict:
    ok: bool
    reasons: List[str] = field(default_factory=list)  # in plain words, for the owner; never with what was found
    kinds: List[str] = field(default_factory=list)  # secret, finance, export, cad, code, scanner


def finance(text: str, cfg: Dict[str, Any]) -> bool:
    """The owner's own money. MERLIN_PRIVATE_WORDS in .env adds the names of their banks and brokers."""
    own = [w.strip() for w in config.secret("MERLIN_PRIVATE_WORDS").split(",") if w.strip()]
    return bool(WORDS._MONEY.search(text) or PLAID.search(text)) or any(re.search(rf"(?<!\w){re.escape(w)}(?!\w)", text, re.I) for w in own)


class ScannerFailed(Exception):
    pass


class Gate:
    def __init__(self, cfg: Dict[str, Any], run: Callable = subprocess.run):
        self.cfg, self.run = cfg, run

    def _rules(self) -> tuple[str, Dict[str, str]]:
        """The public rules and the owner's private ones as one text, and which kind each of them is."""
        d, text, kinds = self.cfg["dlp"], "", {}
        for n, name in enumerate((d["custom_rules"], d["private_rules"])):
            file = config.path(name)
            if n and not file.exists():
                continue
            raw = file.read_text(encoding="utf-8")
            for rule in tomllib.loads(raw).get("rules", []):
                kinds[rule["id"]] = next((t for t in ("cad", "export", "finance") if t in rule.get("tags", [])), "secret")
            text += "\n" + (raw if not n else raw[raw.index("[[rules]]"):] if "[[rules]]" in raw else "")
        return text, kinds

    def scan(self, text: str) -> List[tuple[str, str]]:
        """(kind, rule) of everything Betterleaks found. Raises ScannerFailed unless it says itself that it read all of it."""
        d = self.cfg["dlp"]
        data = text.encode("utf-8", errors="replace")
        if len(data) > d["max_bytes"]:
            raise ScannerFailed("it is too large to be checked")
        rules_file = ""
        try:
            rules, kinds = self._rules()
            with tempfile.NamedTemporaryFile("w", suffix=".toml", delete=False, encoding="utf-8") as f:
                f.write(rules)
                rules_file = f.name
            # Its own settings from the environment are taken away: one of them would send what it finds to the provider to try it out.
            env = {k: v for k, v in os.environ.items() if not k.upper().startswith(("BETTERLEAKS", "GITLEAKS")) and not any(s in k.upper() for s in ("KEY", "SECRET", "TOKEN", "PASSWORD"))}
            done = self.run([config.program(d["scanner_bin"]), "stdin", "-c", rules_file, "--no-banner", "--no-color", "--redact", "--no-allow-signatures", "--exit-code=42", "--jsonl", "-l", "error"],
                            input=data, capture_output=True, timeout=d["timeout_sec"], env=env, shell=False, creationflags=QUIET)
        except (OSError, ValueError, subprocess.SubprocessError, config.Wrong, KeyError) as exc:
            raise ScannerFailed({"FileNotFoundError": "Betterleaks or its rules are missing", "TimeoutExpired": "Betterleaks took too long"}.get(type(exc).__name__, f"Betterleaks could not run ({type(exc).__name__})")) from exc
        finally:
            if rules_file:
                Path(rules_file).unlink(missing_ok=True)
        try:
            lines = [json.loads(x) for x in done.stdout.decode("utf-8").splitlines() if x.strip()]
            end = lines[-1]["scan"]
            found = [x["finding"]["rule_id"] for x in lines if "finding" in x]
        except (ValueError, KeyError, IndexError, UnicodeDecodeError) as exc:
            raise ScannerFailed("Betterleaks gave no report") from exc
        if done.returncode not in (0, 42) or end.get("state") != "complete" or end.get("num_findings") != len(found) or (done.returncode == 42) != bool(found) or (data and not end.get("bytes_scanned")):
            raise ScannerFailed("Betterleaks didn't finish its check")
        return [(kinds.get(r, "secret"), r) for r in found]

    def check(self, text: str, destination: str, audit: bool = False, engineering: bool = False, cleared: bool = False, public: bool = False) -> Verdict:
        """May this text go there? `cleared`: the owner said that what sounds like export control isn't. `public`: a published article: it may be about armies, drones or money, and only a key in it stops it."""
        if destination == LOCAL:
            return Verdict(True)
        try:
            found = self.scan(text)
        except ScannerFailed as exc:
            return Verdict(False, [f"It could not be checked, so it stays here: {exc}"], ["scanner"])
        except Exception as exc:  # fail closed, whatever it was
            return Verdict(False, [f"It could not be checked, so it stays here: {type(exc).__name__}"], ["scanner"])
        kinds: Dict[str, str] = {}
        if any(k == "secret" for k, _ in found):
            kinds["secret"] = "It holds something that looks like a key or a password (" + ", ".join(sorted({r for k, r in found if k == "secret"})) + ")"
        if not public and (finance(text, self.cfg) or any(k == "finance" for k, _ in found)):
            kinds["finance"] = "It is about your own finances"
        if not public:
            words = WORDS.mentions_export(text) if self.cfg["export_control"]["hold_when_mentioned"] else []
            if not cleared and (words or any(k == "export" for k, _ in found)):
                kinds["export"] = "It mentions export control or a military use" + (f" ({', '.join(words)})" if words else "")
            plan = self.cfg["executors"].get(destination, {})
            if any(k == "cad" for k, _ in found) or engineering:
                if not audit or not (destination == PAID or plan.get("sees_engineering")):
                    kinds["cad"] = "It is engineering work, which only this PC may see, or the paid Gemini key when it audits it"
            if not plan.get("sees_code", True) and CODE.search(text):
                kinds["code"] = "It holds program code or names of code files, which this one may not see"
        return Verdict(not kinds, list(kinds.values()), list(kinds))
