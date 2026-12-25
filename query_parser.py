import json
import re
from datetime import datetime

from llm_client import call_model

_DATE_VALUES = ("today", "yesterday", "day_before_yesterday", "all", "unspecified")
_MEAL_VALUES = ("breakfast", "lunch", "dinner", "snack", "unspecified")
_ACTION_VALUES = ("calculate", "record", "total", "correct", "delete")
_DATE_ZH = {
    "今天": "today", "今日": "today",
    "昨天": "yesterday", "昨日": "yesterday",
    "前天": "day_before_yesterday",
    "全部": "all", "所有": "all",
}
_MEAL_ZH = {
    "早餐": "breakfast", "早饭": "breakfast",
    "午餐": "lunch", "午饭": "lunch", "中饭": "lunch",
    "晚餐": "dinner", "晚饭": "dinner",
    "加餐": "snack", "零食": "snack",
}


_CN_NUM = {"零": 0, "一": 1, "二": 2, "两": 2, "三": 3, "四": 4,
           "五": 5, "六": 6, "七": 7, "八": 8, "九": 9}
_QTY_TEXT_RE = re.compile(
    r"(?P<num>\d+(?:\.\d+)?|[零一二两三四五六七八九十半]+)\s*"
    r"(?P<unit>千克|公斤|kg|克|g|毫升|ml|升|斤|两|个|只|颗|碗|杯|份|片|根|条|块|袋|瓶)",
    re.I,
)
_VAGUE_QTY = ("一些", "一点", "少许", "少量", "若干")


def _num_text_value(token):
    if re.fullmatch(r"\d+(?:\.\d+)?", token):
        return float(token)
    if token == "半":
        return 0.5
    if "十" in token:
        left, right = token.split("十", 1)
        tens = _CN_NUM.get(left, 1) if left else 1
        ones = _CN_NUM.get(right, 0) if right else 0
        return float(tens * 10 + ones)
    if len(token) == 1 and token in _CN_NUM:
        return float(_CN_NUM[token])
    return None

_SYSTEM_PROMPT = """你是食物热量问题的信息抽取器。只输出一个 JSON 对象，不要解释，不要计算热量。

可用 JSON 结构：
{{"intent":"calorie"或"other",
 "action":"calculate"|"record"|"total"|"correct"|"delete",
 "target_food":"食物名或null",
 "target_date":"today"|"yesterday"|"day_before_yesterday"|"all"|"unspecified",
 "target_meal":"breakfast"|"lunch"|"dinner"|"snack"|"unspecified",
 "items":[{{"food":"食物名","quantity":数字或null,"unit":"单位"或null,"date":"today"|"yesterday"|"day_before_yesterday"|"unspecified","meal":"breakfast"|"lunch"|"dinner"|"snack"|"unspecified"}}]}}

当前日期：{today}（Asia/Shanghai）。

规则：
1. 用户询问食物热量/卡路里/千卡/大卡/能量时 intent=calorie；否则 intent=other。
2. action 区分五种情况：
   - "record"：用户在陈述自己已经吃过/喝过什么（例如“我早餐吃了两个鸡蛋”“今天中午吃了100克米饭和100克鸡胸肉”“刚喝了一杯牛奶”）；即使句子后面还问“多少卡”也用 record。
   - "total"：用户没有给出新的真实食物，而是问已有饮食记录合计，例如“今天一共吃了多少热量”“今天早餐摄入了多少千卡”。
   - "calculate"：一般热量询问或假设，例如“一碗米饭多少卡”“如果吃200克鸡胸肉会怎样”“一个苹果多少卡”。
   - "correct"：用户纠正之前记录的份量或食物，例如“不是两个鸡蛋，是三个”“把早餐的鸡蛋改成3个”“刚才的米饭应该是100克”。items 填纠正后的正确版本。
   - "delete"：用户要求删除某条餐次记录，例如“删掉昨天晚餐的米饭”“去掉早餐的鸡蛋”。items 留空。
   默认用 calculate。
3. target_date 是用户最终询问统计的日期范围。明确问“今天吃的热量”时=today；问昨天=yesterday；“昨天和今天一共”=all；没指定日期=unspecified。只有用户明确说出或明显指向日期时才填 today/yesterday，不能仅仅因为提到“早餐”就默认 today。
4. 每个 item 的 date 是这个食物被吃或所属的日期；不同 food 可以属于不同日期，不要把所有食物都当成同一天。
5. 每个 item 的 meal 是餐次：早餐=breakfast，午餐=lunch，晚餐=dinner，加餐/零食=snack，无法判断=unspecified。
6. quantity 是数字：中文数字转阿拉伯数字（两个→2，三→3，半斤→0.5，二两→2）；没有数量=null。
7. unit 必须保留用户说的量词：克/g/斤/两/个/只/块/碗/杯/份/根/片等。用户说了量词就绝不能填 null；例如“两个鸡蛋”的 unit 是“个”，“一块鸡胸肉”的 unit 是“块”，“200克鸡胸肉”的 unit 是“克”。
8. 如果用户只说了“一杯/一块/一个/一碗”而没有明确写数字，quantity 填 1。
9. food 保留用户对食物的称呼，如“鸡胸肉”“鸡蛋”“牛奶”“番茄”；不要擅自改掉，也不要补充用户没有说出的品牌或做法。
10. target_meal 没指定时填 "unspecified"，不要填 null。
11. target_food 仅用于 correct/delete：指出要修改或删除的旧食物名称（如“鸡蛋”“米饭”）；其他 action 填 null。用户没提具体食物时也可以填 null。只输出 JSON。"""


