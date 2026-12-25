from discover_sources import chinacdc, gmw, cnr, beijing_wjw, anhui_wjw

SOURCES = {
    "chinacdc": {
        "module": chinacdc,
        "label": "中国疾控中心（搜索）",
        "default_type": "guide",
    },
    "gmw": {
        "module": gmw,
        "label": "光明网健康（列表页）",
        "default_type": "news",
    },
    "cnr": {
        "module": cnr,
        "label": "央广网健康（列表页）",
        "default_type": "news",
    },
    "beijing_wjw": {
        "module": beijing_wjw,
        "label": "北京市卫健委（专题页）",
        "default_type": "guide",
    },
    "anhui_wjw": {
        "module": anhui_wjw,
        "label": "安徽省卫健委（列表页）",
        "default_type": "guide",
    },
}


def discover_all(keywords, max_pages=3, active_sources=None):
    """对 active_sources 中的源依次发现，合并去重"""
    if active_sources is None:
        active_sources = list(SOURCES.keys())

    seen = set()
    results = []
    for name in active_sources:
        info = SOURCES[name]
        try:
            hits = info["module"].discover(keywords, max_pages=max_pages)
        except Exception as e:
            print(f"[{name}] 发现失败: {e}")
            continue
        new = [h for h in hits if h["url"] not in seen]
        for h in new:
            seen.add(h["url"])
            h.setdefault("source", name)
            h.setdefault("source_type", info["default_type"])
            results.append(h)
        print(f"[{name}] 新增 {len(new)} 条（{info['label']}）")
    return results