import chromadb

client = chromadb.PersistentClient(path="./chroma_db")
col = client.get_collection("diet_kb_mixed")
data = col.get()
docs = data["documents"]
metas = data["metadatas"]

for tag in ["guide_06", "guide_07"]:
    print(f"\n=== {tag} ===")
    for doc, meta in zip(docs, metas):
        if tag in meta["source"]:
            print(f"[{meta['source']}] len={len(doc)}")
            print(doc[:100])
            print("-" * 40)


#临时