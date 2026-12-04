# 模块 2 执行文档：基于 MCP 的外部数据接入与智能分析

> 对应《设计方案》模块 2 与《执行计划》Phase 1 的“模块2”。本文档给出可落地的架构、数据契约、MCP 工具协议、分阶段任务与验收标准，供开发直接执行。

---

## 1. 目标与范围

让 Agent 能接入**真实时间序列数据**，完成“识别结构 → 质量与统计特征分析 → 预处理方案推荐 → 预处理执行与前后对比 → 指标计算”，并保证**所有数值来自真实工具执行**。

1. **多源数据接入**：CSV / Excel / Parquet / NPZ 上传（MVP）；URL 直链（CSV/Parquet）；UCI / OpenML 公开数据集（后续）。
2. **结构自动识别**：时间戳列、目标/特征变量、采样间隔、节点数、列类型。
3. **数据质量与统计特征**：缺失率与缺失分布、异常值（IQR/Z-Score）、重复值、相关性；趋势、周期/季节性（ACF/STL）、非平稳性（ADF/KPSS）。
4. **自适应预处理推荐**：线性/样条插值、异常处理、滤波去噪、标准化、差分；**参数只在训练集拟合**。
5. **预处理效果评估**：输出前后统计对比、可追溯处理链，供后续实验分析。
6. **MCP 标准化**：上述能力封装为 MCP 工具，Agent 通过 MCP 调用；LLM 只做“选工具 + 解释”，**不直接算数**。

### 1.1 设计红线（务必遵守）
- **数值可追溯**：任何统计量/指标必须来自工具真实计算，并落库；LLM 不得口算或编造。
- **参数不泄露**：预处理的标准化/插值等参数只用训练段拟合，评估段不得参与 fit。
- **可复现**：处理链、参数、随机种子、数据哈希全部记录。
- **安全**：只读已注册数据集；路径不越界；`npz` 禁止 `allow_pickle`；限制文件大小与执行时长。

### 1.2 MVP 与后续
- **MVP（本期）**：本地文件上传 → 结构识别 → 一键分析（缺失/异常/相关性/周期/平稳） → LLM 预处理建议 → 执行预处理并下载 → `evaluate_metrics` → `/data` 前端页；Agent 能路由“数据分析”意图。
- **后续**：UCI/OpenML/Kaggle 自动拉取、Celery+Redis 异步长任务、大文件分块/采样、可视化自动出图入库、与模块 4 Reporter 打通。

---

## 2. 现状与关键约束

| 项 | 现状（可直接复用） |
| --- | --- |
| 后端框架 | FastAPI + `{code,message,data}` 统一响应；`api/router.py` 已挂载 `datasets/agent/repro/...` |
| `datasets` 路由 | `backend/app/api/routes/datasets.py` 目前仅 `GET /datasets` 返回空列表，**待实现** |
| 数据层 | SQLAlchemy 2.0 + MySQL；现有 `Paper / IngestJob / PaperChunk / RetrievalLog / PaperInsights`，**需新增数据集相关表** |
| 异步任务 | 模块 1 用 `BackgroundTasks` + 前端轮询（`pending/parsing/embedding/ready/failed`），模块 2 复用同模式 |
| LLM | `backend/app/services/llm_client.py`（OpenCode Go，Anthropic 协议，`deepseek-v4.1-flash`），用于“推荐/解释” |
| 文件存储 | `settings.upload_dir`（容器内 `/app/uploads`）；模块 2 建议子目录 `datasets/` |
| 前端 | `/data` 为 `ModulePlaceholder` 占位页；项目为自研 Vue3（无 Element Plus），需新增数据页与图表 |
| 依赖 | 现有 `requirements.txt` 未含 `pandas/numpy/scipy/statsmodels/mcp`，需新增 |

> 结论：模块 2 = **分析计算（pandas/scipy/statsmodels）+ MCP 工具封装 + FastAPI 路由 + 前端数据页**；LLM 仅负责“选工具/解释/生成建议”，不参与计算。

---

## 3. 总体架构与数据流