def _coerce_number(value):
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, str):
        s = value.strip()
        if not s or s.lower() in ("null", "none"):
            return None
        try:
            return float(s)
        except ValueError:
            return None
    return None


def _norm_enum(value, allowed, default="unspecified", zh_map=None):
    if not isinstance(value, str):
        return default
    v = value.strip().lower()
    if zh_map and v in zh_map:
        return zh_map[v]
    if v in allowed:
        return v
    return default


def _normalize(data):
    """Validate and normalize the parsed JSON; raise ValueError if structurally wrong."""
    if not isinstance(data, dict):
        raise ValueError("LLM output is not a JSON object")

    intent = str(data.get("intent", "calorie")).strip().lower()
    if intent not in ("calorie", "other"):
        intent = "calorie"

    action = _norm_enum(data.get("action"), _ACTION_VALUES, default="calculate")
    target_food_raw = data.get("target_food")
    target_food = target_food_raw.strip() if isinstance(target_food_raw, str) and target_food_raw.strip() else None
    target_date = _norm_enum(data.get("target_date"), _DATE_VALUES, zh_map=_DATE_ZH)
    target_meal = _norm_enum(data.get("target_meal"), _MEAL_VALUES, zh_map=_MEAL_ZH)

    raw_items = data.get("items")
    if raw_items is None:
        raw_items = []
    if not isinstance(raw_items, list):
        raise ValueError("items is not a list")

    items = []
    for raw in raw_items:
        if not isinstance(raw, dict):
            continue
        food = raw.get("food")
        if not isinstance(food, str) or not food.strip():
            continue

        quantity = _coerce_number(raw.get("quantity"))
        unit = raw.get("unit")
        if unit is None:
            unit = None
        elif isinstance(unit, str):
            unit = unit.strip() or None
        else:
            unit = str(unit).strip() or None

        # "一杯酸奶" / "一块鸡胸肉": quantity omitted by the model -> implicit 1
        if quantity is None and unit is not None:
            quantity = 1.0

        date = _norm_enum(raw.get("date"), _DATE_VALUES, zh_map=_DATE_ZH)
        meal = _norm_enum(raw.get("meal"), _MEAL_VALUES, zh_map=_MEAL_ZH)

        items.append({
            "food": food.strip(),
            "quantity": quantity,
            "unit": unit,
            "date": date,
            "meal": meal,
        })

    return {
        "intent": intent,
        "action": action,
        "target_food": target_food,
        "target_date": target_date,
        "target_meal": target_meal,
        "items": items,
    }



