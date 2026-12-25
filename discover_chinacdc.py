import requests
import re
import json
import time
from ingest_tracker import load_ingested_urls

KEYWORDS = ["体重管理", "肥胖", "减肥", "食养", "超重", "肥胖症诊疗指南", "成人肥胖食养指南"]
MAX_PAGES = 3

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
}

ARTICLE_PATTERN = re.compile(
    r'https://www\.chinanutri\.cn/[^\s"<>]+/t\d{8}_\d+\.html'
)


def search(keyword, page):
    url = (
        f"https://www.chinacdc.cn/was5/web/search?searchword={keyword}"
        f"&channelid=232516&orderby=RELEVANCE&perpage=10&page={page}"
    )
    resp = requests.get(url, headers=HEADERS, timeout=15)
    resp.encoding = resp.apparent_encoding
    return ARTICLE_PATTERN.findall(resp.text)


def main():
    ingested = load_ingested_urls()
    print(f"已入库 {len(ingested)} 条 URL，将在候选中跳过")

    seen = set()
    candidates = []
    for kw in KEYWORDS:
        for page in range(1, MAX_PAGES + 1):
            links = search(kw, page)
            new = [l for l in links if l not in seen and l not in ingested]
            if not new:
                break
            for l in new:
                seen.add(l)
                candidates.append({"url": l, "keyword": kw})
            print(f"[{kw}] 第 {page} 页新增 {len(new)} 条")
            time.sleep(1)

    with open("candidates.json", "w", encoding="utf-8") as f:
        json.dump(candidates, f, ensure_ascii=False, indent=2)


if __name__ == "__main__":
    main()