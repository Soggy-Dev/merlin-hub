"""Qwen on this computer's graphics card, through llama-server. It costs nothing, has no tools and reaches nothing outside this PC."""
import json
import subprocess
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

from .. import config
from ..gpu import Lease
from .base import QUIET, Result, short


def post(url: str, body: Dict[str, Any], timeout: float) -> Dict[str, Any]:
    with urllib.request.urlopen(urllib.request.Request(url, json.dumps(body).encode(), {"Content-Type": "application/json"}), timeout=timeout) as r:
        return json.loads(r.read())


class Local:
    name = "local_gpu"

    def __init__(self, cfg: Dict[str, Any], lease: Lease, send: Callable[[str, Dict[str, Any], float], Dict[str, Any]] = post, model: str = ""):
        self.cfg, self.own, self.lease, self.send = cfg, cfg["local_gpu"], lease, send
        self.model, self.last = model or cfg["local_gpu"]["primary_model"], {}

    def up(self) -> bool:
        try:
            with urllib.request.urlopen(self.own["endpoint"].removesuffix("/v1") + "/health", timeout=2) as r:
                return r.status == 200
        except OSError:
            return False

    def start(self) -> None:
        """Starts llama-server if it isn't running. It loads a model at the first question and lets go of it after a minute without one."""
        if self.up():
            return
        host, _, port = self.own["endpoint"].removesuffix("/v1").split("//")[1].partition(":")
        log = config.ROOT / "data" / "llama-server.log"
        with open(log, "wb") as f:
            subprocess.Popen([config.program(self.own["server_bin"]), "--host", host, "--port", port, "--models-dir", str(config.path(self.own["models_dir"])), *self.own["server_args"]],
                             stdin=subprocess.DEVNULL, stdout=f, stderr=subprocess.STDOUT, shell=False, creationflags=QUIET | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0))
        until = time.monotonic() + self.own["start_timeout_sec"]
        while not self.up():
            if time.monotonic() > until:
                raise OSError("llama-server did not start; see data/llama-server.log")
            time.sleep(0.3)

    def ask(self, messages: List[Dict[str, str]], think: bool = False, schema: Optional[Dict[str, Any]] = None, most: int = 2000) -> str:
        """One question. The caller holds the lease. Thinking and a strict form never go together: llama-server drops the form then, or fails."""
        if think and schema is not None:
            raise ValueError("thinking and a JSON schema can't be asked for in one call")
        body: Dict[str, Any] = {"model": self.model, "messages": messages, **(self.own["thinking"] if think else {"temperature": 0.0}), "max_tokens": most, "chat_template_kwargs": {"enable_thinking": think}}
        if schema is not None:
            body["response_format"] = {"type": "json_schema", "json_schema": {"name": "answer", "strict": True, "schema": schema}}
        said = self.send(f"{self.own['endpoint']}/chat/completions", body, self.own["timeout_sec"])
        self.last = {"usage": said.get("usage") or {}, "timings": said.get("timings") or {}, "end": said["choices"][0].get("finish_reason")}
        return str(said["choices"][0]["message"].get("content") or "")

    def run(self, prompt: str, schema: Optional[str] = None, turns: int = 1, seconds: float = 0, work: Optional[Callable[["Local"], str]] = None, ref: str = "task") -> Result:
        """`work`: several questions under one lease, for example a light check."""
        why = self.lease.take(ref, self.own["timeout_sec"] * 2)
        if why:
            return Result(False, wait=why)
        try:
            self.start()
            if work:
                text = work(self)
            else:
                text = self.ask([{"role": "user", "content": prompt}], schema=json.loads(Path(schema).read_text(encoding="utf-8")) if schema else None)
            u = self.last.get("usage", {})
            return Result(bool(text.strip()), text, int(u.get("prompt_tokens") or 0), int(u.get("completion_tokens") or 0), model=self.model, problem="" if text.strip() else "the local model gave no answer")
        except (OSError, ValueError, KeyError, IndexError, config.Wrong) as exc:
            return Result(False, problem=short(f"the local model didn't answer: {exc}"))
        finally:
            self.lease.give_back(ref)
