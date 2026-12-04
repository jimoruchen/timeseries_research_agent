# 模块 1 执行文档：基于 RAG 的时序领域知识库构建与智能检索

> 对应《设计方案》模块 1；本文档给出可落地的实现方案、数据契约、接口、分阶段任务与验收标准，供开发直接执行。

---

## 1. 目标与范围

构建面向时间序列预测领域的专业知识库，为 Agent 及其他模块提供**论文、代码、技术文档**的知识支持，实现：

1. **多源知识接入**：论文 PDF 上传；后续接入 arXiv / IEEE / GitHub / 官方文档。
2. **论文结构化解析**：抽取标题、作者、年份、章节、方法、数据集、指标等。
3. **代码知识库**：解析开源仓库的模型定义、数据加载、训练/推理代码，支持代码片段检索。
4. **多维度检索**：向量检索 + 关键词检索 + 元数据过滤 + 重排序。
5. **跨论文关联与对比**：围绕研究问题归纳不同论文的方法与结果，回答**必须带来源引用**。

### 1.1 设计红线（务必遵守）
- **检索与回答可追溯**：每条结论标注来源（论文标题 / 章节 / 页码 / chunk）。
- 不编造文献与实验结果；检索不到就如实说明。
- 数值与结论若来自实验/数据，必须来自真实工具执行（本模块仅负责知识检索）。

### 1.2 MVP 与后续
- **MVP（本期）**：论文上传 → PDF 解析 → 切分 → BGE-M3 嵌入 → Milvus 入库 → 混合检索 + 重排 → 带引用回答；代码仓库基础检索；知识库前端页。
- **后续**：GROBID 深度结构化、跨论文自动知识图谱、arXiv/GitHub 自动抓取、增量更新与去重。

---

## 2. 现状与关键约束

| 项 | 现状 |
| --- | --- |
| 后端 | FastAPI 基座已就绪（`/api/health`、`/api/modules`、`/api/chat`），LLM 客户端可调用（Anthropic 协议） |
| 数据库 | MySQL 8.0 容器已运行，业务表**待建** |
| 向量库 | Milvus 2.4 容器已运行，集合**待建** |
| 前端 | `/knowledge` 为占位页，需实现上传/检索/结果页 |
| **嵌入（关键）** | 实测 OpenCode Zen 的 `bge-m3` 嵌入接口返回 **402（余额为空，嵌入按量计费，不走 Go 订阅）** → **嵌入必须本地自建** |
| 生成 | 复用现有 `LLMClient`（OpenCode Go 通道，`deepseek-v4.1-flash`），无需额外成本 |

> 结论：**嵌入 = 本地自建（BGE-M3）**；**生成 = 现有 Go 通道 LLM**。两者解耦，符合“向量化不依赖外部计费”的要求。

---

## 3. 总体架构与数据流

```
               ┌──────────────────────── 入库链路 ────────────────────────┐
 上传PDF ──► 保存文件 ──► MySQL(papers) ──► PyMuPDF解析 ──► 章节/元数据
                                                              │
                                                       切分(chunk)
                                                              │
                        BGE-M3 嵌入服务(本地TEI/FlagEmbedding) ──► 1024维向量
                                                              │
                                                       Milvus(papers集合)
               └──────────────────────────────────────────────────────────┘

               ┌──────────────────────── 检索链路 ────────────────────────┐
 用户问题 ──► BGE-M3 嵌入(dense) ──┐
            └► 关键词召回(BM25/FULLTEXT) ─┤
                                    ├─► RRF 融合 ──► 元数据过滤 ──► BGE-Reranker
                                    │                                    │
                                    └──────────────► Top-k 片段 ─────────┘
                                                              │
                                              构造带引用上下文 ──► LLM(Go通道) ──► 回答+来源
               └──────────────────────────────────────────────────────────┘
```

---

## 4. 技术选型

| 能力 | 选型 | 说明 |
| --- | --- | --- |
| PDF 解析 | **PyMuPDF (fitz)** | 轻量、稳定；GROBID 作为后续增强 |
| 切分 | 自研（章节 + 滑窗） | 保留 `section/page/chunk_index` |
| 嵌入 | **BGE-M3（本地）** | dense 1024 维；多语言（中英）；TEI 或 FlagEmbedding 提供 |
| 关键词检索 | **BM25 (rank_bm25)** 或 MySQL FULLTEXT | MVP 用内存 BM25，简单可控 |
| 向量库 | **Milvus 2.4** | HNSW + COSINE；标量过滤 |
| 重排 | **bge-reranker-v2-m3** | TEI 的 `/rerank`，提升精度 |
| 融合 | RRF（Reciprocal Rank Fusion） | 向量 + 关键词结果融合 |
| 生成 | 现有 `LLMClient` | Anthropic Messages 协议（OpenCode Go） |
| 关系库 | MySQL | papers / chunks / ingest_jobs / code |

