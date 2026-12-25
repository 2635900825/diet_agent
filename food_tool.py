import re
from collections import Counter
from difflib import SequenceMatcher

from retriever import food_retrieve

# The weights below are a lexical heuristic used AFTER vector recall.
# LLM is intentionally NOT used to do arithmetic or to invent calorie values.
MIN_NAME_SCORE = 0.90
N_CANDIDATES = 30

_CN_DIGITS = {
    "零": 0, "一": 1, "二": 2, "两": 2, "三": 3, "四": 4,
    "五": 5, "六": 6, "七": 7, "八": 8, "九": 9,
}

_NUM = r"(?:\d+(?:\.\d+)?|[零一二两三四五六七八九十半]+)"
_UNIT = r"(?:千克|公斤|kg|克|g|斤|两|个|只|颗|碗|杯|份|片|根|条|块|袋|瓶)"
_QTY_RE = re.compile(rf"(?P<num>{_NUM})\s*(?P<unit>{_UNIT})", re.I)

_MASS_FACTORS = {
    "克": 1.0, "g": 1.0, "千克": 1000.0, "kg": 1000.0,
    "公斤": 1000.0, "斤": 500.0, "两": 50.0,
}

# Volume units are only converted for common watery drinks, with the rough
# approximation 1 ml ≈ 1 g (milk is ~1.03 g/ml; labelled as an estimate).
_VOLUME_FACTORS = {"毫升": 1.0, "ml": 1.0, "升": 1000.0, "l": 1000.0}
_VOLUME_FOOD_HINTS = ("牛奶", "酸奶", "豆浆", "果汁", "蔬菜汁", "饮料", "水")

# Common household servings are rough estimates, NOT values from the
# composition table. The answer always labels these as estimates.
_HOUSEHOLD_GRAMS = {
    "鸡蛋": {"个": (50.0, 50.0), "只": (50.0, 50.0), "颗": (50.0, 50.0)},
    "米饭": {"碗": (150.0, 200.0)},
    "牛奶": {"杯": (200.0, 250.0)},
    "苹果": {"个": (150.0, 200.0)},
    "鸡胸脯肉": {"块": (100.0, 150.0)},
    "鸡胸肉": {"块": (100.0, 150.0)},
    "番茄": {"个": (150.0, 200.0)},
    "香蕉": {"根": (100.0, 120.0)},
    "酸奶": {"杯": (100.0, 150.0)},
    "馒头": {"个": (100.0, 100.0)},
}

# Common orthographic / colloquial variants that the lexical matcher would miss.
_FOOD_ALIASES = {
    "西蓝花": "西兰花",
    "水煮蛋": "煮鸡蛋",
    "白煮蛋": "煮鸡蛋",
    "水煮鸡蛋": "煮鸡蛋",
    "洋芋": "马铃薯",
    "三文鱼": "鲑鱼",
    "熟米饭": "米饭",
    "白米饭": "米饭",
    "大米饭": "米饭",
    "鸡胸": "鸡胸肉",
}

_PREFIX_RE = re.compile(
    r"^(?:(?:请问|请帮我|帮我|我想知道|想知道|我想问一下|我想问|问一下|能帮我|可以帮我|请)\s*)*"
    r"(?:(?:算一下|估算一下|计算一下|算一算|估算|计算|算)\s*)?"
)
_TAIL_PATTERNS = [
    r"(?:的)?\s*(?:热量|卡路里|千卡|大卡|kcal|能量)\s*(?:大概|大约)?\s*(?:是多少|有多少|多少)?\s*$",
    r"(?:大概|大约)?\s*(?:有|是)?\s*多少\s*(?:热量|卡路里|千卡|大卡|kcal|能量|卡)?\s*$",
    r"(?:的)?\s*(?:热量|卡路里|千卡|大卡|kcal|能量)\s*$",
    r"\s*[？?。!！]+\s*$",
    r"\s*[，,]+\s*$",
]
_ITEM_PREFIX = re.compile(
    r"^(?:(?:今天|昨天|早上|早晨|中午|晚上|早餐|午餐|晚餐|早饭|午饭|晚饭)\s*)?"
    r"(?:我\s*)?(?:吃了|喝了|吃过|喝过|吃|喝|有|是)?\s*"
)

_DATE_LABELS = {"today": "今天", "yesterday": "昨天", "day_before_yesterday": "前天"}
_MEAL_LABELS = {"breakfast": "早餐", "lunch": "午餐", "dinner": "晚餐", "snack": "加餐"}


