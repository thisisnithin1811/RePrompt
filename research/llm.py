"""Minimal, dependency-free LLM clients (stdlib urllib) used by the benchmark.

Model spec format:  provider:model   e.g.  groq:openai/gpt-oss-120b
Keys come from env: GROQ_API_KEY, OPENAI_API_KEY, ANTHROPIC_API_KEY, GEMINI_API_KEY, OPENROUTER_API_KEY
"""
from __future__ import annotations

import json
import os
import random
import re
import time
import urllib.error
import urllib.request

PROVIDERS = {
    "groq": ("openai", "https://api.groq.com/openai/v1", "GROQ_API_KEY"),
    "openai": ("openai", "https://api.openai.com/v1", "OPENAI_API_KEY"),
    "openrouter": ("openai", "https://openrouter.ai/api/v1", "OPENROUTER_API_KEY"),
    "together": ("openai", "https://api.together.xyz/v1", "TOGETHER_API_KEY"),
    "ollama": ("openai", os.environ.get("OLLAMA_BASE_URL", "http://localhost:11434/v1"), None),
    "anthropic": ("anthropic", "https://api.anthropic.com/v1", "ANTHROPIC_API_KEY"),
    "gemini": ("gemini", "https://generativelanguage.googleapis.com/v1beta", "GEMINI_API_KEY"),
    "mock": ("mock", "", None),  # offline smoke tests: python run_benchmark.py --enhancer mock:x --target mock:x --judge mock:x
}


# Default + preferred models per provider (mirror of PROVIDERS in extension/src/providers.js).
PROVIDER_DEFAULTS = {
    "groq": ("openai/gpt-oss-120b", ["openai/gpt-oss-120b", "openai/gpt-oss-20b", "qwen/qwen3-32b"]),
    "gemini": ("gemini-2.5-flash", ["gemini-2.5-flash", "gemini-2.5-flash-lite", "flash"]),
    "openai": ("gpt-4.1-mini", ["gpt-4.1-mini", "gpt-4o-mini", "gpt-5-mini", "mini"]),
    "anthropic": ("claude-haiku-5-5", ["claude-haiku-5-5", "haiku", "claude-sonnet-5-5", "sonnet"]),
    "openrouter": ("openai/gpt-oss-120b", ["openai/gpt-oss-120b", "meta-llama/llama-3.3-70b-instruct"]),
    "ollama": ("llama3.2", ["llama3", "qwen", "gemma", "mistral"]),
}
# Cloudflare (in front of Groq and others) rejects Python's default "Python-urllib/x.y" agent with
# HTTP 403 "error code: 1010", so every request identifies itself as RePrompt.
USER_AGENT = "RePrompt/1.0.0"

NON_CHAT = re.compile(r"(whisper|guard|tts|embed|moderation|image|dall-e|audio|realtime|transcribe|compound|orpheus|playai|vision-preview|search|aqa|imagen|veo|learnlm)", re.I)


class ModelGone(RuntimeError):
    """The configured model id was retired or is not available for this key."""


def is_model_gone(status: int, msg: str) -> bool:
    m = str(msg).lower()
    return status in (400, 404) and "model" in m and bool(
        re.search(r"(does not exist|not found|decommissioned|deprecated|no longer|not supported|retired|unknown model|invalid model)", m))


def pick_model(provider: str, available: list[str]) -> str | None:
    prefs = PROVIDER_DEFAULTS.get(provider, ("", []))[1]
    for want in prefs:
        if want in available:
            return want
    for want in prefs:
        for a in available:
            if want in a:
                return a
    return available[0] if available else None


def anthropic_speed_params(model: str) -> dict:
    """Mirror of anthropicSpeedParams() in extension/src/providers.js."""
    m = model.lower()
    if re.search(r"claude-haiku-5", m):
        return {"thinking": {"type": "disabled"}, "output_config": {"effort": "low"}}
    if re.search(r"claude-sonnet-5-5", m):
        return {"thinking": {"type": "between_tools"}, "output_config": {"effort": "low"}}
    if re.search(r"claude-(opus|sonnet|fable|mythos)-5|claude-opus-4-[678]|claude-sonnet-4-6", m):
        return {"output_config": {"effort": "low"}}
    return {}