```
                     ┌──────────────── 接入 & 分析链路 ────────────────┐
 上传 CSV/Excel/      │                                                       │
 Parquet/NPZ ──► 保存 uploads/datasets ──► MySQL(datasets) ──► 结构识别 ──► schema
 (或 URL 直链)        │                                              │         │
                     │                        ┌──────── 分析工具（真实计算）┘
                     │                        ▼
                     │  missing / outliers / correlation / periodicity / stationarity
                     │                        │
                     │                        ▼  dataset_analyses(JSON 落库)
                     │  LLM 读分析结果 ──► 预处理建议(步骤+理由) ──► 用户确认
                     │                        │
                     │                        ▼
                     │  preprocess_data ──► processed 文件 + 处理链 + 前后统计
                     └───────────────────────────────────────────────────────┘

          ┌──────────── MCP 调用链路（Agent）────────────┐
 Agent/Planner ──MCP client(stdio)──► timeseries_data MCP Server ──► 上述同一套分析函数
   (LLM 选工具)          JSON-RPC         (7 个 tools)              (真实计算, 返回 JSON)
          └──────────────────────────────────────────────┘
```

**实现原则（单一实现、两个入口）**
- 核心计算写在 `backend/app/analysis/timeseries.py`（纯函数，输入 DataFrame/路径，输出可 JSON 序列化结果）。
- MCP Server 只做**薄封装**：参数校验 → 调分析函数 → 返回 JSON。
- REST 路由（给前端）直接调用分析函数（低延迟）；**Agent 路径走 MCP client → 同一函数**，以证明 MCP 真实可用。
- 后续可把 REST 也统一收口到 MCP（演进项，不影响本期）。

---

## 4. 技术选型

| 能力 | 选型 | 说明 |
| --- | --- | --- |
| 数据读取 | **pandas** + `openpyxl`(xlsx) + `pyarrow`(parquet) + numpy(npz) | 统一转 DataFrame/长表 |
| 统计/信号 | **numpy / scipy** | ACF、FFT、插值、滤波(savgol) |
| 时序分解/检验 | **statsmodels** | STL、ADF、KPSS |
| MCP | **官方 `mcp` Python SDK（FastMCP）** | stdio 传输；工具自动生成 JSON Schema |
| 异步 | FastAPI `BackgroundTasks`（MVP） | 状态轮询；后续 Celery+Redis |
| 存储 | MySQL + 本地文件 | 元数据/结果 JSON 入库；数据与产物存文件 |
| LLM | 现有 `LLMClient` | 生成预处理建议/解释，不计算 |
| 前端图表 | **ECharts**（推荐） | 缺失热力、ACF 曲线、相关性矩阵、前后对比 |
| 前端框架 | 复用现有 Vue3 + 设计 token | 新增 `/data` 页，沿用表格/卡片/状态样式 |

---

## 5. 数据契约

### 5.1 MySQL 表结构（SQLAlchemy 模型 + 幂等迁移）

```sql
-- 数据集
CREATE TABLE datasets (
  id           VARCHAR(64) PRIMARY KEY,          -- uuid
  name         VARCHAR(255) NOT NULL DEFAULT '',
  filename     VARCHAR(512) NOT NULL,
  format       VARCHAR(16)  NOT NULL,            -- csv/xlsx/parquet/npz/url
  path         VARCHAR(1024) NOT NULL,           -- 原始文件
  size_bytes   BIGINT       NOT NULL DEFAULT 0,
  content_hash VARCHAR(64)  NULL,                -- sha256 去重
  time_col     VARCHAR(128) NULL,
  target_cols  JSON         NULL,
  schema       JSON         NULL,                -- 列/dtype/形状/采样间隔/节点数
  status       VARCHAR(32)  NOT NULL DEFAULT 'pending', -- pending/parsing/ready/failed
  error        TEXT         NULL,
  meta         JSON         NULL,
  created_at   DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- 分析结果（一次分析可多项）
CREATE TABLE dataset_analyses (
  id         VARCHAR(64) PRIMARY KEY,
  dataset_id VARCHAR(64) NOT NULL,
  kind       VARCHAR(32) NOT NULL,   -- summary/missing/outliers/correlation/periodicity/stationarity
  status     VARCHAR(32) NOT NULL DEFAULT 'pending', -- pending/running/succeeded/failed
  result     JSON NULL,              -- 真实计算结果
  error      TEXT NULL,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  INDEX (dataset_id)
);

-- 预处理运行
CREATE TABLE dataset_preprocess_runs (
  id           VARCHAR(64) PRIMARY KEY,
  dataset_id   VARCHAR(64) NOT NULL,
  steps        JSON NOT NULL,        -- [{method, columns, params}]
  applied      JSON NULL,            -- 训练集拟合后的实际参数
  train_ratio  FLOAT NOT NULL DEFAULT 0.8,
  output_path  VARCHAR(1024) NULL,
  before_stats JSON NULL,
  after_stats  JSON NULL,
  status       VARCHAR(32) NOT NULL DEFAULT 'pending',
  error        TEXT NULL,
  created_at   DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  INDEX (dataset_id)
);

-- 指标运行（也供模块 4 复用）
CREATE TABLE dataset_metric_runs (
  id         VARCHAR(64) PRIMARY KEY,
  dataset_id VARCHAR(64) NULL,
  metrics    JSON NOT NULL,          -- {mae,rmse,mape,r2,per_horizon}
  meta       JSON NULL,              -- 输入文件、horizon 等
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
);
```

