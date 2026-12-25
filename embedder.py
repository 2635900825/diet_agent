import time

import requests

from config import EMBED_MODEL, OLLAMA_URL

EMBED_URL = OLLAMA_URL.replace("/api/chat", "/api/embeddings")


def get_embedding(text, retries=2, timeout=120):
    """Call Ollama embeddings with one automatic retry for transient loading errors."""
    last_error = ""
    for attempt in range(retries + 1):
        try:
            response = requests.post(
                EMBED_URL,
                json={"model": EMBED_MODEL, "prompt": text},
                timeout=timeout,
            )
            response.raise_for_status()
            data = response.json()
            if "embedding" in data:
                return data["embedding"]
            last_error = str(data.get("error", data))[:300]
        except requests.RequestException as exc:
            last_error = str(exc)[:300]
        if attempt < retries:
            time.sleep(0.8)
    raise RuntimeError(
        f"Ollama 嵌入接口没有返回 embedding（模型 {EMBED_MODEL}）。"
        f"请确认 `ollama list` 中有该模型，且显存足够。最后错误：{last_error}"
    )


def get_embeddings(texts):
    return [get_embedding(t) for t in texts]