import json
import sys

from retriever import retrieve

COLLECTION_NAME = "diet_kb_mixed"
QUESTIONS_FILE = "eval_questions.json"
K_LIST = [1, 3, 5]      # 同时看不同 k 的命中率
MODE = sys.argv[1] if len(sys.argv) > 1 else "hybrid"


with open(QUESTIONS_FILE, "r", encoding="utf-8") as f:
    questions = json.load(f)


def get_sources(query, k):
    hits = retrieve(query, n_results=k, mode=MODE)
    return [meta.get("source", "") for _, meta in hits]


def is_hit(sources, expected):
    return any(any(exp in src for src in sources) for exp in expected)


# ===== 逐题评估 =====
stats = {}          # type -> {k: [hit_count, total]}
refuse_rows = []

for q in questions:
    qtype = q["type"]
    sources_by_k = {k: get_sources(q["question"], k) for k in K_LIST}

    if qtype in ("refuse", "infer"):
        refuse_rows.append((q, sources_by_k[max(K_LIST)]))
        continue

    stats.setdefault(qtype, {k: [0, 0] for k in K_LIST})
    for k in K_LIST:
        hit = is_hit(sources_by_k[k], q["expected_source"])
        stats[qtype][k][1] += 1
        if hit:
            stats[qtype][k][0] += 1

    # 详细输出（只对 fact/multi）
    top_srcs = sources_by_k[3]
    mark = "✅" if is_hit(top_srcs, q["expected_source"]) else "❌"
    print(f"\n[{q['id']}] {mark} {q['question']}")
    print(f"   期望: {q['expected_source']}")
    print(f"   Top-3: {top_srcs}")


# ===== 汇总 =====
print(f"\n{'=' * 50}")
print(f"检索模式：{MODE}")
print("命中率汇总（hit / total）")
print(f"{'类型':<8}" + "".join(f"{'k=' + str(k):<10}" for k in K_LIST))
for qtype, by_k in stats.items():
    line = f"{qtype:<8}"
    for k in K_LIST:
        hit, total = by_k[k]
        line += f"{hit}/{total:<9}"
    print(line)


# ===== 拒答题：只列出，供人工判断 =====
print(f"\n{'=' * 50}")
print("拒答题（库里应无相关内容，人工看 Top-5 是否相关）")
for q, srcs in refuse_rows:
    print(f"\n[{q['id']}] {q['question']}")
    print(f"   Top-5 来源: {srcs}")