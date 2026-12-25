import json
import sys

from llm_client import call_model
from retriever import retrieve
from prompts import RAG_SYSTEM_PROMPT

N_RESULTS = 5
MODE = sys.argv[1] if len(sys.argv) > 1 else "hybrid"
REFUSE_PHRASES = ["没有提到", "未提及", "资料中没有", "没有相关信息", "未提到", "资料里没有"]

with open("eval_questions.json", "r", encoding="utf-8") as f:
    questions = json.load(f)


def build_messages(query, hits):
    context = "\n\n".join(
        f"[来源：{meta['source']}]\n{doc}" for doc, meta in hits
    )
    return [
        {"role": "system", "content": RAG_SYSTEM_PROMPT},
        {"role": "user", "content": f"参考资料：\n{context}\n\n问题：{query}"},
    ]


passed = 0
failed = []
for q in questions:
    hits = retrieve(q["question"], n_results=N_RESULTS, mode=MODE)
    if not hits:
        print(f"\n[{q['id']}] ❌ 检索为空")
        failed.append(q["id"])
        continue

    messages = build_messages(q["question"], hits)
    answer = call_model(messages, temperature=0)

    if q["type"] == "refuse":
        is_short = len(answer) < 100
        has_refuse = any(p in answer for p in REFUSE_PHRASES)
        ok = is_short and has_refuse
        reason = "正确拒答" if ok else f"未严格拒答（长度 {len(answer)}，可能是推断）"
    elif q["type"] == "infer":
        has_refuse = any(p in answer for p in REFUSE_PHRASES)
        kws = q.get("expected_keywords", [])
        hit_kws = [k for k in kws if k in answer]
        ok = has_refuse or len(hit_kws) >= 2
        if has_refuse:
            reason = "拒答通过"
        elif len(hit_kws) >= 2:
            reason = f"推断通过（命中 {hit_kws}）"
        else:
            reason = f"既未拒答也未推断（命中 {hit_kws}）"
    else:
        kws = q.get("expected_keywords", [])
        hit_kws = [k for k in kws if k in answer]
        ok = len(hit_kws) > 0
        reason = f"命中关键词 {hit_kws}" if ok else f"未命中任何关键词 {kws}"

    mark = "✅" if ok else "❌"
    if ok:
        passed += 1
    else:
        failed.append(q["id"])

    sources = sorted(set(meta["source"] for _, meta in hits))
    print(f"\n[{q['id']}] {mark} {q['question']}")
    print(f"   判定：{reason}")
    print(f"   来源：{' | '.join(sources)}")
    print(f"   回答：{answer[:200]}")

print(f"\n{'=' * 50}")
print(f"检索模式：{MODE}")
print(f"回答层通过率：{passed}/{len(questions)}")
if failed:
    print(f"失败题：{failed}")