> 迁移沿用模块 1 的 `ensure_*_columns()` 幂等风格；建表放在 `init_db()`（`create_all`）+ 必要列补丁。

### 5.2 MCP 工具契约（对齐《执行计划》6.3，并细化）

所有工具返回 `{ ok: bool, error?: string, data: ... }`；`dataset_ref` 一律为 **已注册 `dataset_id`**（不接受任意路径）。

| Tool | 入参 | 出参（data 要点） |
| --- | --- | --- |
| `load_dataset` | `dataset_id` | `schema{columns,dtypes,shape,time_col,target_cols,interval,nodes}`, `preview[]`, `warnings[]` |
| `analyze_missing` | `dataset_id` | `overall_rate`, `by_column{missing,rate,longest_gap,position_ratio}`, `missing_runs[]` |
| `detect_outliers` | `dataset_id`, `method`(iqr/zscore), `threshold?` | `by_column{count,indices[],method}`, `total` |
| `analyze_correlation` | `dataset_id`, `method`(pearson/spearman) | `columns[]`, `matrix[][]` |
| `analyze_periodicity` | `dataset_id`, `columns[]?`, `max_lag?` | `acf/pacf`, `dominant_periods[]`, `seasonality_strength` |
| `analyze_stationarity` | `dataset_id`, `columns[]?` | `adf_pvalue`, `kpss_pvalue`, `conclusion`(stationary/…), `differencing_suggested` |
| `preprocess_data` | `dataset_id`, `steps[]`, `train_ratio?`, `output_format?` | `output_path`, `applied_params`, `before_stats`, `after_stats`, `chain` |
| `evaluate_metrics` | `y_true`, `y_pred`（数组/文件路径二选一）, `metrics[]` | `mae,rmse,mape,r2`, `per_horizon?` |

预处理 `steps` 结构（顺序执行）：
```json
[
  {"method": "impute",  "columns": ["OT"], "params": {"strategy": "linear"}},
  {"method": "clip_outliers", "columns": ["*"], "params": {"method": "iqr", "k": 1.5}},
  {"method": "smooth",  "columns": ["OT"], "params": {"strategy": "savgol", "window": 7}},
  {"method": "normalize", "columns": ["*"], "params": {"strategy": "zscore"}},
  {"method": "difference", "columns": ["*"], "params": {"order": 1}}
]
```

### 5.3 REST 接口（挂到现有 `datasets` router）

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| POST | `/api/datasets/upload` | multipart 文件 + `name?`；sha256 去重；后台结构识别 |
| GET | `/api/datasets` | 列表（id/name/format/size/status/schema 摘要） |
| GET | `/api/datasets/{id}` | 详情 + `schema` + 最近分析摘要 |
| GET | `/api/datasets/{id}/preview?rows=50` | 预览（前 N 行） |
| POST | `/api/datasets/{id}/analyze` | body `{kinds:[...]}`，后台执行，返回 `pending` |
| GET | `/api/datasets/{id}/analyses` | 各类分析结果（最新一条） |
| POST | `/api/datasets/{id}/preprocess` | body `{steps, train_ratio?}`，后台执行 |
| GET | `/api/datasets/{id}/preprocess/{run_id}` | 状态 + 前后统计 |
| GET | `/api/datasets/{id}/download?run_id=` | 下载处理后文件 |
| POST | `/api/datasets/{id}/recommend` | LLM 基于分析结果产出预处理建议（步骤+理由） |
| DELETE | `/api/datasets/{id}` | 删除数据集与产物 |

命名沿用 `{code:0,message:"ok",data:{...}}`。

---

## 6. 关键实现要点

