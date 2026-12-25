##判断页面能否被抓取
import requests
import re

URL = "https://www.chinacdc.cn/was5/web/search?channelid=232516&orderby=RELEVANCE&outlinepage=10&page=1&perpage=10"

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
}

resp = requests.get(URL, headers=HEADERS, timeout=15)
print("状态码:", resp.status_code)
print("内容长度:", len(resp.text))
print("Content-Type:", resp.headers.get("Content-Type"))

resp.encoding = resp.apparent_encoding
print("\n=== 前 600 字符 ===")
print(resp.text[:600])

# 提取所有 http(s) 链接
links = re.findall(r'href="(https?://[^"]+)"', resp.text)
print(f"\n=== 找到 {len(links)} 个链接 ===")

# 只看和 chinacdc / chinanutri 相关的
target = [l for l in links if "chinacdc" in l or "chinanutri" in l]
print(f"其中 chinacdc/chinanutri 相关：{len(target)} 个")
for l in target[:20]:
    print("  ", l)