class LLM:
    def __init__(self, spec: str, temperature: float = 0.3, max_tokens: int = 2000, timeout: float = 300, fast: bool = False,
                 key: str | None = None, base_url: str | None = None):
        """fast=True applies the same low-latency settings the extension uses (for the enhancer role).
        key/base_url override the environment (used by the desktop app)."""
        self.fast = fast
        provider, _, model = spec.partition(":")
        if provider not in PROVIDERS or not model:
            raise ValueError(f"Bad model spec '{spec}'. Use provider:model with provider in {list(PROVIDERS)}")
        self.spec, self.provider, self.model = spec, provider, model
        self.kind, self.base, env = PROVIDERS[provider]
        if base_url:
            self.base = base_url.rstrip("/")
        self.key = key if key is not None else (os.environ.get(env, "") if env else "")
        if env and not self.key:
            raise RuntimeError(f"Missing API key ({env}) for {spec}")
        self.temperature, self.max_tokens, self.timeout = temperature, max_tokens, timeout

    def __call__(self, system: str, user: str, max_tokens: int | None = None, temperature: float | None = None) -> str:
        mt = max_tokens or self.max_tokens
        temp = self.temperature if temperature is None else temperature
        for attempt in range(6):
            try:
                return self._call(system, user, mt, temp)
            except urllib.error.HTTPError as e:
                body = e.read().decode("utf-8", "ignore")[:300]
                if e.code in (408, 409, 429, 500, 502, 503, 504, 529) and attempt < 5:
                    time.sleep(min(60, 2 ** attempt + random.random() * 2))
                    continue
                raise RuntimeError(f"{self.spec} HTTP {e.code}: {body}") from None
            except (urllib.error.URLError, TimeoutError) as e:
                if attempt < 5:
                    time.sleep(2 ** attempt)
                    continue
                raise RuntimeError(f"{self.spec}: {e}") from None
        raise RuntimeError("unreachable")

    def once(self, system: str, user: str, max_tokens: int | None = None, temperature: float | None = None) -> str:
        """Single attempt, no retry sleeps (interactive use). Raises ModelGone for retired models."""
        try:
            return self._call(system, user, max_tokens or self.max_tokens, self.temperature if temperature is None else temperature)
        except urllib.error.HTTPError as e:
            raw = e.read().decode("utf-8", "ignore")
            try:
                msg = json.loads(raw).get("error", {}).get("message", raw)
            except (ValueError, AttributeError):
                msg = raw
            if is_model_gone(e.code, msg):
                raise ModelGone(msg[:300]) from None
            raise RuntimeError(f"HTTP {e.code}: {str(msg)[:300]}") from None
        except (urllib.error.URLError, TimeoutError) as e:
            raise RuntimeError(f"network: {getattr(e, 'reason', e)}") from None

    def list_models(self) -> list[str]:
        if self.kind == "openai":
            url, headers = f"{self.base}/models", ({"Authorization": f"Bearer {self.key}"} if self.key else {})
        elif self.kind == "anthropic":
            url, headers = f"{self.base}/models?limit=100", {"x-api-key": self.key, "anthropic-version": "2023-06-01"}
        elif self.kind == "gemini":
            url, headers = f"{self.base}/models?pageSize=200", {"x-goog-api-key": self.key}
        else:
            return []
        with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": USER_AGENT, **headers}), timeout=15) as r:
            data = json.loads(r.read().decode())
        if self.kind == "gemini":
            ids = [m["name"].removeprefix("models/") for m in data.get("models", []) if "generateContent" in m.get("supportedGenerationMethods", [])]
        else:
            ids = [m["id"] for m in data.get("data", []) if m.get("active", True) is not False]
        return [i for i in ids if not NON_CHAT.search(i)]

    def _post(self, url, headers, body):
        req = urllib.request.Request(url, data=json.dumps(body).encode(),
                                     headers={"Content-Type": "application/json", "User-Agent": USER_AGENT, **headers})
        with urllib.request.urlopen(req, timeout=self.timeout) as r:
            return json.loads(r.read().decode())

    def _call(self, system, user, max_tokens, temperature):
        if self.kind == "mock":
            if "impartial expert evaluator" in system:
                return '{"reason": "mock", "winner": "%s"}' % random.choice("AB")
            if "Score the AI response" in system:
                return '{"helpfulness": 7, "correctness": 8, "relevance": 7, "completeness": 6, "clarity": 8}'
            if system.startswith("You are RePrompt"):
                return "Here is the enhanced prompt:\n\nI need help with: " + user.split("<<<\n")[-1].split("\n>>>")[0]
            return "Mock answer to: " + user[:80]
        if self.kind == "openai":
            body = {"model": self.model, "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]}
            bare = self.model.replace("openai/", "")
            if bare.startswith("gpt-oss"):  # open-weight reasoning model (Groq, OpenRouter, ...)
                body["max_tokens"], body["temperature"] = max_tokens + 2000, temperature
                if self.provider == "groq":
                    body["include_reasoning"] = False
                    if self.fast:
                        body["reasoning_effort"] = "low"
            elif bare.startswith(("o1", "o3", "o4", "gpt-5")):
                body["max_completion_tokens"] = max_tokens + 4000
            else:
                body["max_tokens"], body["temperature"] = max_tokens, temperature
            headers = {"Authorization": f"Bearer {self.key}"} if self.key else {}
            data = self._post(f"{self.base}/chat/completions", headers, body)
            return data["choices"][0]["message"]["content"] or ""
        if self.kind == "anthropic":
            # Claude 5.x rejects temperature/top_p/top_k, so sampling params are never sent.
            # Thinking is on by default and counts toward max_tokens -> leave generous headroom.
            body = {"model": self.model, "system": system, "max_tokens": max(max_tokens, 16000) if not self.fast else max_tokens + 1000,
                    "messages": [{"role": "user", "content": user}]}
            if self.fast:
                body.update(anthropic_speed_params(self.model))
            data = self._post(f"{self.base}/messages", {"x-api-key": self.key, "anthropic-version": "2023-06-01"}, body)
            if data.get("stop_reason") == "refusal":
                raise RuntimeError(f"{self.spec}: refusal ({(data.get('stop_details') or {}).get('category')})")
            return "".join(c.get("text", "") for c in data.get("content", []) if c.get("type") == "text")
        if self.kind == "gemini":
            gen = {"maxOutputTokens": max_tokens, "temperature": temperature}
            if "2.5-flash" in self.model:  # same as the extension: no thinking, for speed
                gen["thinkingConfig"] = {"thinkingBudget": 0}
            data = self._post(
                f"{self.base}/models/{self.model}:generateContent",
                {"x-goog-api-key": self.key},
                {"systemInstruction": {"parts": [{"text": system}]}, "contents": [{"role": "user", "parts": [{"text": user}]}],
                 "generationConfig": gen},
            )
            parts = (data.get("candidates") or [{}])[0].get("content", {}).get("parts", [])
            return "".join(p.get("text", "") for p in parts)
        raise ValueError(self.kind)
