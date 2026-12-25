import requests
from urllib.parse import urlparse

from config import OLLAMA_URL, MODEL, EMBED_MODEL


def check_ollama_ready(timeout=5):
    """Raise a friendly RuntimeError if Ollama or required models are unavailable."""
    parsed = urlparse(OLLAMA_URL)
    base = f"{parsed.scheme}://{parsed.netloc}"
    try:
        resp = requests.get(base + "/api/tags", timeout=timeout)
        resp.raise_for_status()
        models = resp.json().get("models", [])
    except Exception as exc:
        raise RuntimeError(
            f"无法连接本地 Ollama 服务（{base}）。请确认 Ollama 已安装并启动：\n"
            f"  1) 打开 Ollama，或在终端运行：ollama serve\n"
            f"  2) 确认默认端口 11434 没有被占用"
        ) from exc

    names = {m.get("name", "") for m in models}
    missing = []
    for want in (MODEL, EMBED_MODEL):
        ok = want in names or ((":" not in want) and (want + ":latest") in names)
        if not ok:
            missing.append(want)
    if missing:
        pulls = "\n".join(f"  ollama pull {m}" for m in missing)
        raise RuntimeError(
            "Ollama 已在运行，但缺少所需模型：" + "、".join(missing) + "\n"
            "请先下载模型：\n" + pulls
        )
    return names
