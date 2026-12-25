import re

# 高置信度整行噪音：匹配即删除
NOISE_PATTERNS = [
    r"^网站地图$",
    r"^联系我们\s*\|",
    r"^主办(单位)?[：:]",
    r"^地址[：:].*电话",
    r"^Copyright",
    r"^本网站由.*版权所有",
    r"^增值电信业务经营许可证",
    r"^关于(腾讯|中工网)\s*\|",
    r"^腾讯公司\s*版权所有",
    r"^跟贴\s*\d*$",
    r"^评论（\d+）$",
    r"^已经到底了$",
    r"^关注$",
    r"^头像$",
    r"^发表$",
    r"^分享$",
    r"^\d{1,2}日$",
    r"^首页疾病预防",
    r"^网易首页\s*>",
    r"^北方网首页$",
    r"^新闻$",
    r"^民生$",
    r"^【发布日期：.*】【关闭】$",
    r"^日期[：:].*来源[：:]",
    r"^来源[：:]",
    r"^来源[：:]\s*\S+\d{4}-\d{2}-\d{2}",
    r"【字体[：:]\s*大\s*中\s*小】",
    r"^法治日报记者\s",
    r"^记者\s+\S+$",
    r"桂公网安备|蜀ICP备|桂ICP备|津ICP备|政府网站标识码",
    r"^logo$",
    r"^听全文$",
    r"^字号$",
    r"^\d{4}-\d{2}-\d{2}\s+\d{2}:\d{2}.*来源[：:]\s*$",
    r"^点击右上角",
    r"^朋友圈$",
    r"^请使用浏览器分享功能",
]


def is_noise_line(line: str) -> bool:
    for pat in NOISE_PATTERNS:
        if re.search(pat, line):
            return True
    return False


def clean_article(text: str, max_head_scan: int = 5):
    lines = [l.strip() for l in text.splitlines() if l.strip()]

    removed = []
    kept = []
    for l in lines:
        if is_noise_line(l):
            removed.append(l)
        else:
            kept.append(l)

    # 首尾各最多截掉 3 行“明显不是正文”的短行
  #  while kept and len(kept[0]) < 12 and len(kept) > 1:
  #      removed.append(kept.pop(0))
   # while kept and len(kept[-1]) < 12 and len(kept) > 1:
  #     removed.append(kept.pop())

    # 行合并：把连续短行拼成段落，遇到以句号/问号/感叹号结尾的行就断开
    merged = []
    buffer = ""
    for l in kept:
        buffer += l
        if l.endswith(("。", "！", "？", "”", "」")):
            merged.append(buffer)
            buffer = ""
        elif len(buffer) > 200:
            merged.append(buffer)
            buffer = ""
    if buffer:
        merged.append(buffer)

    return "\n".join(merged), removed
    return "\n".join(kept), removed


if __name__ == "__main__":
    import os

    DIR = "articles_dirty"
    for fn in sorted(os.listdir(DIR)):
        if not fn.endswith(".txt"):
            continue
        with open(os.path.join(DIR, fn), "r", encoding="utf-8") as f:
            raw = f.read()

        cleaned, removed = clean_article(raw)
        print(f"\n{'=' * 50}")
        print(f"{fn}")
        print(f"  清洗前 {len(raw)} 字 → 清洗后 {len(cleaned)} 字  （删除 {len(removed)} 行）")
        print(f"  删除样例：")
        for r in removed[:3]:
            print(f"    - {r[:60]}")
        print(f"  清洗后开头：{cleaned[:60]}")