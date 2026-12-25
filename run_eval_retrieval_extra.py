import json
from retriever import retrieve

with open("eval_retrieval_extra.json", "r", encoding="utf-8") as f:
    tests = json.load(f)

for mode in ("vector", "bm25", "hybrid"):
    counts = {1: 0, 3: 0, 5: 0}
    misses = []
    for t in tests:
        hits = [meta.get("source", "") for _, meta in retrieve(t["question"], n_results=5, mode=mode)]
        for k in counts:
            if any(any(exp in src for src in hits[:k]) for exp in t["expected_source"]):
                counts[k] += 1
        if not any(any(exp in src for src in hits[:3]) for exp in t["expected_source"]):
            misses.append(t["id"])
    print(f"{mode:<8} top1={counts[1]}/{len(tests)} top3={counts[3]}/{len(tests)} top5={counts[5]}/{len(tests)} misses@3={misses}")