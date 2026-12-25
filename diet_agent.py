import re
import time

from llm_client import call_model
from retriever import retrieve
from memory import maybe_summarize, rebuild_messages
from query_rewriter import rewrite_query
from prompts import RAG_SYSTEM_PROMPT
from food_tool import answer_food_query
from query_parser import parse_food_query, _QTY_TEXT_RE, _num_text_value
from interaction_logger import (
    FEEDBACK_CODES,
    LOG_INTERACTIONS,
    log_path,
    new_session_id,
    record_feedback,
    record_interaction,
)
from config import DEBUG, MEAL_MEMORY_ENABLED
from ollama_check import check_ollama_ready
from citation_format import format_context, format_sources_full, format_sources_short
from meal_store import (
    add_records_from_result,
    delete_record,
    find_records,
    format_records,
    has_recent_duplicate,
    last_record,
    record_brief,
    relative_date_label,
    summarize_meals,
    undo_last_batch,
    update_record,
)

FOOD_TRIGGER_WORDS = ("热量", "卡路里", "千卡", "大卡", "kcal", "多少卡", "吃了", "喝了", "吃过", "喝过")


def _debug(message):
    if DEBUG:
        print(message)


def _print_feedback_help():
    print("[反馈码]")
    for code, (_, desc) in FEEDBACK_CODES.items():
        print(f"  /fb {code}     {desc}")
    print("例子：/fb 3 200克鸡胸肉被算成27千卡\n")




_DATE_CMD_MAP = {"today": "today", "今天": "today", "today": "today", "yesterday": "yesterday",
                 "昨天": "yesterday", "all": "all", "全部": "all"}
_MEAL_CMD_MAP = {"breakfast": "breakfast", "早餐": "breakfast", "早饭": "breakfast",
                 "lunch": "lunch", "午餐": "lunch", "午饭": "lunch",
                 "dinner": "dinner", "晚餐": "dinner", "晚饭": "dinner",
                 "snack": "snack", "加餐": "snack", "零食": "snack"}


def _message_result(text, *, ok=False, kind="meal_memory", sources=None):
    return {"ok": ok, "kind": kind, "text": text, "sources": sources or [],
            "items": [], "total_min": None, "total_max": None}


def _candidate_text(records):
    return "\n".join(f"[{i}] {record_brief(r)}" for i, r in enumerate(records, 1))


def _parse_scope_tokens(tokens):
    target_date, target_meal, rest = "unspecified", "unspecified", []
    for tok in tokens:
        key = tok.lower()
        if key in _DATE_CMD_MAP:
            target_date = _DATE_CMD_MAP[key]
        elif key in _MEAL_CMD_MAP:
            target_meal = _MEAL_CMD_MAP[key]
        else:
            rest.append(tok)
    return target_date, target_meal, "".join(rest)


def _calc_correction_item(term, qty, unit):
    pq = {
        "intent": "calorie", "action": "calculate", "target_food": None,
        "target_date": "unspecified", "target_meal": "unspecified",
        "items": [{"food": term, "quantity": qty, "unit": unit,
                   "date": "unspecified", "meal": "unspecified"}],
    }
    return answer_food_query(term, parsed_query=pq)


def _apply_correction(record, qty, unit, computed):
    item = computed["items"][0]
    new_fields = {
        "input": item.get("input", record.get("input", "")),
        "matched": item.get("matched", ""),
        "amount": qty, "unit": unit,
        "amount_text": item.get("amount_text"),
        "kcal_min": item.get("kcal_min"), "kcal_max": item.get("kcal_max"),
    }
    updated = update_record(record["id"], new_fields)
    if updated is None:
        return _message_result("没有找到要修改的记录（可能已被删除）。", kind="meal_update_failed")
    text = f"已更正记录：{record_brief(record)}\n→ {record_brief(updated)}"
    return _message_result(text, ok=True, kind="meal_corrected",
                           sources=computed.get("sources", []))


