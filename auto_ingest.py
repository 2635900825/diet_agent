import json
from collections import Counter
from fetcher import fetch_article
from cleaner import clean_article
from deduplicator import is_duplicate
from quality_gate import quality_gate

MIN_LEN = 500
DEFAULT_SOURCE_TYPE = "guide"

BAD_TITLE_WORDS = [
    "大会", "会议", "论坛", "承办", "举办", "参加", "召开",
    "成功举办", "研讨会", "培训班", "工作会", "座谈会",
    "发布会", "通气会", "解读会", "报告会", "访谈",
    "当前位置", "专题专栏", "医疗机构", "卫生部", "首页",
]


def extract_title(cleaned, meta):
    for line in cleaned.split("\n"):
        line = line.strip()
        if not line:
            continue
        if line.startswith(("发布日期", "更新时间", "来源", "作者", "信息来源")):
            continue
        return line[:30]
    return meta.get("title", "")[:30] if meta else ""


with open("candidates.json", "r", encoding="utf-8") as f:
    candidates = json.load(f)

passed = []
rejected = []
seen_texts = []

for i, c in enumerate(candidates):
    url = c["url"]
    source_type = c.get("source_type", DEFAULT_SOURCE_TYPE)

    try:
        raw, meta = fetch_article(url)
    except Exception as e:
        rejected.append((url, f"抓取异常: {e}"))
        continue

    if not raw:
        rejected.append((url, "抓取失败"))
        continue

    cleaned, _ = clean_article(raw)
    if len(cleaned) < MIN_LEN:
        rejected.append((url, f"过短 ({len(cleaned)} 字)"))
        continue

    title = extract_title(cleaned, meta)

    if any(w in title for w in BAD_TITLE_WORDS):
        rejected.append((url, f"标题为会议/活动新闻：{title}"))
        continue

        # ↓↓↓ 导航符号 / 过短标题过滤 ↓↓↓
    if ">" in title or "-----" in title or "|-" in title:
        rejected.append((url, f"标题含导航符号：{title}"))
        continue
    if len(title) < 6:
        rejected.append((url, f"标题过短：{title}"))
        continue

    english_chars = sum(1 for ch in title if ch.isascii() and ch.isalpha())
    if title and english_chars / len(title) > 0.5:
        rejected.append((url, f"标题以英文为主：{title}"))
        continue

    ok, reason = quality_gate(cleaned, source_type)
    if not ok:
        rejected.append((url, reason))
        continue

    if is_duplicate(cleaned, seen_texts):
        rejected.append((url, "与已通过内容重复"))
        continue

    seen_texts.append(cleaned)
    passed.append({
        "url": url,
        "source_type": source_type,
        "source_name": f"{source_type}_{i:03d}_{title}",
    })

print(f"\n{'=' * 50}")
print(f"候选 {len(candidates)} 条 → 通过 {len(passed)}，拒绝 {len(rejected)}")
print(f"\n通过样例（前 15）：")
for p in passed[:15]:
    print(f"  {p['source_name'][:80]}")
print(f"\n拒绝原因分布：")
reasons = Counter(r.split("(")[0].split("：")[0].strip() for _, r in rejected)
for reason, cnt in reasons.most_common():
    print(f"  {reason}: {cnt}")

with open("selected_urls.json", "w", encoding="utf-8") as f:
    json.dump(passed, f, ensure_ascii=False, indent=2)
print(f"\n已写入 selected_urls.json（{len(passed)} 条）")