def _to_number(token):
    if isinstance(token, (int, float)) and not isinstance(token, bool):
        return float(token)
    token = str(token).strip()
    if re.fullmatch(r"\d+(?:\.\d+)?", token):
        return float(token)
    if token == "半":
        return 0.5
    if "十" in token:
        left, right = token.split("十", 1)
        tens = _CN_DIGITS.get(left, 1) if left else 1
        ones = _CN_DIGITS.get(right, 0) if right else 0
        return float(tens * 10 + ones)
    if len(token) == 1 and token in _CN_DIGITS:
        return float(_CN_DIGITS[token])
    value = 0
    for ch in token:
        if ch not in _CN_DIGITS:
            raise ValueError(f"无法识别的数量：{token}")
        value = value * 10 + _CN_DIGITS[ch]
    return float(value)


def _clean_query(query):
    """Only strips filler words; used by the old regex fast-path."""
    s = query.strip()
    s = _PREFIX_RE.sub("", s).strip()
    s = re.sub(r"(?:大概|大约|左右|估计|约)\s*", "", s)
    s = re.sub(r"(?:一共|总共|合计|加起来|共)\s*", "", s)
    changed = True
    while changed:
        changed = False
        for pat in _TAIL_PATTERNS:
            ns = re.sub(pat, "", s, flags=re.I).strip()
            if ns != s:
                s = ns
                changed = True
    return s.strip(" 　，,。的")


def parse_food_items(query):
    """Simple regex parser retained as fallback / for smoke tests only.

    It is NOT a full natural-language parser and cannot handle date scopes,
    multi-clause sentences, references or corrections. The main path is
    query_parser.parse_food_query + answer_food_query(parsed_query=...).
    """
    cleaned = _clean_query(query)
    parts = re.split(r"[、,，;；]|还有|以及|和|加上|\+|加", cleaned)
    items = []
    for part in parts:
        part = _ITEM_PREFIX.sub("", part.strip()).strip(" 的")
        if not part:
            continue
        m = _QTY_RE.search(part)
        if m:
            food = (part[:m.start()] + part[m.end():]).strip(" 的")
            items.append({"food": food, "amount": m.group("num"), "unit": m.group("unit")})
        else:
            items.append({"food": part.strip(" 的"), "amount": None, "unit": None})
    return cleaned, items


def _compact_name(name):
    return re.sub(r"[\s（）()\[\]［］【】,，、·.。]", "", name)


def _base_name(name):
    base = re.split(r"[（(\[［【]", name, maxsplit=1)[0]
    return _compact_name(base)


def _alias_tokens(name):
    """Aliases inside brackets: 番茄［西红柿］ -> ['西红柿']; 甘薯（红心）［山芋、红薯］ -> ['红心','山芋','红薯']."""
    tokens = []
    for chunk in re.findall(r"[（(]([^）)]*)[）)]|［([^］]*)］|\[([^\]]*)\]|【([^】]*)】", name):
        text = next((c for c in chunk if c), "")
        for token in re.split(r"[,，、;；/\s]+", text):
            token = _compact_name(token)
            if token:
                tokens.append(token)
    return tokens


def _name_score(term, name):
    """Char-level lexical score: how well does a food name match the query term."""
    base = _base_name(name)
    full = _compact_name(name)
    variants = [term]
    if len(term) > 2 and term.endswith("肉"):
        variants.append(term[:-1])

    best = 0.0
    for t in variants:
        if t == base:
            sc = 1.0
        elif base and base in t:
            sc = 0.92 * len(base) / len(t)
        elif t in base:
            sc = 0.88 * len(t) / len(base)
        else:
            ratio = SequenceMatcher(None, t, base).ratio()
            common = sum((Counter(t) & Counter(base)).values())
            cov = common / max(len(t), len(base))
            sc = 0.6 * ratio + 0.4 * cov
        best = max(best, sc)

    # Names often carry aliases in brackets, e.g. 番茄［西红柿］, 马铃薯［土豆、洋芋］.
    # Only a token inside the brackets is an alias; otherwise “红薯” would wrongly
    # boost “红薯叶” (a different food) just because it is a substring.
    if term in _alias_tokens(name):
        best = max(best, 1.0)

    char_cover = len(set(term) & set(full)) / max(len(set(term)), 1)
    best += 0.30 * char_cover
    if "代表值" in name:
        best += 0.02
    # Generic milk/yogurt queries default to whole-fat unless a fat qualifier was given.
    if "全脂" in name and not any(w in term for w in ("脱脂", "低脂", "减脂")):
        best += 0.01
    # Prefer fresh/basic entries when the user did not ask for a processed form.
    for word in ("罐头", "糖水", "蜜饯", "果酱", "果汁", "脱水", "干粉"):
        if word in name and word not in term:
            best -= 0.05
            break
    return round(best, 3)


