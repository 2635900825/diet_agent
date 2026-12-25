import requests
import trafilatura
from cleaner import clean_article

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                  "AppleWebKit/537.36 (KHTML, like Gecko) "
                  "Chrome/120.0.0.0 Safari/537.36",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
}


def fetch_article(url, timeout=15):
    """抓取并提取正文，返回 (text, metadata) 或 (None, None)"""
    try:
        resp = requests.get(url, headers=HEADERS, timeout=timeout)
        resp.raise_for_status()
        resp.encoding = resp.apparent_encoding
    except requests.exceptions.RequestException as e:
        print(f"[抓取失败] {url} → {e}")
        return None, None

    try:
        text = trafilatura.extract(
            resp.text,
            include_tables=True,
            include_comments=False,
            include_links=False,
            favor_recall=True,
        )
    except Exception as e:
        print(f"[提取失败] {url} → {e}")
        return None, None

    if not text or len(text.strip()) < 100:
        print(f"[内容过短，放弃] {url} → 提取到 {len(text) if text else 0} 字符")
        return None, None

    metadata = trafilatura.extract_metadata(resp.text)
    meta = {
        "title": metadata.title if metadata else None,
        "author": metadata.author if metadata else None,
        "date": metadata.date if metadata else None,
        "url": url,
    }
    return text.strip(), meta


if __name__ == "__main__":
    test_urls = [
        "https://www.chinanutri.cn/yyj/wxpt/201603/t20160323_127899.html",
        "https://www.chinanutri.cn/yyj/wxpt/201603/t20160315_126119.html",
    ]
    for u in test_urls:
        text, meta = fetch_article(u)
        print(f"\n{'=' * 50}")
        print(f"URL: {u}")
        if text:
            print(f"提取字符数: {len(text)}")
            print(f"开头: {text[:200]}")
            print(f"元数据: {meta}")

            # ↓↓↓ 新增：清洗验证 ↓↓↓
            cleaned, removed = clean_article(text)
            print(f"\n--- 清洗后（删除 {len(removed)} 行）---")
            print(f"长度: {len(text)} → {len(cleaned)}")
            print(f"清洗后开头: {cleaned[:120]}")
            if removed:
                print("删除样例:")
                for r in removed[:5]:
                    print(f"   - {r[:60]}")
            # ↑↑↑ 新增结束 ↑↑↑
        else:
            print("提取失败")