### 6.1 结构自动识别
- 读取为 DataFrame：CSV（`sep` 自动/`utf-8` 回退 gbk）、Excel（`openpyxl`，可选 sheet）、Parquet（`pyarrow`）、NPZ（`allow_pickle=False`，取 `data/arr_0`）。
- 时间列：列名含 `time/date/日期`，或可解析为 datetime 且单调；否则用 `RangeIndex` 并标注。
- 目标/特征：数值列；若为宽表（多列数值）→ `nodes = 数值列数`；长表（`timestamp,node,value`）→ 识别 node 维度。
- 采样间隔：datetime 的中位差分；输出 `interval_seconds` 与 `regular: bool`。
- 落 `datasets.schema`。

### 6.2 分析工具（真实计算）
- **缺失**：每列 `missing_count/rate`、最长连续缺失、缺失位置分布（头/中/尾占比）、缺失区间。
- **异常**：IQR（`Q1-1.5IQR / Q3+1.5IQR`）与 Z-Score（`|z|>3` 或自定义）；返回计数 + 前若干索引。
- **相关性**：Pearson/Spearman 矩阵（数值列）。
- **周期**：先重采样到规则频率；`acf/pacf`（lag 上限可配）；FFT 主峰 + 自相关峰得 `dominant_periods`；STL 得 `seasonality_strength`。
- **平稳**：ADF 与 KPSS 同时给出 `p_value` 与结论（ADF 拒绝 + KPSS 不拒绝 → 平稳）；非平稳给出差分阶建议。

### 6.3 预处理（可追溯、防泄露）
- 统一流程：`train` 段（前 `train_ratio`）拟合参数（均值/方差、IQR 边界、插值基线），再对全量应用；`applied` 记录实际参数。
- 支持：`impute(linear/spline/ffill)`、`clip_outliers(iqr/zscore)`、`smooth(moving_avg/savgol)`、`normalize(zscore/minmax)`、`difference(order)`。
- 输出 `uploads/datasets/{id}/processed/{run_id}.{csv|parquet}`，并计算前后统计（缺失率、均值、方差、极值）写入 `before_stats/after_stats`。
- 步骤顺序即执行顺序；每步记录 `method/columns/params/统计变化`。

### 6.4 指标
- `evaluate_metrics(y_true, y_pred, metrics)`：支持一维或多维（`[T]` 或 `[T,H]`）；计算 MAE/RMSE/MAPE/R²；二维时输出 `per_horizon`。输入可为文件路径（csv/npz/npy）或数组。

### 6.5 安全与限额
- 仅允许已注册 `dataset_id`；文件路径由服务端拼装，禁止外部传入路径。
- 允许格式白名单；单文件大小上限（复用/新增 `max_dataset_mb`）；解析异常转 `failed` 并记录 `error`。
- 分析/预处理设超时（后台线程 `ThreadPoolExecutor` 或记录耗时 + 上限）；超大文件先采样/截断并标注 `warnings`。
- NPZ `allow_pickle=False`；Excel 只读；不执行任何用户代码。

---

## 7. MCP 集成与 Agent 路由

### 7.1 MCP Server（stdio）
- 位置：`backend/app/mcp_servers/timeseries_data/server.py`（`FastMCP("timeseries-data")`）。
- 7 个工具用 `@mcp.tool()` 注册，内部调用 `app.analysis.timeseries.*`；参数用 pydantic/类型注解自动生成 Schema。
- 启动：`python -m app.mcp_servers.timeseries_data.server`（stdio），由后端 MCP client 拉起。
- Docker：MCP server 代码与依赖已包含在后端镜像；stdio 子进程在容器内运行。后续可切换 `streamable-http` 独立服务。

### 7.2 MCP Client（后端内部）
- `backend/app/mcp_client/client.py`：用 `mcp` 的 `stdio_client` 建立会话，提供 `await call(tool, args) -> dict`；带超时、错误映射。
- 供 Agent/路由调用；REST 直接调分析函数（见 §3 原则）。

### 7.3 Agent 路由（MVP 最小实现）
- 入口：在 `/api/chat` 或新增 `POST /api/agent/data`。
- 流程：意图分类（关键词 + LLM 兜底）→ 若“数据分析”且有 `dataset_id`：按问题选出必要工具（如“缺失”→`analyze_missing`）→ 通过 **MCP client** 调用 → 用返回 JSON 让 LLM **仅解释**（引用数值）。
- 本期不引入完整 LangGraph；预留与《执行计划》6.4 一致的 `ResearchState` 字段（`dataset_id/data_profile/preprocess_plan`），模块 3/4 再统一编排。

