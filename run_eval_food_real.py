import json
import sys
from collections import Counter, defaultdict

from query_parser import parse_food_query
from food_tool import answer_food_query

filename = sys.argv[1] if len(sys.argv) > 1 else "eval_food_real.json"
with open(filename, "r", encoding="utf-8") as f:
    tests = json.load(f)


def sources_match(actual, expected):
    if not expected:
        return True
    if len(actual) != len(expected):
        return False
    remaining = list(actual)
    for exp in expected:
        hit = next((a for a in remaining if exp in a), None)
        if hit is None:
            return False
        remaining.remove(hit)
    return True


def approx(a, b, tol=0.15):
    return a is not None and b is not None and abs(a - b) <= tol


passed = 0
failed = []
by_category = defaultdict(lambda: [0, 0])
for t in tests:
    parsed = parse_food_query(t["query"])
    result = answer_food_query(t["query"], parsed_query=parsed)

    cat = t.get("category", "other")
    kind = t["expect_kind"]
    ok = result.get("kind") == kind
    problems = [f"期望kind={kind}，实际={result.get('kind')}"]

    if ok and kind == "computed":
        if not sources_match(result.get("sources", []), t.get("expected_sources", [])):
            ok = False
            problems.append(f"期望来源≈{t.get('expected_sources')}，实际={result.get('sources')}")
        lo, hi = t.get("expected_min"), t.get("expected_max")
        if not (approx(result.get("total_min"), lo) and approx(result.get("total_max"), hi)):
            ok = False
            problems.append(f"期望热量={lo}–{hi}，实际={result.get('total_min')}–{result.get('total_max')}")
    elif ok and kind in ("per100_only",):
        if not sources_match(result.get("sources", []), t.get("expected_sources", [])):
            ok = False
            problems.append(f"期望来源≈{t.get('expected_sources')}，实际={result.get('sources')}")

    by_category[cat][1] += 1
    if ok:
        passed += 1
        by_category[cat][0] += 1
        mark = "✅"
    else:
        failed.append(t["id"])
        mark = "❌"

    print(f"[{t['id']}] {mark} {t['query']}")
    if not ok:
        print("    问题:", "；".join(problems))
        print("    解析:", parsed)
        print("    回答:", result.get("text", "").replace("\n", " | ")[:300])

print("\n" + "=" * 60)
print(f"评测文件：{filename}")
for cat, (ok_n, total_n) in by_category.items():
    print(f"  {cat:<14} {ok_n}/{total_n}")
print(f"总计：{passed}/{len(tests)}")
if failed:
    print("失败题：", ", ".join(failed))