---

## 5. 数据契约

### 5.1 MySQL 表结构（Alembic 管理）

```sql
-- 论文
CREATE TABLE papers (
  id            VARCHAR(64) PRIMARY KEY,          -- uuid
  title         VARCHAR(512),
  authors       TEXT,
  year          INT,
  venue         VARCHAR(255),
  source_url    VARCHAR(1024),
  file_path     VARCHAR(1024),
  status        VARCHAR(32) NOT NULL DEFAULT 'pending', -- pending/parsing/embedding/ready/failed
  metadata      JSON,
  created_at    DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- 入库任务（可扩展为 Celery；MVP 用 BackgroundTasks）
CREATE TABLE ingest_jobs (
  id          VARCHAR(64) PRIMARY KEY,
  paper_id    VARCHAR(64),
  stage       VARCHAR(32),      -- parse/split/embed/index
  status      VARCHAR(32),      -- running/succeeded/failed
  error       TEXT,
  started_at  DATETIME,
  finished_at DATETIME
);

-- 论文片段（镜像一份，便于追溯与 BM25/引用；向量在 Milvus）
CREATE TABLE paper_chunks (
  id          VARCHAR(128) PRIMARY KEY,          -- {paper_id}:{chunk_index}
  paper_id    VARCHAR(64),
  chunk_index INT,
  section     VARCHAR(256),
  page        INT,
  text        MEDIUMTEXT,
  milvus_pk   VARCHAR(128),
  INDEX idx_paper (paper_id)
);

-- 代码仓库与片段
CREATE TABLE code_repos (
  id          VARCHAR(64) PRIMARY KEY,
  name        VARCHAR(255),
  url         VARCHAR(1024),
  commit_hash VARCHAR(64),
  status      VARCHAR(32),
  created_at  DATETIME DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE code_chunks (
  id          VARCHAR(128) PRIMARY KEY,
  repo_id     VARCHAR(64),
  file_path   VARCHAR(1024),
  symbol      VARCHAR(256),      -- 函数/类名
  language    VARCHAR(32),
  text        MEDIUMTEXT,
  milvus_pk   VARCHAR(128),
  INDEX idx_repo (repo_id)
);

-- 检索日志（可追溯、便于评测）
CREATE TABLE retrieval_logs (
  id          VARCHAR(64) PRIMARY KEY,
  query       TEXT,
  top_k       INT,
  latency_ms  INT,
  results     JSON,
  created_at  DATETIME DEFAULT CURRENT_TIMESTAMP
);
```

### 5.2 Milvus 集合：`papers`

```python
from pymilvus import CollectionSchema, FieldSchema, DataType

fields = [
    FieldSchema("pk",          DataType.VARCHAR, is_primary=True, max_length=128),
    FieldSchema("paper_id",    DataType.VARCHAR, max_length=64),
    FieldSchema("chunk_index", DataType.INT64),
    FieldSchema("section",     DataType.VARCHAR, max_length=256),
    FieldSchema("page",        DataType.INT64),
    FieldSchema("title",       DataType.VARCHAR, max_length=512),
    FieldSchema("year",        DataType.INT64),
    FieldSchema("venue",       DataType.VARCHAR, max_length=255),
    FieldSchema("task",        DataType.VARCHAR, max_length=64),    # 如 forecasting
    FieldSchema("models",      DataType.VARCHAR, max_length=512),   # 逗号分隔
    FieldSchema("datasets",    DataType.VARCHAR, max_length=512),   # 逗号分隔
    FieldSchema("text",        DataType.VARCHAR, max_length=65535),
    FieldSchema("embedding",   DataType.FLOAT_VECTOR, dim=1024),     # BGE-M3
]
schema = CollectionSchema(fields, description="paper chunks (BGE-M3 dense)")
```

索引：
```python
collection.create_index("embedding", {
    "index_type": "HNSW", "metric_type": "COSINE",
    "params": {"M": 16, "efConstruction": 200},
})
collection.create_index("paper_id")   # 标量索引，利于过滤
```

