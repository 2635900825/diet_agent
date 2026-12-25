"""Summary / export tool for local interaction logs (for evaluation work)."""
import argparse
import json
from collections import Counter
from pathlib import Path

from interaction_logger import FEEDBACK_CODES, log_path, read_events


def build_review_rows(events):
    interactions = {}
    order = []
    feedback = {}
    for ev in events:
        if ev.get("event") == "interaction":
            qid = ev.get("query_id")
            if qid and qid not in interactions:
                order.append(qid)
            if qid:
                interactions[qid] = ev
        elif ev.get("event") == "feedback":
            qid = ev.get("query_id")
            if qid:
                feedback[qid] = ev  # later feedback overwrites earlier feedback

    rows = []
    for qid in order:
        item = interactions[qid]
        fb = feedback.get(qid, {})
        rows.append({
            "query_id": qid,
            "session_id": item.get("session_id"),
            "timestamp": item.get("timestamp"),
            "query": item.get("query"),
            "route": item.get("route"),
            "answer": item.get("answer"),
            "latency_ms": item.get("latency_ms"),
            "parsed_query": item.get("parsed_query"),
            "food_result": item.get("food_result"),
            "doc_sources": [h.get("source") for h in item.get("doc_hits", [])],
            "feedback_label": fb.get("label"),
            "feedback_note": fb.get("note", ""),
        })
    return rows


def main():
    ap = argparse.ArgumentParser(description="查看/导出本地评测日志")
    ap.add_argument("file", nargs="?", default=None, help="JSONL 日志路径，默认 logs/interactions.jsonl")
    ap.add_argument("--export", default=None, help="导出人工复核用的 JSONL 到指定路径")
    ap.add_argument("--unlabeled-only", action="store_true", help="导出时只保留还没有反馈的交互")
    args = ap.parse_args()

    path = Path(args.file) if args.file else log_path()
    events = read_events(path)
    rows = build_review_rows(events)

    if not rows:
        print(f"还没有交互日志：{path}")
        return

    print(f"日志文件：{path}")
    print(f"交互记录：{len(rows)} 条；会话：{len(set(r['session_id'] for r in rows))} 个")
    print(f"时间范围：{rows[0]['timestamp']} ～ {rows[-1]['timestamp']}")

    route_counts = Counter(r["route"] for r in rows)
    print("\n按路由：", dict(route_counts))
    food_kinds = Counter((r.get("food_result") or {}).get("kind") for r in rows if r["route"] == "food")
    if food_kinds:
        print("食物回答类型：", dict(food_kinds))

    labeled = [r for r in rows if r.get("feedback_label")]
    print(f"\n有反馈：{len(labeled)}/{len(rows)}")
    labels = Counter(r["feedback_label"] for r in labeled)
    if labels:
        for label, n in labels.most_common():
            print(f"  {label:<15} {n}")
    else:
        print("  （还没有反馈）")

    print("\n最近 5 条：")
    for r in rows[-5:]:
        fb = r.get("feedback_label") or "-"
        print(f"  {r['query_id']} | {r['timestamp']} | {r['route']} | fb={fb} | {r['query'][:50]}")

    if args.export:
        export_rows = [r for r in rows if (not args.unlabeled_only or not r.get("feedback_label"))]
        out = Path(args.export)
        out.parent.mkdir(parents=True, exist_ok=True)
        with out.open("w", encoding="utf-8") as f:
            for r in export_rows:
                f.write(json.dumps(r, ensure_ascii=False) + "\n")
        print(f"\n已导出 {len(export_rows)} 条到 {out}")


if __name__ == "__main__":
    main()