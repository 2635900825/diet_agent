"""Local-only interaction logging for real-usage evaluation.

Two JSONL event types are appended to logs/interactions.jsonl:
  - interaction: one per answered user query
  - feedback:    one per /fb command, linked by query_id

No data is sent anywhere. Phone numbers, e-mail addresses and 18-digit IDs are
masked before writing. Logging can be disabled with DIET_AGENT_LOG=0.
"""
import json
import os
import re
import uuid
from datetime import datetime
from pathlib import Path

from config import LOG_DIR, LOG_INTERACTIONS

_SCHEMA_VERSION = 1

FEEDBACK_CODES = {
    "1": ("correct", "回答正确"),
    "2": ("parsed_wrong", "食物或份量理解错"),
    "3": ("calc_wrong", "热量算错"),
    "4": ("false_refusal", "不该拒答/没找到"),
    "5": ("should_refuse", "不该回答/无依据"),
    "6": ("doc_irrelevant", "文档回答不相关"),
    "7": ("other", "其他（可附备注）"),
}

_EMAIL_RE = re.compile(r"\b[\w.+-]+@[\w.-]+\.\w+\b")
_PHONE_RE = re.compile(r"(?<!\d)1[3-9]\d{9}(?!\d)")
_ID18_RE = re.compile(r"(?<!\d)\d{17}[\dXx](?!\d)")


def sanitize_text(text):
    text = str(text or "")
    text = _EMAIL_RE.sub("[EMAIL]", text)
    text = _PHONE_RE.sub("[PHONE]", text)
    text = _ID18_RE.sub("[ID]", text)
    return text


def log_path():
    base = Path(LOG_DIR)
    if not base.is_absolute():
        base = Path(__file__).resolve().parent / base
    return base / "interactions.jsonl"


def new_session_id():
    return datetime.now().strftime("%Y%m%d-%H%M%S") + "-" + uuid.uuid4().hex[:8]


def _now():
    return datetime.now().astimezone().isoformat(timespec="seconds")


def _append(record):
    if not LOG_INTERACTIONS:
        return
    path = log_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(record, ensure_ascii=False) + "\n")


def _compact_food_result(result):
    if result is None:
        return None
    return {
        "ok": result.get("ok"),
        "kind": result.get("kind"),
        "sources": result.get("sources", []),
        "total_min": result.get("total_min"),
        "total_max": result.get("total_max"),
    }


def record_interaction(
    *, session_id, query, route, answer, latency_ms,
    search_query=None, parsed_query=None, food_result=None,
    doc_hits=None,
):
    """Append one interaction record; return its query_id."""
    query_id = "q_" + uuid.uuid4().hex
    doc_hits = doc_hits or []
    record = {
        "schema_version": _SCHEMA_VERSION,
        "event": "interaction",
        "query_id": query_id,
        "session_id": session_id,
        "timestamp": _now(),
        "query": sanitize_text(query),
        "search_query": sanitize_text(search_query) if search_query is not None else None,
        "route": route,
        "answer": sanitize_text(answer),
        "latency_ms": round(float(latency_ms), 1),
        "parsed_query": parsed_query,
        "food_result": _compact_food_result(food_result),
        "doc_hits": [
            {
                "source": m.get("source", ""),
                "source_type": m.get("source_type", ""),
                "preview": sanitize_text((d or "").replace("\n", " ")[:160]),
            }
            for d, m in doc_hits
        ],
    }
    _append(record)
    return query_id


def record_feedback(session_id, query_id, code, note=""):
    """Append a feedback event; return (label, description) or None if invalid."""
    if code not in FEEDBACK_CODES:
        return None
    label, desc = FEEDBACK_CODES[code]
    _append({
        "schema_version": _SCHEMA_VERSION,
        "event": "feedback",
        "session_id": session_id,
        "query_id": query_id,
        "timestamp": _now(),
        "code": code,
        "label": label,
        "description": desc,
        "note": sanitize_text(note),
    })
    return label, desc


def read_events(path=None):
    path = Path(path) if path else log_path()
    if not path.exists():
        return []
    events = []
    with path.open("r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                events.append(json.loads(line))
            except json.JSONDecodeError:
                continue
    return events