> 代码集合 `code` 结构类似（`repo_id/file_path/symbol/language/text/embedding`）。
> **可选进阶**：Milvus 2.4 支持同一集合多向量字段（dense + sparse），可用 BGE-M3 sparse + `hybrid_search` 的 `RRFRanker` 替换“dense + 内存 BM25”。MVP 先用简单方案。

---

## 6. 后端实现设计

### 6.1 目录结构（新增）
```
backend/app/
├── rag/
│   ├── parser.py        # PDF → {title, authors, year, sections[], text}
│   ├── chunker.py       # 章节切分 + 滑窗（含元数据）
│   ├── embedder.py      # 调用本地嵌入服务（TEI/FlagEmbedding）
│   ├── reranker.py      # 调用本地重排服务
│   ├── keyword.py       # BM25 索引（内存/Milvus/MySQL FULLTEXT）
│   ├── milvus_store.py  # 集合创建、upsert、search、过滤
│   ├── pipeline.py      # ingest_paper / query 编排
│   └── prompts.py       # 检索增强提示词模板
├── db/
│   ├── engine.py        # SQLAlchemy engine/session（MySQL）
│   └── models.py        # ORM（papers/chunks/...）
└── services/
    └── llm_client.py    # 已有，生成用
```

### 6.2 解析（`parser.py`）
- PyMuPDF 读取；优先用 PDF 内置目录（TOC）识别章节，否则按字号/行高启发式。
- 元数据：`doc.metadata`（title/author/subject）+ 首页标题启发式；年份从文本/文件名正则提取。
- 输出：`ParsedPaper{title, authors, year, venue, sections:[{name, page_start, text}]}`。
- 失败降级：整篇按页文本，section="body"。

### 6.3 切分（`chunker.py`）
- 按 section 切；单段过长按字符滑窗：`CHUNK_SIZE=1000`，`CHUNK_OVERLAP=150`。
- 每个 chunk：`text + {paper_id, chunk_index, section, page}`。
- 过滤：页眉页脚、参考文献列表（参考文献不进检索语料，或单独标记）。

### 6.4 嵌入（`embedder.py`）
- 与 LLM 解耦，调用**本地嵌入服务**：
  - 方案 A：TEI `POST /embed`（`{"inputs": [...]}` → `[[...]]`），模型 `BAAI/bge-m3`。
  - 方案 B：自建 FlagEmbedding 微服务，`POST /embed {"texts":[...]} → {"vectors":[[...]]}`。
- 接口统一为 `embed_texts(texts: list[str]) -> list[list[float]]`，维度 1024。
- 批处理（如 32 条/批），带重试。

### 6.5 Milvus（`milvus_store.py`）
- 启动时确保 collection 存在（幂等）。
- `upsert_chunks(chunks, vectors)`；`search(query_vec, top_k, expr)`；`search_by_keyword` 若用 Milvus 全文则在此。
- 删除论文时按 `paper_id` 过滤删除：`collection.delete(expr=f'paper_id == "{id}"')`。

### 6.6 关键词检索（`keyword.py`）
- MVP：从 MySQL 取 chunk 文本构建 `rank_bm25.BM25Okapi`（中英分词：英文空格 + 中文 jieba），进程内缓存；适合中小规模（≤数万 chunk）。
- 规模增大后切换到 MySQL FULLTEXT 或 Milvus 稀疏向量。

### 6.7 融合与重排（`pipeline.py` + `reranker.py`）
1. dense 检索 top `RAG_RECALL_K`（如 20）；BM25 top `RAG_RECALL_K`；
2. **RRF 融合**：`score = Σ 1/(k + rank)`（k≈60），得到候选集；
3. 去重（按 pk）后送 **BGE-Reranker** 重排，取 `RAG_RERANK_TOP_N`（如 5）；
4. 元数据过滤（年份/venue/task/models/datasets）在 Milvus `expr` 或融合后过滤。

### 6.8 生成（`prompts.py` + `llm_client`）
- 组装上下文：编号的片段 `[1] {title} · {section} p.{page}\n{text}`。
- 系统提示：仅依据提供的片段回答；每个论断标注 `[编号]`；无依据就说明“知识库中未找到”。
- 调用现有 `LLMClient.complete(...)`（非流式）或 `stream(...)`（前端流式）。
- 返回：`answer` + `sources[{paper_id,title,section,page,snippet,score}]`。

---