---

## 8. 前端设计（`/data`）

沿用现有设计系统（浅色、青绿 `--color-accent`、卡片/表格/状态、token）。

- **接入区**：拖拽/选择上传（csv/xlsx/parquet/npz），可选填时间列/目标列；上传后显示解析进度（轮询 `status`）。
- **数据集列表**：名称 / 格式 / 大小 / 状态 / 采样间隔；点开详情。
- **详情页**：
  - schema 表（列、类型、缺失、样例）、行数/形状；
  - 分析卡片：缺失（比率+分布）、异常（计数）、相关性（热力）、周期（ACF 曲线）、平稳（ADF/KPSS 结论）；
  - **预处理建议**（LLM）→ 可编辑步骤 → 执行 → 前后对比 + 下载；
  - “问数据”入口（复用 §7.3）。
- **状态**：空/加载/失败/成功四态齐全；大文件分页/采样展示。
- **图表**：ECharts（缺失热力、ACF 折线、相关性矩阵、前后对比）；若时间紧，MVP 先用手绘 SVG 出缺失条形与 ACF 折线。

---

## 9. 分阶段任务（含预估）

> 人力编号沿用《执行计划》：A=后端/Agent，C=前端。

### P0 基座（约 2–3 人日）
- [ ] 新增依赖：`pandas numpy scipy statsmodels openpyxl pyarrow mcp`；重建后端镜像。
- [ ] `db/models.py` 增 `Dataset/DatasetAnalysis/PreprocessRun/MetricRun`；`init_db` 建表 + 幂等补丁。
- [ ] 配置项：`dataset_dir`、`max_dataset_mb`、`allowed_formats`、`analysis_timeout`、`mcp_transport`。
- [ ] `app/analysis/timeseries.py` 骨架 + `load_dataframe(path, format)` + 结构识别。
- [ ] `datasets.py`：`upload / list / get / preview / delete` 跑通；前端能上传并看到列表。
- [ ] 单元测试：结构识别 + 读取 4 种格式。

### P1 基础分析（约 2–3 人日）
- [ ] `analyze_missing`、`detect_outliers`、`analyze_correlation`、`summary`。
- [ ] `POST /datasets/{id}/analyze` + `GET /datasets/{id}/analyses`（后台 + 轮询）。
- [ ] 结果落 `dataset_analyses`；单元测试已知输入→已知输出。

### P2 时序特征（约 2–3 人日）
- [ ] `analyze_periodicity`（ACF/PACF/FFT/STL）。
- [ ] `analyze_stationarity`（ADF/KPSS + 结论）。
- [ ] 大序列采样保护；测试含周期/非平稳合成序列。

### P3 预处理（约 3–4 人日）
- [ ] `preprocess_data` 五类步骤 + 训练集拟合 + 处理链记录。
- [ ] 前后统计 + 产物下载接口。
- [ ] 测试：无泄露（评估段均值不参与 fit）、幂等/可复现。

### P4 指标（约 1 人日）
- [ ] `evaluate_metrics`（一维/多维、per_horizon）；复用给模块 4。

### P5 MCP 封装与 Agent 路由（约 2–3 人日）
- [ ] `mcp_servers/timeseries_data/server.py`（7 tools）；`mcp_client` 调用链路打通。
- [ ] `POST /datasets/{id}/recommend`（LLM 建议，数值来自工具）。
- [ ] 最小意图路由（“数据分析”走 MCP）；`ResearchState` 占位字段。
- [ ] 测试：MCP call 返回与直调一致。

### P6 前端 `/data`（C，约 4–6 人日）
- [ ] 上传/列表/详情/schema/预览；状态四态。
- [ ] 分析卡片 + 图表（ECharts 或 SVG）。
- [ ] 预处理建议编辑器 + 执行 + 前后对比 + 下载。
- [ ] 与 `/api` 联调；移动端可用。

### P7 验收与文档（约 1 人日）
- [ ] 端到端：上传 → 分析 → 建议 → 预处理 → 下载 → 指标。
- [ ] 更新 README/本执行文档“已实现”状态；补测试与截图证据。

---

## 10. 验收标准（对应里程碑 M2）

