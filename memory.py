from config import SUMMARY_THRESHOLD, KEEP_RECENT
from llm_client import call_model
from prompts import build_summary_prompt


def summarize_history(old_summary, messages_to_compress):
    """把早期对话压缩成摘要。失败时返回旧摘要，不中断主流程。"""
    conversation_text = "\n".join(
        f"{m['role']}：{m['content']}" for m in messages_to_compress
    )
    try:
        text = call_model([
            {"role": "system", "content": "你是一个严谨的摘要器，只输出摘要正文。"},
            {"role": "user", "content": build_summary_prompt(old_summary, conversation_text)},
        ]).strip()
        return text if text else old_summary
    except Exception as e:
        print(f"[摘要生成失败，保留旧摘要] {e}")
        return old_summary


def maybe_summarize(recent, summary):
    """recent 超阈值时，把早期部分压缩进 summary。返回 (新recent, 新summary)"""
    if len(recent) <= SUMMARY_THRESHOLD:
        return recent, summary

    # 切割点尽量落在"一轮对话"的边界上（user 开头）
    cut = len(recent) - KEEP_RECENT
    if cut % 2 != 0:
        cut += 1

    to_compress = recent[:cut]
    keep = recent[cut:]

    print("\n[记忆压缩中...]\n")
    new_summary = summarize_history(summary, to_compress)
    print(f"[压缩完成，摘要长度 {len(new_summary)} 字]\n")
    return keep, new_summary


def rebuild_messages(system_prompt, summary, recent):
    """组装本轮工作记忆：主 system + 摘要 system + 最近原文"""
    msgs = [{"role": "system", "content": system_prompt}]
    if summary:
        msgs.append({
            "role": "system",
            "content": f"以下是之前对话的摘要：\n{summary}",
        })
    msgs.extend(recent)
    return msgs