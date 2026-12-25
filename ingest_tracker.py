import json
import os

INGESTED_FILE = "ingested_urls.json"


def load_ingested():
    """返回 list of dict: [{url, source_type, source_name}, ...]"""
    if not os.path.exists(INGESTED_FILE):
        return []
    with open(INGESTED_FILE, "r", encoding="utf-8") as f:
        return json.load(f)


def load_ingested_urls():
    """返回已入库 URL 的集合，用于 discover 时过滤"""
    return {entry["url"] for entry in load_ingested()}


def add_ingested(entries):
    """entries 是 [{url, source_type, source_name}, ...]，去重后追加。返回新增条数。"""
    current = load_ingested()
    seen = {e["url"] for e in current}
    added = 0
    for e in entries:
        if e["url"] not in seen:
            current.append(e)
            seen.add(e["url"])
            added += 1
    with open(INGESTED_FILE, "w", encoding="utf-8") as f:
        json.dump(current, f, ensure_ascii=False, indent=2)
    return added