**功能**
- [ ] 支持 CSV/Excel/Parquet/NPZ 上传并自动识别时间列、目标列、采样间隔、节点数。
- [ ] 分析报告字段齐全（缺失/异常/相关/周期/平稳），数值与工具重算一致。
- [ ] 预处理步骤可配置；参数训练集拟合；产出可下载文件 + 前后统计。
- [ ] `evaluate_metrics` 正确（合成数据校验）。
- [ ] Agent 能识别“数据分析”意图并经 **MCP** 调用工具、返回基于真实数值的解释。

**质量**
- [ ] 单元测试覆盖核心工具（已知输入→已知输出）。
- [ ] 大文件/异常文件不崩溃、有 `failed` 状态与原因。
- [ ] 无路径越界、无任意代码执行、`npz` 安全加载。
- [ ] `vue-tsc` 通过；前端四态齐全、无控制台报错/横向溢出。

**可追溯**
- [ ] 每个分析/预处理结果记录 `dataset_id`、参数、时间、产物路径；处理链可回放。

---

## 11. 测试策略

| 层级 | 内容 |
| --- | --- |
| 单元 | 结构识别、缺失/异常/周期/平稳、指标、预处理训练集拟合与可复现 |
| 接口 | 上传→分析→预处理→下载→指标全链路；错误与超时分支 |
| MCP | 工具 Schema 正确；`mcp_client.call` 与直调结果一致；错误映射 |
| 前端 | 上传/轮询/图表渲染/下载；空/错/大文件 |
| 数据 | 合成已知周期/趋势/缺失/异常序列，断言统计量 |

---

## 12. 风险与对策

| 风险 | 对策 |
| --- | --- |
| `mcp` SDK 与现有 pydantic/fastapi 版本冲突 | P0 先最小集成验证；锁定版本；失败则改用 `mcp` 独立虚拟环境/子进程 |
| Docker 内 stdio 子进程路径/环境 | server 用 `python -m` 模块启动；WORKDIR 固定；健康自检 `list_tools` |
| 大文件内存/timeout | 上传限额 + 采样/截断 + 后台执行 + 超时；后续 Celery |
| statsmodels 构建/镜像变大 | 使用 wheel；只引入必要子模块；镜像分层 |
| Excel/Parquet 依赖缺失 | 显式加入 `openpyxl/pyarrow`；测试多格式 |
| 数据泄露（预处理） | 强制 train fit；测试断言；记录 applied 参数 |
| 不可复现 | 记录哈希/种子/处理链；同输入同输出测试 |
| 公开数据集鉴权（Kaggle） | 本期不做；OpenML/UCI 后续且需 key 时说明 |

---

## 13. 依赖与配置补充

**后端 `requirements.txt` 新增**：`pandas`、`numpy`、`scipy`、`statsmodels`、`openpyxl`、`pyarrow`、`mcp`。

**`config.py` 新增**
```python
dataset_dir: str = "/app/uploads/datasets"
max_dataset_mb: int = 200
allowed_dataset_formats: str = "csv,xlsx,parquet,npz"
analysis_timeout: float = 300.0
analysis_max_rows: int = 2_000_000
mcp_transport: str = "stdio"          # stdio | streamable-http
mcp_server_cmd: str = "python -m app.mcp_servers.timeseries_data.server"
```

**前端**：`echarts`（`npm i echarts`；如需 Vue 封装可加 `vue-echarts`）。

---

## 14. 待确认决策（已给默认建议）

1. **数据源范围**：MVP 仅“本地文件 + URL 直链”；UCI/OpenML/Kaggle 延后。（建议：是）
2. **MCP 传输**：stdio 内嵌在后端镜像；后续可拆 SSE/HTTP 独立服务。（建议：stdio）
3. **前端图表**：ECharts；若排期紧先手绘 SVG。（建议：ECharts）
4. **Agent 编排**：本期“意图分类 + 确定性工具流水线”，不引入完整 LangGraph；预留 `ResearchState`。（建议：是）
5. **预处理实现**：自研 pandas/scipy（可控可记录），不引入 sktime。（建议：自研）
6. **分析执行方式**：REST 直调函数 + Agent 走 MCP（单一实现两入口）；是否要求 REST 也强制走 MCP？（建议：否，REST 直调以保体验）

---

## 15. 下一步

确认上面 6 个决策后，从 **P0** 开始：加依赖 → 建表 → `datasets` 上传/列表 → 结构识别，先把“能上传、能识别、能看到”跑通，再逐项上分析工具与 MCP 封装。

> 复用模块 1 的成熟模式：`{code,message,data}` 响应、`BackgroundTasks` + 轮询状态、`upload_dir` 文件存储、设计 token 前端样式。
