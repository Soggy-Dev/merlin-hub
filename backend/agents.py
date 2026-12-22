"""Who the agents are: read from agents.json, the one list shared by the backend, both pages and the local tools.

It holds no secrets. An agent's token is MERLIN_MCP_<ID>_TOKEN in .env.agents, which only the gateway reads: the gateway turns
the token into the agent's ID, and the ID decides here what that agent may do. See "Adding an agent" in README.md.
"""
import json
import os
import re
from typing import Any, Dict, FrozenSet

_HERE = os.path.dirname(os.path.abspath(__file__))
AGENTS_FILE = os.getenv("MERLIN_AGENTS_FILE") or next(
    (p for p in (os.path.join(_HERE, "agents.json"), os.path.join(_HERE, "..", "frontend", "public", "agents.json")) if os.path.isfile(p)),
    os.path.join(_HERE, "agents.json"),
)

# What a gateway token may do. "local" agents have none: they submit from this computer with the ingest secret.
ACCESS: Dict[str, FrozenSet[str]] = {
    "full": frozenset({"submit", "read"}),
    "submit": frozenset({"submit"}),
    "read": frozenset({"read"}),
    "local": frozenset(),
}
UNKNOWN = "UNKNOWN"
_ID = re.compile(r"^[A-Z][A-Z0-9_]{0,31}$")
_COLOR = re.compile(r"^#[0-9a-fA-F]{6}$")
_MODEL = re.compile(r"^[a-z0-9_-]{1,40}$")


def load(path: str = AGENTS_FILE) -> Dict[str, Dict[str, Any]]:
    try:
        with open(path, encoding="utf-8") as f:
            rows = json.load(f)["agents"]
    except (OSError, ValueError, KeyError, TypeError) as exc:
        raise RuntimeError(f"agents.json could not be read: {type(exc).__name__}: {exc}")
    out: Dict[str, Dict[str, Any]] = {}
    for row in rows:
        who = row.get("id", "?")
        problem = (
            "id must be capitals, digits and _" if not _ID.match(who) or who == UNKNOWN
            else "is listed twice" if who in out
            else "needs a name" if not str(row.get("name", "")).strip()
            else "color must look like #10a37f" if not _COLOR.match(row.get("color", ""))
            else "model must be a file name without .glb, or none" if not _MODEL.match(row.get("model", "guest"))
            else f"access must be one of {', '.join(ACCESS)}" if row.get("access") not in ACCESS
            else "app must be an https address" if not str(row.get("app", "https://")).startswith("https://")
            else ""
        )
        if problem:
            raise RuntimeError(f"agents.json: {who}: {problem}")
        out[who] = row
    return out


AGENTS = load()


def known(agent: str) -> str:
    """The agent's ID, or UNKNOWN for anyone who is not on the list."""
    agent = (agent or "").upper()
    return agent if agent in AGENTS else UNKNOWN


def may(agent: str, what: str) -> bool:
    return agent in AGENTS and what in ACCESS[AGENTS[agent]["access"]]


def answers(agent: str) -> bool:
    """Whether the owner can write back: only to agents with an app to continue in."""
    return bool(AGENTS.get(agent, {}).get("app"))


def notice(agent: str) -> str:
    """The warning that every entry from this agent carries, or an empty string."""
    return str(AGENTS.get(agent, {}).get("unverified", ""))
