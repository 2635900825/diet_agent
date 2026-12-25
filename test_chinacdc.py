import requests
import re
import time

BASE_URL = (
    "https://www.chinacdc.cn/was5/web/search"
    "?searchword=体重管理"
    "&channelid=232516"
    "&orderby=RELEVANCE"
    "&perpage=10"
    "&page={page}"
)

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
}

# 匹配 chinanutri.cn 下的文章链接（带日期和 .html）
ARTICLE_PATTERN = re.compile(
    r'https://www\.chinanutri\.cn/[^\s"<>]+/t\d{8}_\d+\.html'
)


def discover(page=1):
    url = BASE_URL.format(page=page)
    resp = requests.get(url, headers=HEADERS, timeout=15)
    resp.encoding = resp.apparent_encoding
    links = ARTICLE_PATTERN.findall(resp.text)
    # 去重并保持顺序
    seen = set()
    unique = []
    for l in links:
        if l not in seen:
            seen.add(l)
            unique.append(l)
    return unique


if __name__ == "__main__":
    for page in range(1, 4):  # 先翻 3 页
        links = discover(page)
        print(f"\n=== 第 {page} 页，找到 {len(links)} 条 ===")
        for l in links:
            print(f"  {l}")
        time.sleep(1)  # 避免请求过快