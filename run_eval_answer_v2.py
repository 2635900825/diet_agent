"""Answer-layer evaluation for the extended document RAG set."""
import argparse
import json

from citation_format import format_context
from llm_client import call_model
from prompts import RAG_SYSTEM_PROMPT
from retriever import retrieve

N_RESULTS = 5


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--file", default="eval_questions_v2.json")
    ap.add_argument("--mode", default="hybrid")
    ap.add_argument("--show-answer", action="store_true")
    args = ap.parse_args()
    with open(args.file, encoding="utf-8") as f:
        questions = json.load(f)

    passed = 0
    failed = []
    for q in questions:
        hits = retrieve(q["question"], n_results=N_RESULTS, mode=args.mode)
        context = format_context(hits)
        messages = [
            {"role": "system", "content": RAG_SYSTEM_PROMPT},
            {"role": "user", "content": f"参考资料：\n{context}\n\n问题：{q['question']}"},
        ]
        answer = call_model(messages, temperature=0)
        hit_kws = [k for k in q.get("expected_keywords", []) if k in answer]
        srcs = [m.get("source", "") for _, m in hits]
        src_ok = any(any(e in s for s in srcs) for e in q.get("expected_source", []))
        ok = bool(hit_kws) and src_ok
        if ok:
            passed += 1
        else:
            failed.append(q["id"])
        print(("✅" if ok else "❌"), q["id"], q["question"])
        print("   keywords:", hit_kws, "| source_ok:", src_ok, "| top:", srcs[:2])
        if not ok or args.show_answer:
            print("   answer:", answer[:500].replace("\\n", " "))

    print("\\n" + "=" * 50)
    print(f"扩展文档回答层通过率：{passed}/{len(questions)}")
    if failed:
        print("失败：", ", ".join(failed))


if __name__ == "__main__":
    main()