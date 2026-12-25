import json
import os
import sys
import requests
from courlan import filter_links
from ingest_tracker import load_ingested_urls

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                  "AppleWebKit/537.36 (KHTML, like Gecko) "
                  "Chrome/120.0.0.0 Safari/537.36",
    "Accept-Language": "zh-CN,zh;q=0.9",
}

KEYWORDS = ["体重管理", "肥胖", "减肥", "食养", "超重"]  # 仅用于标题过滤，可置空


def fetch_html(url):
    """抓取页面 HTML，失败返回 None"""
    try:
        resp = requests.get(url, headers=HEADERS, timeout=15)
        resp.raise_for_status()
        resp.encoding = resp.apparent_encoding
        return resp.text
    except requests.exceptions.RequestException as e:
        print(f"[抓取失败] {url} → {e}")
        return None


def discover_from_url(url):
    """从一个 URL 发现内容链接。
    如果页面本身是文章页（content_links 为空），返回 [url]。
    如果页面是列表页，返回 courlan 提取的内容链接。
    """
    html = fetch_html(url)
    if not html:
        return []

    content_links, nav_links = filter_links(html, url, with_nav=False)
    # with_nav=False：只取内容链接，不取导航/分页

    if not content_links:
        # 页面本身可能就是文章页，直接返回
        return [{"url": url, "title": "", "source": url}]

    results = []
    for link in content_links:
        results.append({"url": link, "title": "", "source": url})
    return results


def discover_from_file(file_path):
    """从本地文件读取 URL 列表。
    支持 .txt（每行一个 URL）或 .json（数组，元素为 URL 或 {"url": ...}）。
    """
    with open(file_path, "r", encoding="utf-8") as f:
        raw = f.read().strip()

    if not raw:
        return []

    # 尝试 JSON
    if raw.startswith("["):
        data = json.loads(raw)
        urls = []
        for item in data:
            if isinstance(item, str):
                urls.append(item)
            elif isinstance(item, dict) and "url" in item:
                urls.append(item["url"])
        return [{"url": u, "title": "", "source": file_path} for u in urls]

    # 否则按行读
    urls = [line.strip() for line in raw.splitlines() if line.strip()]
    return [{"url": u, "title": "", "source": file_path} for u in urls]


def discover_from_chroma():
    """从 Chroma 的 metadata 中提取所有唯一的 URL。
    用于反向检查或重新抓取。
    """
    import chromadb
    from config import CHROMA_PATH, COLLECTION_NAME

    client = chromadb.PersistentClient(path=CHROMA_PATH)
    col = client.get_collection(COLLECTION_NAME)
    metas = col.get()["metadatas"]
    urls = sorted(set(m.get("url", "") for m in metas if m.get("url")))
    return [{"url": u, "title": "", "source": "chroma"} for u in urls]


def main():
    # 命令行参数：
    # python discover_unified.py url1 url2 ...          → URL 源
    # python discover_unified.py --file urls.txt        → 文件源
    # python discover_unified.py --chroma               → 数据库源
    args = sys.argv[1:]

    if not args:
        print("用法：")
        print("  python discover_unified.py <url1> <url2> ...")
        print("  python discover_unified.py --file urls.txt")
        print("  python discover_unified.py --chroma")
        return

    candidates = []
    ingested = load_ingested_urls()

    if args[0] == "--chroma":
        candidates = discover_from_chroma()
        print(f"从 Chroma 提取 {len(candidates)} 条 URL")

    elif args[0] == "--file" and len(args) > 1:
        candidates = discover_from_file(args[1])
        print(f"从文件 {args[1]} 读取 {len(candidates)} 条 URL")

    else:
        # URL 源
        for url in args:
            print(f"\n[发现] {url}")
            found = discover_from_url(url)
            new = [c for c in found if c["url"] not in ingested]
            print(f"  提取 {len(found)} 条内容链接，其中 {len(new)} 条未入库")
            candidates.extend(new)

    # 去重
    seen = set()
    unique = []
    for c in candidates:
        if c["url"] not in seen:
            seen.add(c["url"])
            unique.append(c)

    with open("candidates.json", "w", encoding="utf-8") as f:
        json.dump(unique, f, ensure_ascii=False, indent=2)
    print(f"\n共 {len(unique)} 条新候选，已写入 candidates.json")


if __name__ == "__main__":
    main()