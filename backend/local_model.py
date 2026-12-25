"""
The model on this computer, for the hub. It is shared with Merlin (briefing/brain.py), and only one fits on the graphics card, so the hub uses the one that is loaded,
with the same context: another model or another context would make Ollama load it anew, which takes twelve seconds each time.
It looks like the OpenAI client, which is still used for a model server that isn't Ollama.
"""
from types import SimpleNamespace
from typing import Any, Dict, List

import httpx
from openai import AsyncOpenAI

CONTEXT, STAY = 8192, "30m"  # as in briefing/brain.py


def _plain(message: Dict[str, Any]) -> Dict[str, Any]:
    if isinstance(message["content"], str):
        return message
    parts = message["content"]
    return {"role": message["role"], "content": "\n".join(p["text"] for p in parts if p["type"] == "text"), "images": [p["image_url"]["url"].split(",", 1)[-1] for p in parts if p["type"] == "image_url"]}


class Client:
    def __init__(self, base_url: str):
        self.root, self.other = base_url.rstrip("/").removesuffix("/v1"), AsyncOpenAI(base_url=base_url, api_key="ollama-local")
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self.create))

    async def loaded(self, client: httpx.AsyncClient, model: str) -> str:
        """The model of the same family that is in memory now, or "". Raises when this isn't Ollama."""
        there = [m["name"] for m in (await client.get(f"{self.root}/api/ps", timeout=5)).raise_for_status().json()["models"]]
        return model if model in there else next((n for n in there if n.split(":")[0] == model.split(":")[0]), "")

    async def create(self, model: str, messages: List[Dict[str, Any]], temperature: float = 0, max_tokens: int = 500, timeout: float = 90, **more: Any):
        async with httpx.AsyncClient(timeout=timeout) as client:
            try:
                there = await self.loaded(client, model)
            except (httpx.HTTPStatusError, ValueError, KeyError, TypeError):
                return await self.other.chat.completions.create(model=model, messages=messages, temperature=temperature, max_tokens=max_tokens, timeout=timeout, **more)
            body = {"model": there or model, "stream": False, "think": False, "options": {"temperature": temperature, "num_predict": max_tokens, "num_ctx": CONTEXT}, "messages": [_plain(m) for m in messages]}
            if there:
                body["keep_alive"] = STAY
            if (more.get("response_format") or {}).get("type") == "json_object":
                body["format"] = "json"
            said = (await client.post(f"{self.root}/api/chat", json=body)).raise_for_status().json()
        return SimpleNamespace(was_loaded=bool(there), model=body["model"], choices=[SimpleNamespace(message=SimpleNamespace(content=said["message"]["content"]), finish_reason=said.get("done_reason"))],
                               usage=SimpleNamespace(prompt_tokens=said.get("prompt_eval_count") or 0, completion_tokens=said.get("eval_count") or 0, total_tokens=(said.get("prompt_eval_count") or 0) + (said.get("eval_count") or 0)))