def lookup_food(term, n_results=N_CANDIDATES):
    """Return (metadata, score) when the best candidate is lexically credible, else (None, score)."""
    term = _compact_name(str(term).strip())
    term = _FOOD_ALIASES.get(term, term)
    if not term:
        return None, 0.0

    hits = food_retrieve(term, n_results=n_results)
    best_score = -1.0
    best_meta = None
    for _doc, meta in hits:
        name = meta.get("food_name", "")
        sc = _name_score(term, name)
        if sc > best_score:
            best_score = sc
            best_meta = meta

    if best_meta is not None and best_score >= MIN_NAME_SCORE:
        return best_meta, round(best_score, 3)
    return None, round(best_score, 3) if best_meta is not None else 0.0


def _household_range(base_name, unit):
    for key, table in _HOUSEHOLD_GRAMS.items():
        if (base_name == key or base_name.endswith(key)) and unit in table:
            return table[unit]
    return None


def _num(x):
    return f"{x:.1f}".rstrip("0").rstrip(".")


def _item_line(item):
    if not item["has_amount"]:
        return (
            f"{item['input']}（条目：{item['matched']}）：每100克 {_num(item['energy'])} 千卡"
        )

    amount_txt = f"{item['amount_text']}"
    if item["basis"] is None:
        grams = item["grams_min"]
        if item["grams_min"] == item["grams_max"]:
            return (
                f"{item['input']} {amount_txt}（条目：{item['matched']}）："
                f"{_num(item['energy'])} × {_num(grams)} ÷ 100 = {_num(item['kcal_min'])} 千卡"
            )
    if item["grams_min"] == item["grams_max"]:
        return (
            f"{item['input']} {amount_txt}（条目：{item['matched']}；{item['basis']}）："
            f"{_num(item['energy'])} × {_num(item['grams_min'])} ÷ 100 = {_num(item['kcal_min'])} 千卡"
        )
    return (
        f"{item['input']} {amount_txt}（条目：{item['matched']}；{item['basis']}）："
        f"{_num(item['energy'])} × {_num(item['grams_min'])}–{_num(item['grams_max'])} ÷ 100 = "
        f"{_num(item['kcal_min'])}–{_num(item['kcal_max'])} 千卡"
    )


def _scope_label(target_date, target_meal):
    parts = []
    if target_date in _DATE_LABELS:
        parts.append(_DATE_LABELS[target_date])
    elif target_date == "all":
        parts.append("全部日期")
    if target_meal in _MEAL_LABELS:
        parts.append(_MEAL_LABELS[target_meal])
    return "、".join(parts) if parts else "指定范围"


def _filter_scope(raw_items, target_date, target_meal):
    """Keep items in scope; unspecified item attributes are treated as compatible."""
    kept, excluded = [], []
    for it in raw_items:
        d = it.get("date", "unspecified")
        m = it.get("meal", "unspecified")
        date_ok = target_date in ("unspecified", "all") or d in ("unspecified", target_date)
        meal_ok = target_meal == "unspecified" or m in ("unspecified", target_meal)
        (kept if date_ok and meal_ok else excluded).append(it)
    return kept, excluded


