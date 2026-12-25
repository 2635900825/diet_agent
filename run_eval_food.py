import json
from food_tool import answer_food_query

with open("eval_food.json", "r", encoding="utf-8") as f:
    tests = json.load(f)


def approx_eq(a, b, tol=0.1):
    return a is not None and b is not None and abs(a - b) <= tol


passed = 0
failed = []
for t in tests:
    r = answer_food_query(t["query"])
    kind = t["expect_kind"]
    expected_foods = t.get("expected_foods", [])

    ok = (r["kind"] == kind)
    details = [f"实际类型={r['kind']}"]

    if kind == "not_found":
        ok = ok and not r["ok"]
    else:
        ok = ok and r["ok"]
        if ok and expected_foods:
            same = sorted(r["sources"]) == sorted(expected_foods)
            if not same:
                ok = False
                details.append(f"食物期望={expected_foods}，实际={r['sources']}")
        if ok and kind == "computed":
            lo, hi = t.get("expected_min"), t.get("expected_max")
            if not (approx_eq(r["total_min"], lo) and approx_eq(r["total_max"], hi)):
                ok = False
                details.append(f"热量期望={lo}–{hi}，实际={r['total_min']}–{r['total_max']}")

    passed += int(ok)
    if not ok:
        failed.append(t["id"])
    mark = "✅" if ok else "❌"
    print(f"[{t['id']}] {mark} {t['query']}")
    if not ok or kind == "computed":
        print("   ", "；".join(details))
        print("    ", r["text"].replace("\n", " | ")[:240])

print("\n" + "=" * 50)
print(f"食物热量评测通过率：{passed}/{len(tests)}")
if failed:
    print("失败题：", failed)