"""End-to-end evaluation for multi-turn meal memory, driven through diet_agent.py."""
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
PY = sys.executable


def run_query(query, meal_path, log_dir, timeout=240):
    env = os.environ.copy()
    env.update({
        "PYTHONIOENCODING": "utf-8",
        "DIET_MEAL_STORE_PATH": str(meal_path),
        "DIET_AGENT_LOG_DIR": str(log_dir),
        "DIET_AGENT_LOG": "0",
        "DIET_AGENT_DEBUG": "0",
    })
    proc = subprocess.run(
        [PY, str(ROOT / "diet_agent.py")],
        input=query + "\nexit\n",
        text=True, encoding="utf-8", errors="replace",
        capture_output=True, env=env, cwd=str(ROOT), timeout=timeout,
    )
    return proc.stdout, proc.stderr, proc.returncode


def load_records(path):
    if not Path(path).exists():
        return []
    return json.loads(Path(path).read_text(encoding="utf-8")).get("records", [])


def main():
    checks = []
    def add(name, condition, detail=""):
        checks.append((name, bool(condition), detail))

    with tempfile.TemporaryDirectory(prefix="meal_eval_") as d:
        d = Path(d)
        meal = d / "meal_records.json"
        logs = d / "logs"

        # Scenario A: record, total, filter, undo, no duplicate on hypothetical query
        out, err, rc = run_query("我早餐吃了两个鸡蛋", meal, logs)
        recs = load_records(meal)
        add("A1 早餐记录保存1条", rc == 0 and len(recs) == 1 and "已记录" in out, f"rc={rc}, records={len(recs)}, out={out[-300:]}")
        add("A2 早餐记录为鸡蛋139千卡", recs and recs[0].get("meal") == "breakfast" and abs(recs[0].get("kcal_min", 0) - 139) < 0.1, str(recs[:1]))

        out, err, rc = run_query("今天吃了多少热量？", meal, logs)
        add("A3 今日合计139", "139" in out and "已记录（今天）" in out, out[-300:])

        out, err, rc = run_query("今天午餐吃了100克鸡胸肉", meal, logs)
        recs = load_records(meal)
        add("A4 午餐记录追加", len(recs) == 2 and any(r.get("meal") == "lunch" for r in recs), str(recs))

        out, err, rc = run_query("今天一共吃了多少热量？", meal, logs)
        add("A5 今日合计257", "257" in out, out[-300:])

        out, err, rc = run_query("今天早餐吃了多少热量？", meal, logs)
        add("A6 早餐筛选139", "139" in out and "早餐" in out, out[-300:])

        out, err, rc = run_query("昨天晚餐吃了200克米饭", meal, logs)
        recs = load_records(meal)
        add("A7 昨天晚餐记录", len(recs) == 3 and any(r.get("meal") == "dinner" and r.get("input") == "米饭" for r in recs), str(recs))

        out, err, rc = run_query("昨天吃了多少热量？", meal, logs)
        add("A8 昨天合计232", "232" in out and "已记录（昨天）" in out, out[-300:])

        out, err, rc = run_query("今天一共吃了多少热量？", meal, logs)
        add("A9 昨天记录不影响今天合计", "257" in out, out[-300:])

        out, err, rc = run_query("/meals", meal, logs)
        add("A10 /meals 显示今日合计", "257" in out, out[-300:])

        out, err, rc = run_query("/undo", meal, logs)
        recs = load_records(meal)
        add("A11 /undo 删除最近一批", len(recs) == 2 and "已撤销" in out, f"records={len(recs)}, out={out[-200:]}")

        out, err, rc = run_query("昨天吃了多少热量？", meal, logs)
        add("A12 撤销后昨天无记录", "还没有记录" in out, out[-200:])

        out_before = load_records(meal)
        out, err, rc = run_query("如果吃200克鸡胸肉，热量是多少？", meal, logs)
        out_after = load_records(meal)
        add("A13 假设问题不写入记录", len(out_after) == len(out_before), f"before={len(out_before)}, after={len(out_after)}")

        out, err, rc = run_query("今天吃了多少热量？", meal, logs)
        add("A14 假设问题不影响今日合计", "257" in out, out[-300:])

    with tempfile.TemporaryDirectory(prefix="meal_eval_b_") as d:
        d = Path(d)
        meal = d / "meal_records.json"
        logs = d / "logs"
        out, err, rc = run_query("我昨天吃了两个鸡蛋，今天吃一块鸡胸肉，今天吃的热量是多少", meal, logs)
        recs = load_records(meal)
        add("B1 复杂句回答今天118–177", "118–177" in out, out[-400:])
        add("B2 复杂句记录所有2项", len(recs) == 2, str(recs))
        if len(recs) == 2:
            dates = sorted({r.get("date") for r in recs})
            add("B3 记录分别落在两天", len(dates) == 2, str(dates))
            meals = {r.get("meal") for r in recs}
            add("B4 未提餐次时不猜meal", meals == {"unspecified"}, str(meals))

        out, err, rc = run_query("今天吃了多少热量？", meal, logs)
        add("B5 今日合计来自已记录", "118.0–177.0" in out, out[-300:])
        out, err, rc = run_query("昨天吃了多少热量？", meal, logs)
        add("B6 昨日合计来自已记录", "139" in out, out[-300:])

    with tempfile.TemporaryDirectory(prefix="meal_eval_c_") as d:
        d = Path(d)
        meal = d / "meal_records.json"
        logs = d / "logs"
        out, err, rc = run_query("我今天吃了点鸡胸肉", meal, logs)
        recs = load_records(meal)
        add("C1 未给份量不强行记账", len(recs) == 0, f"records={len(recs)}")
        out, err, rc = run_query("今天吃了多少热量？", meal, logs)
        add("C2 无记录时给出提示", "还没有记录" in out, out[-300:])

    passed = 0
    failed = []
    for name, ok, detail in checks:
        print(("✅" if ok else "❌"), name)
        if ok:
            passed += 1
        else:
            failed.append(name)
            print("    ", detail[:500])
    print("\n" + "=" * 50)
    print(f"餐次记忆评测通过率：{passed}/{len(checks)}")
    if failed:
        print("失败：", ", ".join(failed))
    sys.exit(0 if passed == len(checks) else 1)


if __name__ == "__main__":
    main()