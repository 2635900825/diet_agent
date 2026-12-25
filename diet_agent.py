import time

from llm_client import call_model
from retriever import retrieve
from memory import maybe_summarize, rebuild_messages
from query_rewriter import rewrite_query
from prompts import RAG_SYSTEM_PROMPT
from food_tool import answer_food_query
from query_parser import parse_food_query
from interaction_logger import (
    FEEDBACK_CODES,
    LOG_INTERACTIONS,
    log_path,
    new_session_id,
    record_feedback,
    record_interaction,
)
from config import DEBUG
from ollama_check import check_ollama_ready
from meal_store import (
    add_records_from_result,
    format_records,
    summarize_meals,
    undo_last_batch,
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


def main():
    summary = ""
    recent = []
    session_id = new_session_id()
    last_query_id = None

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

    while True:
        query = input("你：").strip()
        low = query.lower()
        if low in ("exit", "q"):
            break
        if not query:
            continue

        if low in ("/help", "help"):
            print("命令：exit 退出；/meals [today|yesterday|all] 查看餐次记录；/undo 撤销最近一条记录；")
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

        # 1. 直接含热量触发词的问题不做改写（省一次模型调用）
        direct_food_query = any(w in query for w in FOOD_TRIGGER_WORDS)
        if direct_food_query:
            search_query = query
            _debug("[耗时] 改写 0.00s（热量问题，跳过改写）")
        else:
            rewrite_t0 = time.perf_counter()
            search_query = rewrite_query(recent, query)
            _debug(f"[耗时] 改写 {time.perf_counter() - rewrite_t0:.2f}s")
            if search_query != query:
                _debug(f"[检索改写] {query} → {search_query}")

        is_food_query = any(w in search_query for w in FOOD_TRIGGER_WORDS)

        # 2. 食物热量问题：查找 -> Python 计算 -> 模板化回答，不交给 LLM 算数
        if is_food_query:
            calc_t0 = time.perf_counter()
            parse_t0 = time.perf_counter()
            parsed_query = parse_food_query(search_query)
            _debug(f"[耗时] 语义解析 {time.perf_counter() - parse_t0:.2f}s")
            saved_records = []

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
                            saved_records = add_records_from_result(record_query, record_result)

            _debug(f"[耗时] 语义解析+食物查找与计算 {time.perf_counter() - calc_t0:.2f}s")

            answer = result["text"]
            if saved_records:
                saved_names = "、".join(f"{r['input']} {r.get('amount_text', '')}".strip() for r in saved_records)
                answer += f"\n[已记录] {len(saved_records)} 项：{saved_names}（输入 /meals 查看今日合计，/undo 可撤销）"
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

        context = "\n\n".join(
            f"[来源：{meta['source']}]\n{doc}" for doc, meta in hits
        )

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

        sources = sorted(set(meta["source"] for _, meta in hits))
        print(f"  [来源] {' | '.join(sources)}\n")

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