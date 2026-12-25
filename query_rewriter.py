from llm_client import call_model
from prompts import build_rewrite_prompt


def rewrite_query(recent, current_query):
    """用最近一轮问答作上下文，生成一个自包含的检索用问题"""
    if len(recent) < 2:
        return current_query

    last_user = recent[-2]["content"]
    last_assistant = recent[-1]["content"]

    try:
        text = call_model([
            {"role": "system", "content": "你是一个查询改写器，只输出改写后的问题。"},
            {"role": "user", "content": build_rewrite_prompt(last_user, last_assistant, current_query)},
        ]).strip()
        text = text.strip('"').strip("'").strip()
        return text if text else current_query
    except Exception as e:
        print(f"[改写失败，使用原问题] {e}")
        return current_query