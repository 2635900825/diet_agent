import feedparser

RSS_SOURCES = [
    # 把验证可用的 RSS 地址填进来
]

def discover(rss_url, limit=10):
    """读一个 RSS 源，返回最近 limit 条文章的 (title, link, published)"""
    feed = feedparser.parse(rss_url)
    if feed.bozo and not feed.entries:
        raise ValueError(f"解析失败或源不可用: {feed.bozo_exception}")

    entries = []
    for e in feed.entries[:limit]:
        entries.append({
            "title": e.get("title", ""),
            "link": e.get("link", ""),
            "published": e.get("published", "")[:10],
        })
    return entries


if __name__ == "__main__":
    for url in RSS_SOURCES:
        print(f"\n{'=' * 50}\n{url}")
        try:
            for e in discover(url):
                print(f"  {e['published']:12s} | {e['title'][:60]}")
                print(f"    {e['link']}")
        except Exception as ex:
            print(f"  [失败] {ex}")