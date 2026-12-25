import chromadb
from config import CHROMA_PATH

client = chromadb.PersistentClient(path=CHROMA_PATH)
col = client.get_or_create_collection("diet_kb_mixed")

data = col.get()
docs = data["documents"]
metas = data["metadatas"]

keywords = ["28", "BMI", "肥胖"]

print(f"集合共 {len(docs)} 块\n")
for i, (doc, meta) in enumerate(zip(docs, metas)):
    if "28" in doc and ("BMI" in doc or "肥胖" in doc):
        print(f"[命中 {i}] 来源：{meta.get('source')}")
        print(f"  {doc[:300]}")
        print("-" * 50)

print("\n=== 只含 BMI 的块 ===")
for i, (doc, meta) in enumerate(zip(docs, metas)):
    if "BMI" in doc:
        has28 = "28" in doc
        print(f"[{i}] {meta.get('source')} | 含'28'：{has28} | {doc[:80]}")
