import requests
from config import OLLAMA_URL, MODEL


def call_model(messages, temperature=None, json_mode=False):
    payload = {"model": MODEL, "messages": messages, "stream": False}
    if temperature is not None:
        payload["options"] = {"temperature": temperature}
    if json_mode:
        payload["format"] = "json"
    response = requests.post(OLLAMA_URL, json=payload)
    response.raise_for_status()
    return response.json()["message"]["content"]