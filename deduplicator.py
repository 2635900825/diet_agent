import re


def split_sentences(text):
    """按中文标点和换行切句，返回句子列表"""
    return [s.strip() for s in re.split(r"[。！？\n]", text) if s.strip()]


def jaccard_similarity(text1, text2):
    """句子集合的 Jaccard 相似度"""
    s1 = set(split_sentences(text1))
    s2 = set(split_sentences(text2))
    if not s1 or not s2:
        return 0.0
    return len(s1 & s2) / len(s1 | s2)


def is_duplicate(text, existing_texts, threshold=0.7):
    """text 与 existing_texts 中任意一篇相似度 >= threshold 就判为重复"""
    for ex in existing_texts:
        if jaccard_similarity(text, ex) >= threshold:
            return True
    return False