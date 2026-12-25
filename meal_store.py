"""Local structured meal records for multi-turn calorie totals.

`record` action from query_parser writes items here. `total` action reads them.
This is deliberately simple JSON (small personal log), local-only.
"""
import json
import uuid
from datetime import date, datetime, timedelta
from pathlib import Path

from config import MEAL_STORE_PATH

_REL_DAY_OFFSET = {"today": 0, "yesterday": -1, "day_before_yesterday": -2}
_DATE_LABELS = {"today": "今天", "yesterday": "昨天", "day_before_yesterday": "前天"}
_MEAL_LABELS = {"breakfast": "早餐", "lunch": "午餐", "dinner": "晚餐", "snack": "加餐"}


def _now_dt(now=None):
    if now is None:
        return datetime.now()
    return now


def _path(path=None):
    return Path(path) if path is not None else Path(MEAL_STORE_PATH)


def _load(path=None):
    p = _path(path)
    if not p.exists():
        return {"version": 1, "records": []}
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
        if not isinstance(data, dict) or not isinstance(data.get("records"), list):
            raise ValueError("invalid meal store")
        return data
    except Exception:
        # Do not silently destroy a corrupt file: ask the caller to fix/remove it.
        raise RuntimeError(f"餐次记录文件无法读取或格式损坏：{p}")


def _save(data, path=None):
    p = _path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def _iso_date_for(label, now=None):
    """Resolve today/yesterday/... to an ISO date; unspecified means today for new records."""
    dt = _now_dt(now)
    base = dt.date() if isinstance(dt, datetime) else dt
    delta = _REL_DAY_OFFSET.get(label, 0)
    return (base + timedelta(days=delta)).isoformat()


def _scope_date_iso(scope, now=None):
    """Resolve a query target date. 'all' returns None; unspecified defaults to today."""
    if scope == "all":
        return None
    dt = _now_dt(now)
    base = dt.date() if isinstance(dt, datetime) else dt
    delta = _REL_DAY_OFFSET.get(scope, 0)
    return (base + timedelta(days=delta)).isoformat()


def add_records_from_result(parsed_query, result, now=None, query_id=None, path=None):
    """Persist a computed food result as meal records; return the saved records."""
    if not result.get("ok") or result.get("kind") not in ("computed",):
        return []
    items = result.get("items", [])
    raw_items = parsed_query.get("items", [])
    if not items or len(items) != len(raw_items):
        return []

    data = _load(path)
    batch_id = "mb_" + uuid.uuid4().hex[:12]
    created_at = _now_dt(now).astimezone().isoformat(timespec="seconds")
    target_date = parsed_query.get("target_date", "unspecified")
    target_meal = parsed_query.get("target_meal", "unspecified")

    saved = []
    for raw, it in zip(raw_items, items):
        if not it.get("has_amount"):
            continue
        item_date = raw.get("date", "unspecified")
        if item_date == "unspecified" and target_date in _REL_DAY_OFFSET:
            item_date = target_date
        meal = raw.get("meal", "unspecified")
        if meal == "unspecified" and target_meal in _MEAL_LABELS:
            meal = target_meal

        rec = {
            "id": "m_" + uuid.uuid4().hex[:12],
            "batch_id": batch_id,
            "created_at": created_at,
            "date": _iso_date_for(item_date, now),
            "meal": meal,
            "input": it.get("input", raw.get("food", "")),
            "matched": it.get("matched", ""),
            "amount": raw.get("quantity"),
            "unit": raw.get("unit"),
            "amount_text": it.get("amount_text"),
            "kcal_min": it.get("kcal_min"),
            "kcal_max": it.get("kcal_max"),
            "query_id": query_id,
        }
        data["records"].append(rec)
        saved.append(rec)

    if saved:
        _save(data, path)
    return saved


def filter_records(records, target_date="today", target_meal="unspecified", now=None):
    date_iso = _scope_date_iso(target_date, now)
    out = []
    for r in records:
        if date_iso is not None and r.get("date") != date_iso:
            continue
        if target_meal != "unspecified" and r.get("meal") != target_meal:
            continue
        out.append(r)
    return out


def summarize_meals(parsed_query, now=None, path=None):
    """Build a total-result dict from stored records for a total query."""
    data = _load(path)
    target_date = parsed_query.get("target_date", "unspecified")
    target_meal = parsed_query.get("target_meal", "unspecified")
    # "unspecified" in a total query most naturally means today.
    if target_date == "unspecified":
        target_date = "today"
    rows = filter_records(data["records"], target_date, target_meal, now)

    label_parts = []
    if target_date == "all":
        label_parts.append("全部日期")
    else:
        label_parts.append(_DATE_LABELS.get(target_date, "今天"))
    if target_meal in _MEAL_LABELS:
        label_parts.append(_MEAL_LABELS[target_meal])
    label = "、".join(label_parts)

    if not rows:
        return {
            "ok": False, "kind": "no_meal_records",
            "text": f"在「{label}」还没有记录任何食物。请先告诉我吃了什么和份量（例如：早餐吃了两个鸡蛋）。",
            "sources": [], "items": [], "total_min": None, "total_max": None,
        }

    lines = []
    for r in sorted(rows, key=lambda x: (x.get("date", ""), x.get("created_at", ""))):
        date_prefix = ""
        if target_date == "all":
            date_prefix = f"{r.get('date', '')} "
        meal_txt = _MEAL_LABELS.get(r.get("meal"), "") or "未注明餐次"
        amount = r.get("amount_text") or ""
        kcal_lo, kcal_hi = r.get("kcal_min"), r.get("kcal_max")
        if kcal_hi is None:
            kcal_hi = kcal_lo
        kcal_txt = f"{kcal_lo:.0f}" if abs((kcal_hi or 0) - (kcal_lo or 0)) < 0.05 else f"{kcal_lo:.1f}–{kcal_hi:.1f}"
        lines.append(f"- {date_prefix}{meal_txt}：{r.get('input', '')} {amount} ≈ {kcal_txt} 千卡")

    total_min = sum(float(r.get("kcal_min") or 0) for r in rows)
    total_max = sum(float(r.get("kcal_max") or r.get("kcal_min") or 0) for r in rows)
    total_txt = f"{total_min:.0f}" if abs(total_max - total_min) < 0.05 else f"{total_min:.1f}–{total_max:.1f}"
    text = f"已记录（{label}）：\n" + "\n".join(lines) + f"\n合计约 {total_txt} 千卡。"
    return {
        "ok": True, "kind": "total", "text": text,
        "sources": [], "items": rows,
        "total_min": total_min, "total_max": total_max,
    }


def undo_last_batch(path=None):
    """Remove the most recently added batch; return the removed records."""
    data = _load(path)
    recs = data.get("records", [])
    if not recs:
        return []
    last_batch = recs[-1].get("batch_id")
    removed = [r for r in recs if r.get("batch_id") == last_batch]
    data["records"] = [r for r in recs if r.get("batch_id") != last_batch]
    _save(data, path)
    return removed


def format_records(records):
    lines = []
    for r in records:
        meal = _MEAL_LABELS.get(r.get("meal"), "") or "未注明餐次"
        lines.append(f"{meal}：{r.get('input', '')} {r.get('amount_text', '')} ≈ {r.get('kcal_min')} 千卡")
    return "\n".join(lines)