import csv
import math
import chromadb
from config import CHROMA_PATH
from embedder import get_embeddings

CSV_PATH = "food_composition_full.csv"
FOOD_COLLECTION = "food_calorie_kb"


def parse_num(v):
    """把 CSV 中的数值字段清洗为有限 float 或 None"""
    if v is None:
        return None
    v = v.strip()
    if v in ("", "—", "Tr", "tr"):
        return None
    try:
        num = float(v)
        return num if math.isfinite(num) else None
    except ValueError:
        return None


client = chromadb.PersistentClient(path=CHROMA_PATH)
try:
    client.delete_collection(FOOD_COLLECTION)
except Exception:
    pass
collection = client.create_collection(FOOD_COLLECTION)

docs, ids, metas = [], [], []

with open(CSV_PATH, "r", encoding="utf-8-sig") as f:
    reader = csv.DictReader(f)
    for i, row in enumerate(reader):
        name = row.get("foodName", "").strip()
        if not name:
            continue

        kcal = parse_num(row.get("energyKCal"))
        protein = parse_num(row.get("protein"))
        fat = parse_num(row.get("fat"))
        carb = parse_num(row.get("CHO"))

        # document：给嵌入模型看的可读描述
        desc = f"{name}：每100克热量{kcal if kcal is not None else '未知'}千卡"
        if protein is not None:
            desc += f"，蛋白质{protein}克"
        if fat is not None:
            desc += f"，脂肪{fat}克"
        if carb is not None:
            desc += f"，碳水化合物{carb}克"
        desc += "。"

        # metadata：只放非 None 的数值字段（Chroma 不接受 None）
        meta = {
            "food_name": name,
            "category": row.get("category", "") or "",
            "source_type": "food_db",
        }
        if kcal is not None:
            meta["energy_kcal_per_100g"] = kcal
        if protein is not None:
            meta["protein_g_per_100g"] = protein
        if fat is not None:
            meta["fat_g_per_100g"] = fat
        if carb is not None:
            meta["carb_g_per_100g"] = carb

        metas.append(meta)
        docs.append(desc)
        ids.append(f"food_{i}")

print(f"共读取 {len(docs)} 条食物记录，开始生成向量...")
vectors = get_embeddings(docs)
collection.add(documents=docs, embeddings=vectors, ids=ids, metadatas=metas)
print(f"已写入 {FOOD_COLLECTION}，共 {collection.count()} 条。")