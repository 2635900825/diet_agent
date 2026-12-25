import requests
from config import OLLAMA_URL, EMBED_MODEL

EMBED_URL = OLLAMA_URL.replace("/api/chat", "/api/embeddings")

def get_embedding(text):
    response = requests.post(
        EMBED_URL,
        json={"model": EMBED_MODEL, "prompt": text},
    )
    return response.json()["embedding"]

def get_embeddings(texts):
    return [get_embedding(t) for t in texts]