import os
import json
import chromadb
from config import CHROMA_PATH
from chunker import split_text
from embedder import get_embeddings
from cleaner import clean_article
from fetcher import fetch_article
from deduplicator import is_duplicate
from quality_gate import quality_gate
from ingest_tracker import load_ingested, add_ingested
from doc_dates import infer_published

ARTICLES_DIR = "articles_dirty"
COLLECTION_NAME = "diet_kb_mixed"
MIN_CHUNK_LEN = 30

# 手动 URL（保持不动，不参与自动发现追踪）
MANUAL_URLS = [
    {"url": "https://m.gmw.cn/2026-10/20/content_1304577211.htm#1",
     "source_type": "news", "source_name": "news_05_光明网_暴瘦辟谣"},
    {"url": "https://health.cnr.cn/jkgdxw/20260607/t20260607_527651511.shtml",
     "source_type": "news", "source_name": "news_06_央广网_减肥针风险"},
    {"url": "https://jiankang.gmw.cn/2026-01/13/content_38533500.htm",
     "source_type": "news", "source_name": "news_07_光明网_中老年BMI"},
    {"url": "https://jumiaco.com/blogs/新聞/6-4g膳食纖維-jumia系列之最-一杯抗餓成個下晝",
     "source_type": "softad", "source_name": "softad_01_JUMIA_香蕉可可"},
    {"url": "https://jumiaco.com/en/blogs/新聞/好菌之選-10億益生菌-飲住奶昔-腸道輕鬆無負擔",
     "source_type": "softad", "source_name": "softad_02_JUMIA_草莓益生菌"},
]

# ===== 加载自动发现的 URL：已入库的历史 + 本次新审核通过的 =====
ingested = load_ingested()
print(f"从 ingested_urls.json 加载 {len(ingested)} 条已入库的自动发现 URL")

if os.path.exists("selected_urls.json"):
    with open("selected_urls.json", "r", encoding="utf-8") as f:
        newly_selected = json.load(f)
    print(f"从 selected_urls.json 加载 {len(newly_selected)} 条新审核通过的 URL")
else:
    newly_selected = []

seen_urls = set()
merged_auto = []
for entry in ingested + newly_selected:
    if entry["url"] not in seen_urls:
        merged_auto.append(entry)
        seen_urls.add(entry["url"])

URL_LIST = MANUAL_URLS + merged_auto
print(f"最终 URL 总数：{len(URL_LIST)}（手动 {len(MANUAL_URLS)} + 自动 {len(merged_auto)}）")


def parse_source_type(filename):
    return filename.split("_")[0].lower()


def add_chunks(chunks, source_name, source_type, url, idx_prefix, published=""):
    kept = [c for c in chunks if len(c.strip()) >= MIN_CHUNK_LEN]
    for j, chunk in enumerate(kept):
        all_chunks.append(chunk)
        all_ids.append(f"{idx_prefix}_{j}")
        all_metadatas.append({
            "source": source_name,
            "source_type": source_type,
            "url": url,
            "published": published or "",
        })
    return kept


def process_article(cleaned, source_name, source_type, url, idx_prefix, published=""):
    """质量门 → 去重 → 切块 → 追加。返回保留块数，0 表示被拒。"""
    ok, reason = quality_gate(cleaned, source_type)
    if not ok:
        print(f"[跳过-质量门] {source_name}: {reason}")
        return 0

    if is_duplicate(cleaned, seen_texts):
        print(f"[跳过-重复] {source_name} 与已入库文章高度相似")
        return 0
    seen_texts.append(cleaned)

    chunks = split_text(cleaned)
    kept = add_chunks(chunks, source_name, source_type, url, idx_prefix, published=published)
    print(f"{source_name}: 清洗 {len(cleaned)} 字，切 {len(chunks)} 块，保留 {len(kept)} 块")
    return len(kept)


# ===== 建库 =====
client = chromadb.PersistentClient(path=CHROMA_PATH)
try:
    client.delete_collection(COLLECTION_NAME)
    print(f"已删除旧集合 {COLLECTION_NAME}")
except Exception:
    pass
collection = client.create_collection(COLLECTION_NAME)

all_chunks, all_ids, all_metadatas = [], [], []
seen_texts = []

# 源 1：手工 TXT
for filename in sorted(os.listdir(ARTICLES_DIR)):
    if not filename.endswith(".txt"):
        continue
    with open(os.path.join(ARTICLES_DIR, filename), "r", encoding="utf-8") as f:
        raw = f.read()
    cleaned, _ = clean_article(raw)
    source_name = filename.replace(".txt", "")
    source_type = parse_source_type(filename)
    published, _ = infer_published("", raw)
    process_article(cleaned, source_name, source_type, "", filename, published=published)

# 源 2：URL 抓取（手动 + 自动）
successful_auto_urls = set()
for idx, item in enumerate(URL_LIST):
    raw, fetched_meta = fetch_article(item["url"])
    if raw is None:
        print(f"[跳过] {item['source_name']} 抓取失败")
        continue
    cleaned, _ = clean_article(raw)
    published, _ = infer_published(
        item["url"], raw, fetched_meta.get("date") if fetched_meta else None
    )
    kept_count = process_article(
        cleaned, item["source_name"], item["source_type"], item["url"], f"url{idx}",
        published=published,
    )
    if kept_count > 0:
        successful_auto_urls.add(item["url"])

print(f"\n共 {len(all_chunks)} 块，开始生成向量...")
vectors = get_embeddings(all_chunks)
collection.add(
    documents=all_chunks,
    embeddings=vectors,
    ids=all_ids,
    metadatas=all_metadatas,
)
print(f"已写入 Chroma，集合 {COLLECTION_NAME} 共 {collection.count()} 条。")

# ===== 记录本次新审核通过的 URL 到 ingested_urls.json =====
if newly_selected:
    to_record = [e for e in newly_selected if e["url"] in successful_auto_urls]
    if to_record:
        added = add_ingested(to_record)
        print(f"已更新 ingested_urls.json：新增 {added} 条")