## 7. API 设计

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| POST | `/api/papers/upload` | multipart 上传 PDF，创建 paper 记录并触发入库（BackgroundTasks） |
| GET | `/api/papers` | 列表（分页、状态过滤） |
| GET | `/api/papers/{id}` | 详情与入库状态 |
| POST | `/api/papers/{id}/ingest` | 重新入库 |
| DELETE | `/api/papers/{id}` | 删除论文及其 chunk（Milvus + MySQL） |
| POST | `/api/rag/query` | 检索 + 生成；`{query, top_k, filters, stream}` |
| POST | `/api/rag/search` | 只检索（返回片段+分数，便于调试/评测） |
| POST | `/api/repos/ingest` | 解析并入库代码仓库（URL 或上传 zip） |
| POST | `/api/rag/compare` | 跨论文对比（主题/论文集合 → 方法对比表） |

**`/api/rag/query` 请求示例**
```json
{
  "query": "Informer 相比 Transformer 在长序列预测上有什么改进？",
  "top_k": 5,
  "stream": false,
  "filters": { "year_gte": 2020, "task": "forecasting", "models": ["Informer"] }
}
```
**响应**
```json
{
  "code": 0, "message": "ok",
  "data": {
    "answer": "……[1][2]",
    "sources": [
      {"paper_id": "…", "title": "Informer…", "section": "Method", "page": 4,
       "snippet": "…", "score": 0.83}
    ]
  }
}
```

---

## 8. 环境与依赖

### 8.1 Python 依赖（追加到 `backend/requirements.txt`）
```
pymupdf==1.24.11
pymilvus==2.4.9
sqlalchemy==2.0.36
pymysql==1.1.1
alembic==1.14.0
rank-bm25==0.2.2
jieba==0.42.1
httpx==0.28.1        # 已有
```

### 8.2 本地嵌入/重排服务（Docker，推荐）
在 `deploy/docker-compose.yml` 增加两个 TEI 服务（CPU 版；有 GPU 可换 gpu 镜像）：

```yaml
  tei-embed:
    image: ghcr.io/huggingface/text-embeddings-inference:cpu-1.6
    command: ["--model-id", "BAAI/bge-m3", "--port", "80"]
    environment:
      HF_ENDPOINT: https://hf-mirror.com
    volumes: ["tei_models:/data"]
    # 仅容器内访问：backend 用 http://tei-embed:80
    healthcheck:
      test: ["CMD-SHELL", "curl -sf http://localhost:80/health || exit 1"]
      interval: 15s
      timeout: 5s
      retries: 10

  tei-rerank:
    image: ghcr.io/huggingface/text-embeddings-inference:cpu-1.6
    command: ["--model-id", "BAAI/bge-reranker-v2-m3", "--port", "80"]
    environment:
      HF_ENDPOINT: https://hf-mirror.com
    volumes: ["tei_models:/data"]
```
> 若 TEI 对你的 BGE-M3 版本不兼容（少见的 tokenizer/多向量问题），退回 **FlagEmbedding 自建微服务**（同一镜像里跑一个 FastAPI，`/embed`、`/rerank`）。首次启动会下载模型（BGE-M3 ≈2.2GB），国内建议 `HF_ENDPOINT=https://hf-mirror.com`。

### 8.3 配置项（`backend/app/config.py` + `.env`）
```env
# Milvus / MySQL（已有）
MILVUS_HOST=milvus
MILVUS_PORT=19530

# 嵌入 / 重排（本地服务）
EMBEDDING_BASE_URL=http://tei-embed:80
EMBEDDING_MODEL=BAAI/bge-m3
EMBEDDING_DIM=1024
RERANK_BASE_URL=http://tei-rerank:80

# 检索参数
RAG_RECALL_K=20
RAG_RERANK_TOP_N=5
RAG_RRF_K=60
CHUNK_SIZE=1000
CHUNK_OVERLAP=150
```

---

## 9. 分阶段任务与排期（MVP ≈ 8–11 人日）

| 阶段 | 任务 | 产出 | 估时 |
| --- | --- | --- | --- |
| **P0 准备** | 建 `docs/`、DB 迁移框架、`.env` 增项、TEI 服务接入 compose | 依赖/迁移可跑，嵌入服务可用 | 0.5–1d |
| **P1 接入与解析** | 上传接口、文件存储、PyMuPDF 解析、元数据抽取、`papers/ingest_jobs` | 上传即解析出结构 | 1.5–2d |
| **P2 切分与入库** | 章节切分、BGE-M3 嵌入、`paper_chunks`、Milvus collection/写索引 | 论文可入库可统计 | 1–1.5d |
| **P3 检索** | dense 检索、BM25、RRF 融合、元数据过滤、BGE-Reranker | `/api/rag/search` 可用 | 1.5–2d |
| **P4 生成与引用** | 提示词模板、带来源回答、`/api/rag/query`（含流式） | 问答带引用 | 1–1.5d |
| **P5 代码知识库** | GitPython 拉仓库、文件/符号切分、`code` 集合入库与检索 | 代码片段可检索 | 1.5–2d |
| **P6 前端与评测** | 知识库页（上传/列表/检索/来源高亮/对比）；小型评测集 | 可演示 + 指标报告 | 1.5–2d |