def _fix_command(args, pending):
    if not MEAL_MEMORY_ENABLED:
        return "[餐次记忆] 已关闭（DIET_MEAL_MEMORY=0）。\n", pending
    tokens = args.strip().split()
    if not tokens:
        return "用法：/fix <序号> <新数量单位>，或 /fix <食物> <新数量单位>；例如 /fix 1 3个 或 /fix 鸡蛋 3个\n", pending

    record = None
    if tokens[0].isdigit():
        idx = int(tokens[0]) - 1
        if idx < 0 or idx >= len(pending):
            return "候选序号无效，请先让助手列出候选。\n", pending
        record = pending[idx]
        new_text = " ".join(tokens[1:]).strip()
        term = record.get("input", "")
    else:
        new_text = args.strip()
        term = ""

    m = _QTY_TEXT_RE.search(new_text)
    if not m:
        return "没识别到新的数量，例如：/fix 鸡蛋 3个 或 /fix 1 150克\n", pending
    qty = _num_text_value(m.group("num"))
    if qty is None:
        return "无法识别新数量。\n", pending
    unit = m.group("unit")

    if record is None:
        remainder = (new_text[:m.start()] + new_text[m.end():]).strip()
        target_date, target_meal, term = _parse_scope_tokens(remainder.split())
        candidates = find_records(target_food=term or None, target_date=target_date, target_meal=target_meal)
        if not candidates:
            return "没有找到可修改的餐次记录。\n", []
        if len(candidates) > 1:
            return ("找到多条可能的记录，请用 /fix <序号> <新数量单位>：\n"
                    + _candidate_text(candidates) + "\n"), candidates
        record = candidates[0]
        if not term:
            term = record.get("input", "")

    computed = _calc_correction_item(term, qty, unit)
    if not (computed.get("ok") and computed.get("kind") == "computed" and len(computed.get("items", [])) == 1):
        return computed.get("text", "无法计算新的食物热量。") + "\n", pending
    result = _apply_correction(record, qty, unit, computed)
    return result["text"] + "\n", []


def _delete_command(args, pending):
    if not MEAL_MEMORY_ENABLED:
        return "[餐次记忆] 已关闭（DIET_MEAL_MEMORY=0）。\n", pending
    args = args.strip()
    if not args:
        return "用法：/del <食物>，或 /del <序号>；例如 /del 米饭 或 /del 1\n", pending
    if args.isdigit():
        idx = int(args) - 1
        if idx < 0 or idx >= len(pending):
            return "候选序号无效，请先让助手列出候选。\n", pending
        records = [pending[idx]]
    else:
        target_date, target_meal, term = _parse_scope_tokens(args.split())
        records = find_records(target_food=term or None, target_date=target_date, target_meal=target_meal)
    if not records:
        return "没有找到可删除的餐次记录。\n", []
    if len(records) > 1:
        return ("找到多条可能的记录，请用 /del <序号> 指定：\n"
                + _candidate_text(records) + "\n"), records
    removed = delete_record(records[0]["id"])
    if removed is None:
        return "删除失败：记录不存在。\n", []
    return f"已删除：{record_brief(removed)}\n", []


