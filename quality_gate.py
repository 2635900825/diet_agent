TRUSTED_TYPES = {"guide", "news", "wechat"}

AUTHORITY_WORDS = [
    "依据", "标准", "指南", "规范", "卫健委", "疾控", "国家卫健委",
    "研究", "显示", "指出", "调查", "记者", "报告", "数据",
]


def quality_gate(text, source_type):
    """返回 (是否放行, 原因)"""
    if source_type == "softad":
        return False, "source_type=softad，直接拒绝"

    if source_type in TRUSTED_TYPES:
        return True, f"source_type={source_type} 可信"

    authority_hits = sum(text.count(w) for w in AUTHORITY_WORDS)
    density = authority_hits / max(len(text), 1) * 1000
    if density < 2:
        return False, f"权威引用密度过低 ({density:.1f}/千字)"
    return True, f"权威引用密度 {density:.1f}/千字"