依赖顺序：P0 → P1 → P2 → P3 → P4；P5、P6 可在 P4 后并行。

---

## 10. 测试与验收标准

### 10.1 样例数据
- 论文：Informer / Autoformer / PatchTST / DLinear 等 PDF ≥10 篇。
- 代码：1 个含 `requirements.txt` 的官方实现仓库。

### 10.2 验收清单
- [ ] 上传 PDF 后自动解析，`title/year/authors/section` 正确（抽样人工核对）。
- [ ] 论文入库后 Milvus 有对应 chunk，数量与 MySQL 一致。
- [ ] `/api/rag/search` 对典型问题返回**相关**片段，且带 `title/section/page`。
- [ ] `/api/rag/query` 回答**带编号引用**，引用可在 `sources` 中定位到原文片段。
- [ ] 元数据过滤（年份/模型/任务）生效。
- [ ] 代码仓库入库后，能用自然语言检索到对应函数/类片段。
- [ ] 检索不到时明确回答“知识库中未找到”，不编造。
- [ ] 删除论文后，MySQL 与 Milvus 数据同步清除。

### 10.3 指标（MVP 基线）
| 指标 | 目标 |
| --- | --- |
| 解析成功率 | ≥ 90%（可解析的标准 PDF） |
| 检索相关性（Top-5 人工抽查） | ≥ 70% 相关 |
| 入库吞吐 | 单篇 ≤ 20s（解析+嵌入+入库） |
| 检索延迟 | Top-5（含重排）≤ 1.5s |

---

## 11. 风险与应对

| 风险 | 影响 | 应对 |
| --- | --- | --- |
| PDF 双栏/扫描件解析差 | 切分错乱 | PyMuPDF 兜底 + 按页；必要时接 GROBID/OCR（后续） |
| 嵌入模型下载慢/失败 | 阻塞 | `HF_ENDPOINT=https://hf-mirror.com`；提前拉模型缓存卷 |
| TEI 不支持 BGE-M3 某些特性 | 阻塞 | 退回 FlagEmbedding 自建服务（dense 1024） |
| Milvus 标量字段 unreleased | 变更后需 release | 明确字段枚举，变更多时重建集合 |
| 大规模 BM25 内存占用 | 性能 | >5 万 chunk 切 MySQL FULLTEXT / Milvus 稀疏 |
| 引用错位 | 可信度 | chunk 保存 page/section；回答仅用检索片段并校验编号 |
| Windows 下中文体编码 | 调试困惑 | 调试用 UTF-8 文件/浏览器；接口统一 UTF-8 |

---

## 12. 交付物
- `backend/app/rag/*`、`backend/app/db/*`、迁移脚本、`/api/papers`、`/api/rag/*`、`/api/repos/*`。
- `deploy/docker-compose.yml` 增加 `tei-embed`、`tei-rerank`。
- 前端知识库页（上传、列表、检索、来源展示、对比）。
- 样例论文/代码与入库脚本、评测报告（Recall@k / MRR）。

---

## 13. 与现有代码的衔接
- **生成**：直接复用 `backend/app/services/llm_client.py`（Anthropic 协议 / OpenCode Go），无需改动；RAG 只负责检索与拼装上下文。
- **配置**：在 `config.py` 增加 §8.3 字段；`.env` 补充本地嵌入地址（不涉及计费）。
- **前端**：`/knowledge` 占位页替换为真实页面；沿用 `src/api/client.ts` 的请求模式（可新增 `rag` 相关方法）。
- **部署**：`docker-compose` 增加 TEI 服务；`backend` 的 `depends_on` 增加 `tei-embed`（`service_started` 即可，启动时重试连接）。

---

## 14. 建议的下一步（可直接开工）
1. **P0/P1**：建表 + 迁移 + 上传/解析接口（先不接 Milvus）。
2. **P2**：接入本地 BGE-M3，落到 Milvus `papers` 集合。
3. **P3/P4**：混合检索 + 重排 + 带引用回答，打通 `/api/rag/query`。
4. **P6**：前端知识库页替换占位。
