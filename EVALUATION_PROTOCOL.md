# 减脂助手评测流程（真实日志版）

## 当前评测文件的定位

| 文件 | 定位 | 当前状态 |
|---|---|---|
| `eval_questions.json` | 文档 RAG 检索/回答基础评测，10 题计分 + 3 题拒答观察 | 一直保留的回归集 |
| `eval_food.json` | 食物热量基础 smoke test，11 条 | 回归集 |
| `eval_food_real.json` | 食物热量开发集，32 条 | 合成开发集，用来反复调试 |
| `eval_food_holdout.json` | 曾作为保留集，20 条 | 首次 18/20 暴露 2 个问题；修复后重跑 20/20，**已参与调优，不再是严格盲测集**，保留为回归 |
| `eval_retrieval_extra.json` | 术语型检索抽查，8 条 | 人工构造的补充抽查 |
| `eval_retrieval_v2_dev.json` | 文档检索第二轮开发集，30 题 | 人工构造，用来调权重 |
| `eval_retrieval_v2_holdout.json` | 文档检索第二轮合成保留集，20 题 | 来源尽量与开发集不重叠；曾先记录基线（hybrid Top-1 16/20），之后只做最终复测，**非真实盲测** |
| `eval_questions_v2.json` | 文档回答层扩展，16 题 | 人工构造，检查关键词和来源 |
| `logs/interactions.jsonl` | 真实使用记录（本轮新增） | 从现在开始本地积累 |
| `run_eval_meal_memory.py` | 多轮餐次记忆端到端脚本（39 项检查，含 v2 纠正/删除/开关/重复/追加） | 本轮新增回归 |

结论：现有分数只能代表“内部合成评测”，不能宣称真实环境通过率。真实评测要等 `logs/interactions.jsonl` 累积并冻结盲测集后再给。

## 本地日志

`diet_agent.py` 现在会向 `logs/interactions.jsonl` 追加 JSONL 事件：

- `event="interaction"`：一次用户提问，包含 `query_id`、原始 `query`、`search_query`、`route`（food/document）、`parsed_query`、`food_result`、`doc_hits`、`answer`、`latency_ms`、时间戳、随机 `session_id`；
- `event="feedback"`：用户用 `/fb` 给出的反馈，通过 `query_id` 关联。

日志只写本机；`interaction_logger.py` 会屏蔽手机号、邮箱、18 位身份证号。设置环境变量 `DIET_AGENT_LOG=0` 可关闭日志，`DIET_AGENT_LOG_DIR` 可改目录。

### 控制台命令

```text
/help               查看命令
/last               查看上一条 query_id
/fb                 查看反馈码
/fb 1               回答正确
/fb 2               食物或份量理解错
/fb 3               热量算错
/fb 4               不该拒答/没找到
/fb 5               不该回答/无依据
/fb 6               文档回答不相关
/fb 7 备注文字       其他，可附备注
```

例如算错时输入：`/fb 3 它把200克鸡胸肉算成了27千卡`。

### 查看汇总

```powershell
python review_interaction_logs.py
python review_interaction_logs.py --export logs/review_queue.jsonl --unlabeled-only
```

`review_interaction_logs.py` 会统计交互条数、路由分布、食物回答类型、已有反馈数量，并可按需导出供人工复核的 JSONL。

## 从真实日志形成盲测集

1. 至少有 30–50 条真实提问之后再做第一次抽取；量太少会随机波动。
2. 从日志按日期分层抽样，不只看“有趣的失败题”，避免选择性偏差。
3. 复制到单独文件（例如 `eval_food_blind_v1.json`），由人写下期望：`expect_kind`、`expected_sources`、`expected_min/max`；拿不准的题不要硬标，留给复核或剔除。
4. 标好后冻结文件（记录日期与哈希），**不再用它调规则、权重或提示词**。
5. 每次只跑一次并报告所有失败；如果有修复，旧盲测集降级为回归集，需要再造新的一版。
6. 汇报时注明样本来源（真实用户/合成/公开语料）、数量与构建时间。

## 仍需补充的评测

- 多轮餐次记忆：跨轮累计今天吃过的食物、纠正份量并重算；
- 文档 RAG：扩展检索评测（现为 10+8 题）并做回答正确性的盲评；
- 召回与回答分层报告：检索命中不等于回答正确，需要分别统计。

## 文档 RAG 第二轮（v2）

- 新检索评测：`python run_eval_retrieval_v2.py eval_retrieval_v2_dev.json --modes vector,bm25,hybrid`
- 合成保留集：`python run_eval_retrieval_v2.py eval_retrieval_v2_holdout.json --modes hybrid`
- 回答层：`python run_eval_answer_v2.py`
- 当前混合权重：`0.5 向量 + 0.5 BM25 + 0.05 标题BM25 + 来源奖励`。
- 发布日期：`enrich_document_dates.py --apply` 已给现有 268 个文档块写入 metadata；已知日期 223 块，来源不明留空。日期只用于显示和提示，不参与排序（实测排序加权会让旧回归退化）。
