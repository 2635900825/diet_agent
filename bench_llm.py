import time
from llm_client import call_model

cases = [
    ("短回答", "只回复两个字：正常"),
    ("长回答", "请用中文写一段约300字的说明，讲清楚如何估算一碗米饭的热量。"),
]

for label, prompt in cases:
    messages = [{"role": "user", "content": prompt}]
    for i in range(2):
        t0 = time.time()
        reply = call_model(messages)
        print(label, i, f"{time.time() - t0:.2f}s", f"{len(reply)}字")
##测 模型回答速度