def _repair_from_clauses(result, query):
    """If the LLM omitted a date/meal that is explicit in the same clause, fill it.

    This is a rule-based consistency fix on the ORIGINAL user text, not a
    replacement for LLM extraction. It never invents caloric values or grams.
    """
    clauses = [c.strip() for c in re.split(r"[，,。；;！？?\n]+", query) if c.strip()]
    date_words = {"昨天": "yesterday", "昨日": "yesterday", "前天": "day_before_yesterday",
                  "今天": "today", "今日": "today"}
    meal_words = {"早餐": "breakfast", "早饭": "breakfast", "早上": "breakfast", "早晨": "breakfast",
                  "午餐": "lunch", "午饭": "lunch", "中饭": "lunch", "中午": "lunch",
                  "晚餐": "dinner", "晚饭": "dinner", "晚上": "dinner", "晚间": "dinner",
                  "加餐": "snack", "零食": "snack", "下午": "snack"}

    for item in result.get("items", []):
        food = item.get("food", "")
        # Prefer a clause mentioning this food; fall back to any clause with its head characters.
        candidates = [c for c in clauses if food and food in c]
        if not candidates and len(food) >= 2:
            candidates = [c for c in clauses if food[:2] in c]
        # If the same food appears in several clauses we cannot tell which one
        # this item refers to; leave it unspecified rather than guessing.
        if len(candidates) != 1:
            continue
        text = candidates[0]
        # If the clause itself contains a date word, it is authoritative over
        # the model's guess (the new action-aware prompt occasionally duplicated
        # "today" onto every item).
        clause_dates = [val for w, val in date_words.items() if w in text]
        if clause_dates:
            item["date"] = clause_dates[0]

        clause_meals = [val for w, val in meal_words.items() if w in text]
        if clause_meals:
            item["meal"] = clause_meals[0]
        else:
            # The model sometimes guesses snack/dinner with no textual support.
            # Do not let that pollute meal-scoped meal records.
            item["meal"] = "unspecified"

        # --- quantity / unit consistency against the original clause ---
        mentions = []
        for m in _QTY_TEXT_RE.finditer(text):
            val = _num_text_value(m.group("num"))
            if val is not None:
                mentions.append((val, m.group("unit")))

        qty = item.get("quantity")
        unit = item.get("unit")

        # LLM gave a number but omitted the unit, e.g. “三个鸡蛋” -> unit missing.
        if qty is not None and not unit and mentions:
            matched = [u for v, u in mentions if abs(v - qty) < 1e-6]
            if matched:
                item["unit"] = matched[0]
            else:
                # Correction like “不是两个鸡蛋，是三个”: the new quantity
                # doesn't equal the old mention, but the unit (个) still comes
                # from the same clause.
                units = {u for _, u in mentions}
                if len(units) == 1:
                    item["unit"] = next(iter(units))

        # LLM gave both null despite one explicit quantity in the clause.
        if qty is None and not unit and len(mentions) == 1:
            item["quantity"], item["unit"] = mentions[0]

        # “一些/一点” is not a countable unit; clear the model's invented "1份".
        if not mentions and any(w in text for w in _VAGUE_QTY):
            if item.get("quantity") is not None or item.get("unit") is not None:
                # only clear when the clause truly has no explicit quantity phrase
                item["quantity"] = None
                item["unit"] = None

    return result


_CONSUMPTION_RE = re.compile(
    r"(?:我|早餐|早饭|午餐|午饭|晚餐|晚饭|早上|中午|晚上|刚才|刚刚|今天|昨天)"
    r"[^，,。；;！？?]{0,20}?(?:吃了|喝了|吃过|喝过)"
)
_HYPOTHETICAL_WORDS = ("如果", "假如", "要是", "假设", "会不会", "会怎样", "会胖吗", "能吃吗", "可以吃吗")


_DELETE_RE = re.compile(r"(删掉|删了|删除|去掉|清除|不要记|取消(?:这条|这条)?记录)")
_CORRECTION_RE = re.compile(r"(不是.{0,20}?(?:是|而是)|不对|错了|改成|改为|应该是|其实是|更正)")


def _repair_action(result, query):
    """Deterministic safety net for common LLM action misclassifications."""
    if _DELETE_RE.search(query):
        result["action"] = "delete"
        return result
    if _CORRECTION_RE.search(query) and result.get("items"):
        result["action"] = "correct"
        return result
    if not result.get("items"):
        return result
    if any(w in query for w in _HYPOTHETICAL_WORDS):
        return result
    if _CONSUMPTION_RE.search(query):
        result["action"] = "record"
    elif result.get("action") == "total":
        result["action"] = "calculate"
    return result


def parse_food_query(query, now=None):
    """Use the local LLM ONLY for extraction; return validated structured fields.

    The returned object never contains a calorie number: arithmetic and food DB
    lookup stay in food_tool.py.
    """
    now = now or datetime.now()
    today = now.strftime("%Y-%m-%d")
    messages = [
        {"role": "system", "content": _SYSTEM_PROMPT.format(today=today)},
        {"role": "user", "content": query},
    ]

    last_err = ""
    for attempt in range(2):
        try:
            raw = call_model(messages, temperature=0, json_mode=True)
            data = json.loads(raw)
            return _repair_action(_repair_from_clauses(_normalize(data), query), query)
        except Exception as exc:  # malformed JSON or invalid structure
            last_err = f"{type(exc).__name__}: {exc}"

    return {
        "intent": "other",
        "action": "calculate",
        "target_food": None,
        "target_date": "unspecified",
        "target_meal": "unspecified",
        "items": [],
        "parse_error": last_err or "unknown",
    }


if __name__ == "__main__":
    import sys
    for q in sys.argv[1:]:
        print(json.dumps(parse_food_query(q), ensure_ascii=False, indent=2))