"""Add deterministic `published` metadata to existing diet_kb_mixed chunks.

Usage:
  python enrich_document_dates.py           # preview only
  python enrich_document_dates.py --apply   # update Chroma metadata

No embeddings are recomputed. Unknown dates are stored as "" (Chroma rejects None).
"""
import argparse
from collections import defaultdict

import chromadb

from config import CHROMA_PATH
from doc_dates import infer_published


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--apply", action="store_true")
    args = ap.parse_args()

    collection = chromadb.PersistentClient(path=CHROMA_PATH).get_collection("diet_kb_mixed")
    data = collection.get(include=["metadatas", "documents"])
    ids, docs, metas = data["ids"], data["documents"], data["metadatas"]

    grouped = defaultdict(list)
    for doc, meta in zip(docs, metas):
        grouped[meta.get("source", "")].append((doc, meta))

    source_info = {}
    for src, items in grouped.items():
        url = next((m.get("url", "") for _, m in items if m.get("url")), "")
        text = "\n".join(doc for doc, _ in items)
        iso, origin = infer_published(url, text)
        source_info[src] = (iso, origin)

    known = sum(1 for d, _ in source_info.values() if d)
    print(f"sources={len(source_info)} known={known} unknown={len(source_info)-known}")
    for src, (d, origin) in sorted(source_info.items()):
        print(f"{src[:45]:<45} {d or 'UNKNOWN':10} {origin}")

    if not args.apply:
        print("\npreview only; pass --apply to write metadata")
        return

    new_metas = []
    for meta in metas:
        d, origin = source_info.get(meta.get("source", ""), ("", "unknown"))
        m = dict(meta)
        m["published"] = d
        m["published_source"] = origin
        new_metas.append(m)
    collection.update(ids=ids, metadatas=new_metas)
    got = collection.get(include=["metadatas"])["metadatas"]
    n_date = sum(1 for m in got if m.get("published"))
    print(f"\nupdated {len(ids)} chunks; published non-empty={n_date}")


if __name__ == "__main__":
    main()