def answer_food_query(query, parsed_query=None):
    """Deterministically answer a food-calorie question.

    parsed_query is the validated dict from query_parser.parse_food_query.
    If it is omitted, the old regex parser is used (simple expressions only).
    """
    excluded = []
    target_date = "unspecified"
    target_meal = "unspecified"

    if parsed_query is None:
        _cleaned, entries = parse_food_items(query)
    else:
        target_date = parsed_query.get("target_date", "unspecified")
        target_meal = parsed_query.get("target_meal", "unspecified")
        raw_items = parsed_query.get("items") or []
        kept, excluded = _filter_scope(raw_items, target_date, target_meal)

        entries = []
        for it in kept:
            quantity = it.get("quantity")
            unit = it.get("unit")
            if quantity is None and unit:
                quantity = 1.0
            entries.append({
                "food": str(it.get("food", "")).strip(),
                "amount": quantity,
                "unit": unit,
            })

    if not entries:
        if excluded:
            label = _scope_label(target_date, target_meal)
            return {
                "ok": False, "kind": "no_items_in_scope",
                "text": f"在你指定的范围（{label}）内没有识别到食物。请说明这个范围内吃了什么。",
                "sources": [], "items": [], "total_min": None, "total_max": None,
            }
        return {
            "ok": False, "kind": "parse_error",
            "text": "没有识别到食物名称。请按“食物名 + 克数”提问，例如：鸡胸肉200克多少卡？",
            "sources": [], "items": [], "total_min": None, "total_max": None,
        }

    items, missing, bad_qty = [], [], []
    for entry in entries:
        term = str(entry["food"]).strip()
        if not term:
            continue

        meta, score = lookup_food(term)
        if meta is None:
            missing.append(term)
            continue

        energy = meta.get("energy_kcal_per_100g")
        name = meta.get("food_name", "")
        if energy is None:
            missing.append(term)
            continue

        item = {
            "input": term, "matched": name, "energy": float(energy),
            "score": score, "has_amount": False,
            "grams_min": None, "grams_max": None,
            "kcal_min": None, "kcal_max": None,
            "basis": None, "amount_text": None,
        }

        if entry["amount"] is not None:
            try:
                amount = _to_number(entry["amount"])
            except (ValueError, TypeError):
                bad_qty.append(f"“{entry['amount']}{entry['unit'] or ''}”无法识别")
                continue

            unit = str(entry["unit"]).strip() if entry["unit"] is not None else ""
            key = unit.lower()
            base_for_unit = _base_name(name)
            if key in _VOLUME_FACTORS and any(w in base_for_unit for w in _VOLUME_FOOD_HINTS):
                grams = amount * _VOLUME_FACTORS[key]
                gmin = gmax = grams
                basis = "按1毫升≈1克估算"
            elif key in _MASS_FACTORS:
                grams = amount * _MASS_FACTORS[key]
                gmin = gmax = grams
                basis = None
            else:
                rng = _household_range(_base_name(name), unit)
                if rng is None:
                    bad_qty.append(f"{term}的“{entry['amount']}{unit}”无法换算成克数，请直接告诉我多少克")
                    continue
                gmin, gmax = amount * rng[0], amount * rng[1]
                if rng[0] == rng[1]:
                    basis = f"按1{unit}约{rng[0]:g}克估算"
                else:
                    basis = f"按1{unit}约{rng[0]:g}–{rng[1]:g}克估算"

            item.update({
                "has_amount": True, "grams_min": gmin, "grams_max": gmax,
                "kcal_min": float(energy) * gmin / 100.0,
                "kcal_max": float(energy) * gmax / 100.0,
                "basis": basis,
                "amount_text": f"{_num(amount)}{unit}",
            })

        items.append(item)

    if missing or bad_qty:
        chunks = []
        if missing:
            chunks.append("食物库中没有找到对应条目：" + "、".join(f"“{m}”" for m in missing))
        chunks.extend(bad_qty)
        text = "；".join(chunks) + "。无法给出对应食物的热量估算，请换成更具体的食物名称，或直接提供克数。"
        # Distinguish missing food from unsupported unit; both require clarification.
        kind = "not_found" if missing else "needs_clarification"
        return {
            "ok": False, "kind": kind, "text": text,
            "sources": [], "items": items, "total_min": None, "total_max": None,
        }

    for it in items:
        it["line"] = _item_line(it)

    sources = []
    for it in items:
        if it["matched"] not in sources:
            sources.append(it["matched"])

    scope_prefix = ""
    if excluded:
        label = _scope_label(target_date, target_meal)
        scope_prefix = f"（已按“{label}”筛选，未计入其他日期/餐次的 {len(excluded)} 项食物）\n"

    if not all(it["has_amount"] for it in items):
        lines = [it["line"] for it in items]
        text = scope_prefix + "按食物成分表：\n" + "\n".join(f"- {l}" for l in lines)
        text += "\n请告诉我每种食物的实际份量（克数，或一碗/一个等），我再帮你计算总热量。"
        return {
            "ok": True, "kind": "per100_only", "text": text,
            "sources": sources, "items": items, "total_min": None, "total_max": None,
        }

    total_min = sum(it["kcal_min"] for it in items)
    total_max = sum(it["kcal_max"] for it in items)

    if len(items) == 1:
        it = items[0]
        text = f"按食物成分表条目「{it['matched']}」，每100克 {_num(it['energy'])} 千卡。\n{it['line']}。"
        if it["basis"]:
            text += "\n（份量按常见重量估算，不是精确值；告诉我实际克数可算得更准。）"
    else:
        text = "按食物成分表逐项计算：\n" + "\n".join(f"- {it['line']}" for it in items)
        if total_min == total_max:
            text += f"\n合计约 {_num(total_min)} 千卡。"
        else:
            text += f"\n合计约 {_num(total_min)}–{_num(total_max)} 千卡。"
        if any(it["basis"] for it in items):
            text += "\n（含按常见份量估算的项，结果为估算值。）"

    text = scope_prefix + text
    return {
        "ok": True, "kind": "computed", "text": text, "sources": sources,
        "items": items, "total_min": total_min, "total_max": total_max,
    }