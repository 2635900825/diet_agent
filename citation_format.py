"""Format document citations with publication dates and optional source URLs."""


def _unique_sources(hits):
    seen = set()
    out = []
    for _, meta in hits:
        src = meta.get("source", "")
        if src and src not in seen:
            seen.add(src)
            out.append(meta)
    return out


def format_context(hits):
    blocks = []
    for doc, meta in hits:
        date = meta.get("published") or "日期未知"
        blocks.append(f"[来源：{meta.get('source', '')} | 日期：{date}]\n{doc}")
    return "\n\n".join(blocks)


def format_sources_short(hits):
    parts = []
    for meta in _unique_sources(hits):
        year = (meta.get("published") or "")[:4]
        label = meta.get("source", "")
        parts.append(f"{label}（{year}）" if year else label)
    return " | ".join(parts)


def format_sources_full(hits):
    parts = []
    for meta in _unique_sources(hits):
        date = meta.get("published") or "日期未知"
        url = meta.get("url") or "无URL"
        parts.append(f"{meta.get('source', '')} | {date} | {url}")
    return "\n".join(parts)