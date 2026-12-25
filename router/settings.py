"""config/merlin.toml, and over it the owner's own limits from local/settings/merlin.toml, which Git ignores.

The public file holds low example values on purpose: whatever the private file doesn't say, or all of it when it is missing or can't be read, stays low.
Only the router reads the private one: no container may see anything of local/ (briefing/proof.py checks that), so the hub asks for its limits at /limits.
"""
import tomllib
from typing import Any, Dict

NAME = "local/settings/merlin.toml"
_said = set()


def _say(text: str) -> None:
    if text not in _said:  # once per program: the settings are read often
        _said.add(text)
        print(f"[settings] {text}", flush=True)


def _alike(a: Any, b: Any) -> bool:
    numbers = [isinstance(x, (int, float)) and not isinstance(x, bool) for x in (a, b)]
    return all(numbers) or type(a) is type(b)


def over(base: Dict[str, Any], own: Dict[str, Any], where: str = "") -> Dict[str, Any]:
    """Puts the owner's values in place of the public ones. A name that isn't in the public file, or another kind of value, changes nothing: a typing error must not lift a limit unseen."""
    for name, value in own.items():
        if name not in base or not _alike(base[name], value):
            _say(f"{where}{name} in {NAME} is {'not a setting' if name not in base else 'the wrong kind of value'}, so it is left out")
        elif isinstance(value, dict):
            over(base[name], value, f"{where}{name}.")
        else:
            base[name] = value
    return base


def read(public: Any, own: Any) -> Dict[str, Any]:
    with open(public, "rb") as f:
        cfg = tomllib.load(f)
    try:
        with open(own, "rb") as f:
            return over(cfg, tomllib.load(f))
    except FileNotFoundError:
        _say(f"{NAME} isn't there, so the low example limits of config/merlin.toml count")
    except (OSError, ValueError) as exc:  # ValueError: not TOML, or not text
        _say(f"{NAME} can't be read ({type(exc).__name__}), so the low example limits of config/merlin.toml count")
    return cfg
