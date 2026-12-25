import re

def split_text(text, chunk_size=400, overlap=60):
    """按中文标点切成约 300-500 字的块，相邻块有重叠"""
    # 按句号、问号、感叹号、换行切句
    sentences = re.split(r"(?<=[。！？\n])", text)
    sentences = [s.strip() for s in sentences if s.strip()]

    chunks = []
    current = ""
    for sent in sentences:
        if len(current) + len(sent) <= chunk_size:
            current += sent
        else:
            if current:
                chunks.append(current)
            # 重叠：把上一块末尾的一部分带到下一块开头
            current = current[-overlap:] + sent if current else sent

    if current:
        chunks.append(current)
    return chunks