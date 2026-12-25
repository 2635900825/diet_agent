# 减脂知识助手（Diet Agent）

基于本地 Ollama 的减脂知识问答与食物热量估算助手。项目完全在本地运行，不需要 API Key。

> 这是学习/测试版项目，仅用于信息参考，**不构成医疗或营养建议**。请勿把它当作诊断、用药或治疗依据。

## 功能

- **减脂文档 RAG**：对指南、新闻、科普文章做检索和问答；向量 + BM25 混合检索 + 来源标题词面加成，带发布日期和可追溯来源。
- **食物热量估算**：内置 1677 条食物成分数据；支持常见数量、克/斤/两/个/块/碗/杯/毫升等单位，按份量计算热量并给出算式。
- **复杂问句解析**：由本地 `qwen2.5:7b` 抽取食物、数量、单位、日期、餐次，再由 Python 校验和计算热量（模型不负责算数）。
- **多轮对话**：支持简单追问（例如“那200克呢”）。
- **多轮餐次记忆（本地）**：明确陈述“我早餐吃了两个鸡蛋”会记入本地；可问“今天吃了多少热量？”，支持 `/meals`、定向 `/fix`、`/del`、`/undo`；短时间重复记账会提示；追加句“那再加一碗米饭”沿用上一餐上下文。
- **本地反馈日志**：每一步回答可记录，方便真实用户测试后评估（`/fb 1-7`）。

## 当前限制

- 仅支持中文问法，对复杂口语、长段落自然语言仍会出错或要求澄清。
- 复合菜/外卖菜品（“西红柿炒鸡蛋”“一份沙拉”“一杯奶茶”）一般不会拆分计算，会明确拒答或要求更具体的食材和克数。
- 家用份量是常见近似值（例如 1 个鸡蛋≈50克、1 块鸡胸肉≈100–150克、一碗米饭≈150–200克），不是成分表原始数据；回答中会标注“估算”。
- 自动记账依赖语义识别：只有明确陈述“我…吃了/喝了…”才记录；假设问题不记。纠正/删除支持自然语言和 `/fix`、`/del` 兜底；多条候选时不会自动猜，只列出来等用户选择。
- 需要本机安装 Ollama 并运行；CPU 推理会很慢，推荐有 NVIDIA GPU（参考：RTX 5070 12GB 上同时加载两个模型约占用 6.6GB 显存）。
- 回答主要依据自带知识库和食物成分表；超出范围的内容应当拒答，但模型偶尔可能过度拒答或表述不准确。

## 环境要求