def main():
    summary = ""
    recent = []
    session_id = new_session_id()
    last_query_id = None
    pending_meals = []

    print("减肥知识助手已启动。输入 exit 退出。\n")
    try:
        check_ollama_ready()
    except RuntimeError as exc:
        print(f"[启动失败] {exc}\n")
        return

    if LOG_INTERACTIONS:
        print(f"[评测日志] 本地记录开启：{log_path()}")
        print("[反馈] 每次回答后可输入 /fb <1-7> [备注] 记录上一条回答的问题；/help 查看帮助。\n")
    else:
        print("[评测日志] 已关闭（DIET_AGENT_LOG=0）。\n")
    if not MEAL_MEMORY_ENABLED:
        print("[餐次记忆] 已关闭（DIET_MEAL_MEMORY=0），不会保存或查询餐次记录。\n")

    while True:
        query = input("你：").strip()
        low = query.lower()
        if low in ("exit", "q"):
            break
        if not query:
            continue

        if low in ("/help", "help"):
            print("命令：exit 退出；/meals [today|yesterday|all] 查看餐次记录；")
            print("      /fix <食物或序号> <新数量单位> 更正；/del <食物或序号> 删除；/undo 撤销最近一批；")
            print("      /fb <1-7> [备注] 给上一条回答反馈；/fb 查看反馈码；/last 查看上一条 query_id\n")
            continue
        if low == "/fb":
            _print_feedback_help()
            continue
        if low.startswith("/fb"):
            if not LOG_INTERACTIONS:
                print("[反馈] 评测日志已关闭，无法记录。\n")
                continue
            args = query[3:].strip()
            if not args:
                _print_feedback_help()
                continue
            parts = args.split(maxsplit=1)
            code = parts[0]
            note = parts[1] if len(parts) > 1 else ""
            if code not in FEEDBACK_CODES:
                print("未知反馈码，请输入 /fb 1-7。\n")
                continue
            if last_query_id is None:
                print("当前会话还没有可反馈的回答。\n")
                continue
            label, desc = record_feedback(session_id, last_query_id, code, note)
            print(f"[反馈已记录] {desc}（query_id={last_query_id}）\n")
            continue
        if low == "/last":
            print(f"上一条 query_id：{last_query_id or '无'}\n")
            continue
        if low.startswith("/fix"):
            msg, pending_meals = _fix_command(query[4:].strip(), pending_meals)
            print(msg + "\n")
            continue
        if low.startswith("/del"):
            msg, pending_meals = _delete_command(query[4:].strip(), pending_meals)
            print(msg + "\n")
            continue
        if low == "/meals" or low.startswith("/meals "):
            parts = low.split(maxsplit=1)
            scope_raw = parts[1].strip() if len(parts) > 1 else "today"
            scope_map = {"today": "today", "今天": "today", "yesterday": "yesterday",
                         "昨天": "yesterday", "all": "all", "全部": "all", "全部日期": "all"}
            scope = scope_map.get(scope_raw)
            if not scope:
                print("用法：/meals [today|yesterday|all]\n")
                continue
            summary_result = summarize_meals({"target_date": scope, "target_meal": "unspecified"})
            print(summary_result["text"] + "\n")
            continue
        if low == "/undo":
            removed = undo_last_batch()
            if removed:
                print(f"[已撤销] 删除了最近 {len(removed)} 条餐次记录：")
                print(format_records(removed) + "\n")
            else:
                print("餐次记录里没有可撤销的内容。\n")
            continue

        total_t0 = time.perf_counter()
        pending_meals = []

        # 1. 直接含热量触发词的问题不做改写（省一次模型调用）
        # Corrections/deletions without calorie words must also reach the meal parser.
        action_hint_re = re.compile(
            r"(?:^|[，,。])\s*(?:不是|不对|错了)|改成|改为|应该是|其实是|更正|删掉|删了|删除|去掉|清除|不要记"
            r"|(?:再|还)(?:加|来|要|吃|喝)"
        )
        direct_food_query = any(w in query for w in FOOD_TRIGGER_WORDS) or bool(action_hint_re.search(query))
        if direct_food_query:
            search_query = query
            _debug("[耗时] 改写 0.00s（热量问题，跳过改写）")
        else:
            rewrite_t0 = time.perf_counter()
            search_query = rewrite_query(recent, query)
            _debug(f"[耗时] 改写 {time.perf_counter() - rewrite_t0:.2f}s")
            if search_query != query:
                _debug(f"[检索改写] {query} → {search_query}")

        is_food_query = any(w in search_query for w in FOOD_TRIGGER_WORDS) or bool(action_hint_re.search(search_query))

        # 2. 食物热量问题：查找 -> Python 计算 -> 模板化回答，不交给 LLM 算数
        if is_food_query:
            calc_t0 = time.perf_counter()
            parse_t0 = time.perf_counter()
            parsed_query = parse_food_query(search_query)
            _debug(f"[耗时] 语义解析 {time.perf_counter() - parse_t0:.2f}s")
            saved_records = []
            duplicate_suppressed = False

            if parsed_query.get("parse_error"):
                _debug("[解析] 结构化解析失败，回退旧正则解析")
                result = answer_food_query(search_query)
            else:
                action = parsed_query.get("action", "calculate")
                _debug(
                    "[解析] action=%s intent=%s target_date=%s target_meal=%s items=%s"
                    % (action, parsed_query["intent"], parsed_query["target_date"],
                       parsed_query["target_meal"],
                       [(it["food"], it["quantity"], it["unit"], it["date"], it["meal"])
                        for it in parsed_query["items"]])
                )
                if action == "total":
                    result = summarize_meals(parsed_query)
                elif action == "delete":
                    if not MEAL_MEMORY_ENABLED:
                        result = _message_result("餐次记忆已关闭（DIET_MEAL_MEMORY=0）。", kind="meal_memory_disabled")
                    else:
                        candidates = find_records(
                            parsed_query.get("target_food"),
                            parsed_query.get("target_date", "unspecified"),
                            parsed_query.get("target_meal", "unspecified"),
                        )
                        if not candidates:
                            result = _message_result("没有找到匹配的餐次记录可删除。", kind="not_found")
                        elif len(candidates) > 1:
                            pending_meals = candidates
                            result = _message_result(
                                "找到多条可能的记录，请用 /del <序号> 指定：\n" + _candidate_text(candidates),
                                kind="meal_candidates",
                            )
                        else:
                            removed = delete_record(candidates[0]["id"])
                            result = _message_result(
                                f"已删除：{record_brief(removed)}", ok=True, kind="meal_deleted"
                            )
                elif action == "correct":
                    if not MEAL_MEMORY_ENABLED:
                        result = _message_result("餐次记忆已关闭（DIET_MEAL_MEMORY=0）。", kind="meal_memory_disabled")
                    else:
                        # Compute the corrected item without applying the old record's
                        # date/meal filter to the new value.
                        calc_query = dict(parsed_query)
                        calc_query["target_date"] = "unspecified"
                        calc_query["target_meal"] = "unspecified"
                        calc_result = answer_food_query(search_query, parsed_query=calc_query)
                        if not (calc_result.get("ok") and calc_result.get("kind") == "computed"
                                and len(calc_result.get("items", [])) == 1):
                            result = _message_result(
                                calc_result.get("text", "没有识别到纠正后的食物或份量。") +
                                "\n可改用：/fix <食物> <新数量单位>，例如 /fix 鸡蛋 3个",
                                kind="meal_update_failed",
                            )
                        else:
                            raw_item = calc_query["items"][0]
                            new_item = calc_result["items"][0]
                            target_term = parsed_query.get("target_food") or new_item.get("input", "")
                            candidates = find_records(
                                target_term,
                                parsed_query.get("target_date", "unspecified"),
                                parsed_query.get("target_meal", "unspecified"),
                            )
                            if not candidates:
                                result = _message_result(
                                    f"没有找到要修改的“{target_term}”记录；可先用 /meals 查看。",
                                    kind="not_found",
                                )
                            elif len(candidates) > 1:
                                pending_meals = candidates
                                result = _message_result(
                                    "找到多条可能的记录，请用 /fix <序号> <新数量单位> 指定：\n"
                                    + _candidate_text(candidates),
                                    kind="meal_candidates",
                                )
                            else:
                                result = _apply_correction(
                                    candidates[0], raw_item.get("quantity"), raw_item.get("unit"), calc_result
                                )
                else:
                    result = answer_food_query(search_query, parsed_query=parsed_query)
                    if action == "record" and result.get("ok") and result.get("kind") == "computed":
                        # Record ALL actually eaten items, even when the displayed answer
                        # is scoped to one date/meal (e.g. "昨天…今天早餐多少热量").
                        record_query = parsed_query
                        record_result = result
                        if parsed_query.get("target_date") != "unspecified" or parsed_query.get("target_meal") != "unspecified":
                            record_query = dict(parsed_query)
                            record_query["target_date"] = "unspecified"
                            record_query["target_meal"] = "unspecified"
                            record_result = answer_food_query(search_query, parsed_query=record_query)
                        if record_result.get("ok") and record_result.get("kind") == "computed":
                            # Follow-up like “那再加一碗米饭”: inherit last record's
                            # date/meal only when the user did not state a new one.
                            if MEAL_MEMORY_ENABLED and re.search(r"(?:再|还)(?:加|来|要|吃|喝)", query):
                                last = last_record()
                                if last:
                                    record_query = dict(record_query)
                                    record_query["items"] = [dict(it) for it in record_query.get("items", [])]
                                    has_date_word = any(w in query for w in ("今天", "昨天", "前天", "今日", "昨日"))
                                    has_meal_word = any(w in query for w in ("早餐", "早饭", "午餐", "午饭", "中餐", "晚餐", "晚饭", "加餐", "零食"))
                                    if not has_date_word:
                                        lab = relative_date_label(last.get("date"))
                                        if lab != "unspecified":
                                            for it in record_query["items"]:
                                                it["date"] = lab
                                    if not has_meal_word and last.get("meal") not in (None, "unspecified"):
                                        for it in record_query["items"]:
                                            it["meal"] = last["meal"]

                            repeat_marker = any(w in query for w in ("又", "再次", "第二份", "另一份"))
                            if MEAL_MEMORY_ENABLED and not repeat_marker and has_recent_duplicate(record_query, record_result):
                                duplicate_suppressed = True
                            else:
                                saved_records = add_records_from_result(record_query, record_result)

            _debug(f"[耗时] 语义解析+食物查找与计算 {time.perf_counter() - calc_t0:.2f}s")

            answer = result["text"]
            if saved_records:
                saved_names = "、".join(f"{r['input']} {r.get('amount_text', '')}".strip() for r in saved_records)
                answer += f"\n[已记录] {len(saved_records)} 项：{saved_names}（输入 /meals 查看今日合计，/undo 可撤销）"
            if duplicate_suppressed:
                answer += "\n[未重复记账] 与最近一条记录相同（2分钟内），本次没有再次写入。如果确实又吃了一次，请说“又吃了…”或“再次吃了…”。"
            print(f"助手：{answer}")
            if result["sources"]:
                print(f"  [来源] 食物成分表: {' | '.join(result['sources'])}\n")

            recent.append({"role": "user", "content": query})
            recent.append({"role": "assistant", "content": answer})

            summary_t0 = time.perf_counter()
            recent, summary = maybe_summarize(recent, summary)
            _debug(f"[耗时] 记忆压缩 {time.perf_counter() - summary_t0:.2f}s")
            elapsed = time.perf_counter() - total_t0
            _debug(f"[耗时] 本轮合计 {elapsed:.2f}s\n")

            last_query_id = record_interaction(
                session_id=session_id,
                query=query,
                route="food",
                answer=answer,
                latency_ms=elapsed * 1000,
                search_query=search_query,
                parsed_query=parsed_query,
                food_result=result,
            )
            continue

        # 3. 原有文档知识库分支（指南、新闻、科普文章）
        retrieve_t0 = time.perf_counter()
        hits = retrieve(search_query, n_results=5)
        _debug(f"[耗时] 文档检索 {time.perf_counter() - retrieve_t0:.2f}s，命中 {len(hits)} 条")

        if not hits:
            answer = "没有检索到相关资料。"
            print(f"助手：{answer}\n")
            last_query_id = record_interaction(
                session_id=session_id,
                query=query,
                route="document",
                answer=answer,
                latency_ms=(time.perf_counter() - total_t0) * 1000,
                search_query=search_query,
                parsed_query=None,
                food_result=None,
                doc_hits=[],
            )
            continue

        context = format_context(hits)

        # 4. 组装工作记忆
        recent.append({"role": "user", "content": query})
        working = rebuild_messages(RAG_SYSTEM_PROMPT, summary, recent)

        if working[-1]["role"] == "user":
            working[-1] = {
                "role": "user",
                "content": f"参考资料：\n{context}\n\n问题：{query}",
            }

        prompt_chars = sum(len(m.get("content", "")) for m in working)
        _debug(f"[信息] 送入模型 {len(working)} 条消息，共 {prompt_chars} 字符")

        model_t0 = time.perf_counter()
        answer = call_model(working)
        _debug(f"[耗时] 回答生成 {time.perf_counter() - model_t0:.2f}s，回答 {len(answer)} 字")
        print(f"助手：{answer}")

        if DEBUG:
            print(f"  [来源] {format_sources_full(hits)}\n")
        else:
            print(f"  [来源] {format_sources_short(hits)}\n")

        recent.append({"role": "assistant", "content": answer})

        summary_t0 = time.perf_counter()
        recent, summary = maybe_summarize(recent, summary)
        _debug(f"[耗时] 记忆压缩 {time.perf_counter() - summary_t0:.2f}s")
        elapsed = time.perf_counter() - total_t0
        _debug(f"[耗时] 本轮合计 {elapsed:.2f}s\n")

        last_query_id = record_interaction(
            session_id=session_id,
            query=query,
            route="document",
            answer=answer,
            latency_ms=elapsed * 1000,
            search_query=search_query,
            parsed_query=None,
            food_result=None,
            doc_hits=hits,
        )


if __name__ == "__main__":
    try:
        main()
    except (KeyboardInterrupt, EOFError):
        print("\n已退出。")