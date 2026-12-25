"""Evaluate vector / bm25 / hybrid retrieval on an extended retrieval set."""
import argparse
import json
from collections import defaultdict

from retriever import retrieve


def first_hit_rank(sources, expected):
    for idx, src in enumerate(sources, 1):
        if any(exp in src for exp in expected):
            return idx
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("file", nargs="?", default="eval_retrieval_v2_dev.json")
    ap.add_argument("--modes", default="hybrid", help="comma separated: vector,bm25,hybrid")
    ap.add_argument("--errors", action="store_true", help="show misses at top3 for hybrid")
    args = ap.parse_args()

    with open(args.file, "r", encoding="utf-8") as f:
        tests = json.load(f)
    modes = [m.strip() for m in args.modes.split(",") if m.strip()]

    for mode in modes:
        rows = []
        for t in tests:
            hits = retrieve(t["question"], n_results=5, mode=mode)
            sources = [m.get("source", "") for _, m in hits]
            rank = first_hit_rank(sources, t["expected_source"])
            rows.append((t, sources, rank))

        print(f"\n=== {args.file} | mode={mode} | n={len(rows)} ===")
        for k in (1, 3, 5):
            hit = sum(1 for _, _, r in rows if r is not None and r <= k)
            print(f"  hit@{k}: {hit}/{len(rows)}")
        mrr = sum((1.0 / r) if r else 0.0 for _, _, r in rows) / len(rows)
        print(f"  MRR: {mrr:.3f}")

        by_type = defaultdict(list)
        for t, _, r in rows:
            by_type[t.get("type", "other")].append(r)
        for typ, ranks in sorted(by_type.items()):
            n = len(ranks)
            print(f"  {typ:<12} n={n}  hit@1={sum(1 for r in ranks if r and r<=1)}/{n}  hit@3={sum(1 for r in ranks if r and r<=3)}/{n}  MRR={sum((1/r) if r else 0 for r in ranks)/n:.3f}")

        if args.errors and mode == "hybrid":
            print("  Top-3 misses:")
            for t, sources, r in rows:
                if r is None or r > 3:
                    print(f"   {t['id']} {t['question']} | expected={t['expected_source']} | got={sources[:3]}")


if __name__ == "__main__":
    main()