"""Minimal client for a local Ollama server, using only the standard library.

Every setting can be overridden with an environment variable, so teammates can point the
code at another machine (for example a Colab GPU) or another model without code changes:

    FRA_OLLAMA_URL    default http://localhost:11434
    FRA_LLM_MODEL     default llama3.1:8b
    FRA_EMBED_MODEL   default nomic-embed-text
    FRA_NUM_CTX       default 8192 (context window, in tokens, for generation)
    FRA_NUM_PREDICT   default 2048 (most tokens one answer may generate; stops a model that
                      keeps repeating itself, instead of waiting for the timeout)
    FRA_TIMEOUT_S     default 900 (seconds per request; generation on CPU can be slow)
"""
import json
import os
import urllib.error
import urllib.request
from dataclasses import dataclass, field


@dataclass(frozen=True)
class OllamaConfig:
    url: str = field(default_factory=lambda: os.environ.get("FRA_OLLAMA_URL", "http://localhost:11434").rstrip("/"))
    llm_model: str = field(default_factory=lambda: os.environ.get("FRA_LLM_MODEL", "llama3.1:8b"))
    embed_model: str = field(default_factory=lambda: os.environ.get("FRA_EMBED_MODEL", "nomic-embed-text"))
    num_ctx: int = field(default_factory=lambda: int(os.environ.get("FRA_NUM_CTX", "8192")))
    num_predict: int = field(default_factory=lambda: int(os.environ.get("FRA_NUM_PREDICT", "2048")))
    timeout_s: float = field(default_factory=lambda: float(os.environ.get("FRA_TIMEOUT_S", "900")))


class OllamaError(RuntimeError):
    """Raised with a message that says how to fix the problem."""


def _post(config: OllamaConfig, path: str, payload: dict, model: str) -> dict:
    request = urllib.request.Request(
        config.url + path, data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"}, method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=config.timeout_s) as response:
            return json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as error:
        body = error.read().decode("utf-8", errors="replace")
        if error.code == 404 and "not found" in body.lower():
            raise OllamaError(f"Ollama model '{model}' is not downloaded. Run: ollama pull {model}") from None
        raise OllamaError(f"Ollama returned HTTP {error.code} for {path}: {body}") from None
    except urllib.error.URLError as error:
        raise OllamaError(
            f"Cannot reach Ollama at {config.url} ({error.reason}). "
            "Start it with 'ollama serve' or the Ollama app, or set FRA_OLLAMA_URL."
        ) from None


def embed(texts: list[str], config: OllamaConfig | None = None) -> list[list[float]]:
    """Return one embedding per input text, in order."""
    config = config or OllamaConfig()
    if not texts:
        return []
    result = _post(config, "/api/embed", {"model": config.embed_model, "input": texts}, config.embed_model)
    vectors = result.get("embeddings")
    if not isinstance(vectors, list) or len(vectors) != len(texts):
        raise OllamaError("Ollama returned an unexpected number of embeddings.")
    return vectors


def chat(prompt: str, *, system: str | None = None, config: OllamaConfig | None = None,
         temperature: float = 0.0, seed: int = 0) -> dict:
    """Generate one non-streamed reply. Returns the text plus Ollama's timing and token counts."""
    config = config or OllamaConfig()
    messages = ([{"role": "system", "content": system}] if system else []) + [{"role": "user", "content": prompt}]
    payload = {"model": config.llm_model, "messages": messages, "stream": False,
               "options": {"temperature": temperature, "seed": seed, "num_ctx": config.num_ctx,
                           "num_predict": config.num_predict}}
    result = _post(config, "/api/chat", payload, config.llm_model)
    prompt_tokens = result.get("prompt_eval_count")
    return {
        "text": result.get("message", {}).get("content", "").strip(),
        "model": result.get("model", config.llm_model),
        "prompt_tokens": prompt_tokens,
        "output_tokens": result.get("eval_count"),
        "total_seconds": (result.get("total_duration") or 0) / 1e9,
        # Ollama silently drops the start of prompts longer than num_ctx.
        "context_possibly_truncated": bool(prompt_tokens and prompt_tokens >= config.num_ctx),
        "num_predict": config.num_predict,
        # The answer was cut off at num_predict tokens (usually a model repeating itself).
        "hit_token_limit": result.get("done_reason") == "length",
    }
