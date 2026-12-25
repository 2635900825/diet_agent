import logging
import re

import jieba
from rank_bm25 import BM25Okapi

jieba.setLogLevel(logging.ERROR)
_TOKEN_CHAR_RE = re.compile(r"[\u4e00-\u9fffA-Za-z0-9]")


def tokenize(text):
    """Chinese word segmentation for BM25; also keeps ASCII terms like BMI."""
    words = [w.strip().lower() for w in jieba.lcut(str(text)) if w.strip()]
    return [w for w in words if _TOKEN_CHAR_RE.search(w)]


class BM25Index:
    def __init__(self, ids, docs):
        self.ids = list(ids)
        self.docs = list(docs)
        self._bm25 = BM25Okapi([tokenize(d) for d in self.docs])

    def scores(self, query):
        return self._bm25.get_scores(tokenize(query))