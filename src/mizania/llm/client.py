"""One small door to any language model. The rest of the program never knows which one answered."""

from __future__ import annotations

import hashlib
import json
import os
import re
import time
from pathlib import Path
from typing import Protocol

import httpx


class Model(Protocol):
    name: str

    def complete(self, system: str, user: str, schema: dict | None = None) -> str: ...


class Anthropic:
    """api.anthropic.com. ANTHROPIC_API_KEY must be set."""

    def __init__(self, name: str = "claude-sonnet-5-6"):
        self.name = name

    def complete(self, system: str, user: str, schema: dict | None = None) -> str:
        body = {"model": self.name, "max_tokens": 4000, "system": system, "messages": [{"role": "user", "content": user}]}
        headers = {"x-api-key": os.environ["ANTHROPIC_API_KEY"], "anthropic-version": "2023-06-01"}
        answer = _post("https://api.anthropic.com/v1/messages", headers, body)
        return "".join(part.get("text", "") for part in answer["content"])


class OpenAICompatible:
    """OpenAI, Mistral, vLLM, Ollama, LM Studio: anything that speaks /chat/completions."""

    def __init__(self, name: str, base_url: str = "http://localhost:11434/v1", key: str = ""):
        self.name, self.base_url, self.key = name, base_url.rstrip("/"), key

    def complete(self, system: str, user: str, schema: dict | None = None) -> str:
        body = {"model": self.name, "temperature": 0, "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]}
        if schema:
            body["response_format"] = {"type": "json_schema", "json_schema": {"name": "answer", "schema": schema}}
        answer = _post(f"{self.base_url}/chat/completions", {"authorization": f"Bearer {self.key}"} if self.key else {}, body)
        return answer["choices"][0]["message"]["content"] or ""


class LlamaCpp:
    """A model file on this computer, no network. Used in the study with SmolLM2-135M, one of the smallest there is."""

    def __init__(self, path: str, context: int = 8192, name: str | None = None):
        from llama_cpp import Llama

        self.model = Llama(path, n_ctx=context, n_threads=os.cpu_count(), verbose=False, seed=0)
        self.name = name or Path(path).stem

    def complete(self, system: str, user: str, schema: dict | None = None) -> str:
        answer = self.model.create_chat_completion(
            [{"role": "system", "content": system}, {"role": "user", "content": user}], temperature=0.0, max_tokens=1200,
            response_format={"type": "json_object", "schema": schema} if schema else None)
        return answer["choices"][0]["message"]["content"] or ""


class Recorded:
    """Answers kept in one file: the tests and the published results never need a key, a model or a network."""

    def __init__(self, path: Path | str, live: Model | None = None):
        self.path, self.live = Path(path), live
        self.name = live.name if live else "recorded"
        lines = self.path.read_text().splitlines() if self.path.exists() else []
        self.known = {r["prompt"]: r["answer"] for r in map(json.loads, lines)}

    def complete(self, system: str, user: str, schema: dict | None = None) -> str:
        key = hashlib.sha256((system + chr(0) + user).encode()).hexdigest()[:20]
        if key not in self.known:
            if self.live is None:
                raise LookupError("no recorded answer for this prompt")
            self.known[key] = self.live.complete(system, user, schema)
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with open(self.path, "a") as f:
                f.write(json.dumps({"prompt": key, "answer": self.known[key]}, ensure_ascii=False) + "\n")
        return self.known[key]


def from_environment() -> Model | None:
    """MIZANIA_LLM = anthropic:<model> | openai:<model>@<base url> | file:<path to a gguf>. Nothing set: the program runs without a model."""
    setting = os.environ.get("MIZANIA_LLM", "")
    kind, _, rest = setting.partition(":")
    if kind == "anthropic":
        return Anthropic(rest) if rest else Anthropic()
    if kind == "openai":
        name, _, url = rest.partition("@")
        return OpenAICompatible(name, url or "https://api.openai.com/v1", os.environ.get("MIZANIA_LLM_KEY", ""))
    if kind == "file":
        return LlamaCpp(rest)
    return None


def read_json(text: str):
    """The JSON inside an answer, even when the model talks around it. None if there is none."""
    for opening, closing in (("[", "]"), ("{", "}")):
        start, end = text.find(opening), text.rfind(closing)
        if 0 <= start < end:
            try:
                return json.loads(re.sub(r",\s*([\]}])", r"\1", text[start:end + 1]))
            except json.JSONDecodeError:
                continue
    return None


def _post(url: str, headers: dict, body: dict) -> dict:
    for attempt in range(4):
        answer = httpx.post(url, headers=headers, json=body, timeout=120)
        if answer.status_code in (429, 500, 502, 503, 529) and attempt < 3:
            time.sleep(2**attempt)
            continue
        answer.raise_for_status()
        return answer.json()
    raise RuntimeError("the model does not answer")
