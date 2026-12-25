import chromadb
from config import CHROMA_PATH
from embedder import get_embedding

client = chromadb.PersistentClient(path=CHROMA_PATH)

QUERIES = [
    "我国成年人 BMI 达到多少算肥胖？",
    "网传“7天暴瘦10斤”靠谱吗？",
    "减肥产品怎么选？",
]

def show(collection_name, query, n=3):
    col = client.get_or_create_collection(collection_name)
    q_vec = get_embedding(query)
    res = col.query(query_embeddings=[q_vec], n_results=n)
    docs = res["documents"][0]
    metas = res["metadatas"][0]
    print(f"\n  [{collection_name}]")
    for i, (doc, meta) in enumerate(zip(docs, metas), 1):
        src = meta.get("source", "?")
        stype = meta.get("source_type", "?")
        print(f"   {i}. ({stype}) {src}")
        print(f"      {doc[:100]}...")


for q in QUERIES:
    print(f"\n{'=' * 60}")
    print(f"问题：{q}")
    show("diet_kb", q)
    show("diet_kb_mixed", q)