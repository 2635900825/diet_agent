import requests
import trafilatura

URL = "https://www.chinanutri.cn/yyjkzxpt/yyjkkpzx/jwjwx/202602/t20260214_315106.html"

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
}

resp = requests.get(URL, headers=HEADERS, timeout=15)
resp.encoding = resp.apparent_encoding
html = resp.text

# 1. trafilatura 正常提取
text1 = trafilatura.extract(html, include_tables=True, favor_recall=True)
print("trafilatura.extract 长度:", len(text1) if text1 else 0)
print("开头:", text1[:200] if text1 else "空")

# 2. html2txt 全部文本（不做正文判断）
text2 = trafilatura.html2txt(html)
print("\nhtml2txt 长度:", len(text2))
print("开头:", text2[:300])

# 3. 看页面里有没有常见的正文容器
import re
for cls in ["content", "article", "detail", "main", "text", "TRS_Editor"]:
    matches = re.findall(rf'class="[^"]*{cls}[^"]*"', html, re.IGNORECASE)
    if matches:
        print(f"\n包含 '{cls}' 的 class：{matches[:5]}")