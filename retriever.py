import chromadb

from bm25_index import BM25Index
from config import CHROMA_PATH
from embedder import get_embedding

COLLECTION_NAME = "diet_kb_mixed"
FETCH_MULTIPLIER = 3                      # legacy vector-only mode
TYPE_BONUS = {"guide": 0.25, "news": 0.05, "wechat": 0.0}

# Hybrid scoring weights. Both signals are min-max normalized over the corpus.
VECTOR_WEIGHT = 0.60
BM25_WEIGHT = 0.40

client = chromadb.PersistentClient(path=CHROMA_PATH)
collection = client.get_or_create_collection(COLLECTION_NAME)

food_collection = client.get_or_create_collection("food_calorie_kb")

_bm25_state = None


def _get_bm25_state():
    """Build the in-memory BM25 index from the current Chroma documents."""
    global _bm25_state
    if _bm25_state is None:
        data = collection.get(include=["documents", "metadatas"])
        ids = data["ids"]
        docs = data["documents"]
        metas = data["metadatas"]
        _bm25_state = {
            "ids": ids,
            "docs": docs,
            "metas": metas,
            "index": BM25Index(ids, docs),
        }
    return _bm25_state


def invalidate_bm25_cache():
    """Call after rebuilding the Chroma collection in the same Python process."""
    global _bm25_state
    _bm25_state = None


def food_retrieve(query, n_results=5):
    """检索食物成分集合，返回 [(document, metadata), ...]"""
    q_vec = get_embedding(query)
    results = food_collection.query(
        query_embeddings=[q_vec],
        n_results=n_results,
    )
    return list(zip(results["documents"][0], results["metadatas"][0]))


def _retrieve_vector_only(query, n_results):
    """Original dense-only scoring, kept for ablation comparison."""
    q_vec = get_embedding(query)
    fetch_n = n_results * FETCH_MULTIPLIER
    results = collection.query(
        query_embeddings=[q_vec],
        n_results=fetch_n,
    )
    docs = results["documents"][0]
    metas = results["metadatas"][0]
    distances = results["distances"][0]

    min_d, max_d = min(distances), max(distances)
    if max_d > min_d:
        sims = [(max_d - d) / (max_d - min_d) for d in distances]
    else:
        sims = [1.0] * len(distances)

    scored = []
    for doc, meta, sim in zip(docs, metas, sims):
        bonus = TYPE_BONUS.get(meta.get("source_type", ""), 0.0)
        scored.append((sim + bonus, doc, meta))

    scored.sort(key=lambda x: x[0], reverse=True)
    return [(doc, meta) for _, doc, meta in scored[:n_results]]


def _retrieve_bm25_only(query, n_results):
    state = _get_bm25_state()
    scores = state["index"].scores(query)
    order = sorted(range(len(scores)), key=lambda i: float(scores[i]), reverse=True)
    return [(state["docs"][i], state["metas"][i]) for i in order[:n_results]]


def _retrieve_hybrid(query, n_results):
    """Dense cosine-ish similarity + BM25 lexical score, then source-type bonus."""
    total = collection.count()
    if total == 0:
        return []

    q_vec = get_embedding(query)
    results = collection.query(
        query_embeddings=[q_vec],
        n_results=total,
        include=["documents", "metadatas", "distances"],
    )
    ids = results["ids"][0]
    docs = results["documents"][0]
    metas = results["metadatas"][0]
    distances = results["distances"][0]

    # Dense signal: normalize all retrieved distances to [0, 1], larger = closer.
    min_d, max_d = min(distances), max(distances)
    if max_d > min_d:
        dense_sims = [(max_d - d) / (max_d - min_d) for d in distances]
    else:
        dense_sims = [1.0] * len(distances)

    # BM25 signal: align scores to the ids returned by Chroma, then normalize.
    state = _get_bm25_state()
    bm25_scores_all = state["index"].scores(query)
    pos = {doc_id: i for i, doc_id in enumerate(state["ids"])}
    bm25_scores = [float(bm25_scores_all[pos[doc_id]]) for doc_id in ids]
    min_b, max_b = min(bm25_scores), max(bm25_scores)
    if max_b > min_b:
        bm25_norm = [(s - min_b) / (max_b - min_b) for s in bm25_scores]
    else:
        bm25_norm = [0.0] * len(bm25_scores)

    scored = []
    for doc, meta, sim, bn in zip(docs, metas, dense_sims, bm25_norm):
        bonus = TYPE_BONUS.get(meta.get("source_type", ""), 0.0)
        score = VECTOR_WEIGHT * sim + BM25_WEIGHT * bn + bonus
        scored.append((score, doc, meta))

    scored.sort(key=lambda x: x[0], reverse=True)
    return [(doc, meta) for _, doc, meta in scored[:n_results]]


def retrieve(query, n_results=3, mode="hybrid"):
    """Retrieve knowledge chunks.

    mode:
      - "hybrid" (default): dense vector similarity + BM25 lexical score
      - "vector": old dense-only implementation, for ablation
      - "bm25": lexical-only, for ablation
    """
    if mode == "vector":
        return _retrieve_vector_only(query, n_results)
    if mode == "bm25":
        return _retrieve_bm25_only(query, n_results)
    if mode == "hybrid":
        return _retrieve_hybrid(query, n_results)
    raise ValueError(f"unknown retrieval mode: {mode}")