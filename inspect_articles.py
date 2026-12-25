import os

ARTICLES_DIR = "articles_dirty"

for fn in sorted(os.listdir(ARTICLES_DIR)):
    if not fn.endswith(".txt"):
        continue
    path = os.path.join(ARTICLES_DIR, fn)
    with open(path, "r", encoding="utf-8") as f:
        text = f.read()
    lines = [l for l in text.splitlines() if l.strip()]

    print(f"\n{'=' * 50}")
    print(f"{fn}  |  {len(text)} 字  |  {len(lines)} 非空行")
    print("-" * 50)
    print("【前 3 行】")
    for l in lines[:3]:
        print(f"  {l[:80]}")
    print("【后 3 行】")
    for l in lines[-3:]:
        print(f"  {l[:80]}")