- Windows（本机验证环境为 Windows + Python 3.14.7；其他平台理论上可用）
- [Ollama](https://ollama.com/)（验证版本 0.40.25）
- 模型：
  - `qwen2.5:7b`（对话/抽取）
  - `bge-m3`（向量嵌入）

## 安装

在项目目录打开 PowerShell：

```powershell
# 1. 确认 Ollama 已启动（安装后通常随托盘程序自动启动）
ollama --version

# 2. 下载两个模型（第一次需要，约数 GB）
ollama pull qwen2.5:7b
ollama pull bge-m3

# 3. 建议创建虚拟环境
python -m venv .venv
.\.venv\Scripts\Activate.ps1

# 4. 安装依赖
python -m pip install -r requirements.txt
```

> 本机已在现有 Python 环境装好依赖；如果只是想运行本机版本，可以跳过第 3–4 步。

## 运行

```powershell
python diet_agent.py
```

首次运行会检查 Ollama 服务与两个模型是否就绪。如果没启动或缺少模型，会给出中文提示，而不是直接报 Python 堆栈。

### 控制台命令

```text
exit / q              退出
/help                 查看命令
/last                 查看上一条 query_id
/fb                   查看反馈码
/fb 1                 回答正确
/fb 2                 食物或份量理解错
/fb 3                 热量算错
/fb 4                 不该拒答/没找到
/fb 5                 不该回答/无依据
/fb 6                 文档回答不相关
/fb 7 备注文字         其他，可附备注
/meals                查看今天已记录的餐次与合计
/meals yesterday      查看昨天
/meals all            查看全部记录
/fix 鸡蛋 3个          把最近的鸡蛋记录改成3个（也可用 /fix <候选序号> 3个）
/del 米饭             删除一条匹配的米饭记录（也可 /del <候选序号>）
/undo                 撤销最近一批餐次记录
```

自然语言也可以纠正或删除，例如：

```text
不是两个鸡蛋，是三个
把午餐的鸡胸肉改成牛肉100克
删掉昨天晚餐的米饭
```

有多条同名记录时，助手会列出 `[1] [2]`… 候选并提示用 `/fix 序号 ...` 或 `/del 序号`，不会自己猜。

示例：

```text
你：我昨天吃了两个鸡蛋，今天吃一块鸡胸肉，今天吃的热量是多少
助手：（只统计今天的鸡胸肉，118–177 千卡）
你：/fb 1 正确
```

## 配置（环境变量）

| 变量 | 默认 | 作用 |
|---|---|---|
| `DIET_AGENT_DEBUG` | `0` | 设为 `1` 显示耗时、解析 JSON 等调试信息；朋友测试建议保持 `0` |
| `DIET_AGENT_LOG` | `1` | 设为 `0` 关闭本地交互日志 |
| `DIET_AGENT_LOG_DIR` | `项目目录/logs` | 日志目录 |
| `DIET_OLLAMA_URL` | `http://127.0.0.1:11434/api/chat` | 改为远程 Ollama 地址（可选） |
| `DIET_MODEL` | `qwen2.5:7b` | 换对话模型 |
| `DIET_EMBED_MODEL` | `bge-m3` | 换嵌入模型（更换后需重建库） |
| `DIET_MEAL_STORE_PATH` | `项目目录/data/meal_records.json` | 餐次记录保存位置 |
| `DIET_MEAL_MEMORY` | `1` | 设为 `0` 关闭餐次记忆（不保存、不查询记录，普通热量计算仍可用） |

PowerShell 临时设置：

```powershell
$env:DIET_AGENT_DEBUG = "1"
$env:DIET_AGENT_LOG = "0"
```

## 本地日志与隐私

- 默认每次真实提问会写入 `logs/interactions.jsonl`（JSONL 格式，**只存在本机**）。
- 内容包含：用户原话、解析结果、检索来源、回答、耗时；`/fb` 反馈会关联到对应的 `query_id`。
- 日志写入前会屏蔽手机号、邮箱、18 位身份证号。
- 如不想记录：运行前设置 `DIET_AGENT_LOG=0`。
- 餐次记录（`data/meal_records.json`）是另一份本地数据；不需要可删除、用 `DIET_MEAL_STORE_PATH` 改路径，或设置 `DIET_MEAL_MEMORY=0` 关闭。
- 查看汇总：

```powershell
python review_interaction_logs.py
python review_interaction_logs.py --export logs/review_queue.jsonl --unlabeled-only
```

> 如果是朋友测试：请事先告知对方日志会记录哪些内容；愿意回传时把 `logs/interactions.jsonl` 发给项目作者即可。不要提交到 GitHub（`.gitignore` 已忽略 `logs/`）。

## 数据文件

- `chroma_db/`：预构建向量库（约 35 MB），包含文档知识库 268 块与食物成分库 1677 条；文档 metadata 含 `published`（可确定时）和 `published_source`。
- `food_composition_full.csv`：食物成分表源数据（用于 `food_ingest.py` 重建）。
- `articles_dirty/`、`articles/`：知识库文档文本。
- `logs/`：运行时生成，已在 `.gitignore` 中忽略。
- `data/meal_records.json`：本地餐次记录（自动记账后生成），已在 `.gitignore` 中忽略；`DIET_MEAL_MEMORY=0` 可关闭。

## 评测脚本（开发用）

```powershell
# 文档检索（默认 hybrid）
python run_eval.py
python run_eval.py vector
python run_eval.py bm25

# 文档回答层
python run_eval_answer.py hybrid

# 食物热量回归
python run_eval_food.py
python run_eval_food_real.py eval_food_real.json
python run_eval_food_real.py eval_food_holdout.json

# 术语型检索抽查
python run_eval_retrieval_extra.py

# 文档 RAG 第二轮扩展评测（30题开发 + 20题合成保留）
python run_eval_retrieval_v2.py eval_retrieval_v2_dev.json --modes vector,bm25,hybrid
python run_eval_retrieval_v2.py eval_retrieval_v2_holdout.json --modes hybrid
python run_eval_answer_v2.py

# 多轮餐次记忆端到端评测
python run_eval_meal_memory.py
```

说明：当前这些评测集主要是内部合成/回归集。`eval_food_holdout.json` 曾经是保留集，但首次 18/20 后用来调过修复，**不再是严格盲测集**。真实用户评测流程见 `EVALUATION_PROTOCOL.md`。

## 项目结构（主要文件）

```text
diet_agent.py           入口：对话循环、路由、日志
query_parser.py         LLM 结构化抽取（只抽字段，不算热量）
food_tool.py            食物查找、名称校验、份量换算、确定性计算
retriever.py            混合检索（向量 + BM25 + 来源奖励）
bm25_index.py           中文分词 BM25 索引
llm_client.py           Ollama 对话调用（支持 JSON 模式）
embedder.py             bge-m3 嵌入
query_rewriter.py       追问/省略问题的检索改写
memory.py               滚动摘要工作记忆
prompts.py              RAG 系统提示词
interaction_logger.py   本地日志 / 反馈事件
review_interaction_logs.py  日志汇总 / 导出
meal_store.py           多轮餐次记录 / 日期餐次汇总 / undo
citation_format.py      文档引用（日期 + URL）格式化
doc_dates.py            发布日期抽取规则
enrich_document_dates.py 给现有 Chroma 文档补 published metadata
ollama_check.py         启动时检查 Ollama 与模型
config.py               路径、模型与环境变量
EVALUATION_PROTOCOL.md  评测文件定位与盲测流程
```

重建知识库（可选，需要联网抓文档）：

```powershell
python build_kb.py
python food_ingest.py
```

## 数据来源与致谢

- 食物成分数据来自《中国食物成分表标准版（第6版）》的公开整理项目 `Sanotsu/china-food-composition-data`，原始数据为 OCR 转录，可能存在识别误差；请以正式出版书为准。
- 文档知识库来自公开的卫健委/科普/新闻网页（见 `ingested_urls.json` 与 `build_kb.py` 中来源）；版权归原网站与原作者所有，仅供学习研究。
- 模型：Qwen2.5-7B、bge-m3（通过 Ollama 使用）；开源模型与依赖遵循各自原始许可证。

## 状态

- 已在本机验证：食物热量、文档问答、混合检索、评测脚本。
- 真实用户盲测仍待进行：需要朋友使用并回传 `logs/interactions.jsonl`，再按 `EVALUATION_PROTOCOL.md` 冻结盲测集。