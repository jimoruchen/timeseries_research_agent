# TS-Researcher · 面向时间序列预测的科研辅助 Agent

面向时间序列预测科研工作的智能辅助 Agent 系统，覆盖科研知识检索、数据分析、文献调研、实验复现、结果分析与经验沉淀。系统以云端大模型为核心推理引擎，强调 **真实工具执行**：指标、统计与训练结果必须来自真实程序执行，不由大模型编造。

> 本仓库当前处于 **基座 + 界面 + 对话 + 论文知识库(MVP)** 阶段：可运行、可对话、可上传论文并基于检索带来源问答，Docker 一键部署；其余科研模块逐步实现中。

---

## 当前进度

### 已实现
- **前端工作台界面**（Vue3 + TS + Vite）
  - 左侧导航：对话 / 工作台 / 知识库 / 实验记录 / 经验中心 / 设置
  - 工作台首页：问候区、提问框、快捷入口、6 张功能卡片、最近任务
  - **可用的对话功能**：输入后流式（SSE）返回，用户/助手气泡渲染，多轮 `session_id`
  - 后端连接状态指示、各模块占位页
- **后端基座**（FastAPI）
  - 系统接口：`/api/health`、`/api/modules`
  - 对话接口：`POST /api/chat`（支持流式与非流式）
  - LLM 客户端：对接 **Anthropic Messages 协议**（OpenCode Go 通道，模型 `deepseek-v4.1-flash`），配置通过环境变量注入
  - **模块1 论文知识库（MVP）**：PDF 上传 → PyMuPDF 解析 → 切分 → 本地 BGE-M3 向量化 → Milvus 入库；`/api/rag/search`、`/api/rag/query` 混合检索（向量+BM25+RRF）并返回带来源回答
  - 其余科研模块 API 占位（返回空列表）
- **Docker 部署**
  - `frontend`(Nginx) + `backend`(Uvicorn) + `MySQL` + `Milvus`(含 etcd、MinIO)
  - 健康检查、启动顺序、数据卷持久化
  - Nginx 反向代理 `/api`，SSE 关闭缓冲，静态资源缓存策略
  - 一键启动脚本 `start.bat` / `start.sh`

### 规划中（占位）
| 模块 | 状态 |
| --- | --- |
| RAG 时序知识库（论文解析/向量化/检索） | **已实现（MVP）** |
| MCP 数据分析（缺失/异常/周期/平稳/预处理） | 占位 |
| 文献综述与开题报告辅助 | 占位 |
| Reporter 实验分析与报告生成 | 占位 |
| 科研经验学习与沉淀 | 占位 |
| 环境感知与交互式代码复现 | 占位 |

尚未实现：代码知识库、跨论文知识图谱、LangGraph 多智能体编排、其余五大模块的真实数据处理与实验计算。

---

## 技术栈

| 层 | 选型 |
| --- | --- |
| 前端 | Vue 3、TypeScript、Vite、Vue Router（自绘 SVG 图标 + 原生 CSS） |
| 后端 | Python 3.11、FastAPI、Uvicorn、httpx、pydantic-settings |
| LLM | 云端 API（Anthropic Messages 协议；模型 `deepseek-v4.1-flash`） |
| 关系型数据库 | MySQL 8.0（论文/片段/任务表已建） |
| 向量数据库 | Milvus 2.4（`papers` 集合，BGE-M3 1024 维） |
| 嵌入模型 | BGE-M3（本地 TEI 服务，CPU） |
| 部署 | Docker、Docker Compose、Nginx |

---

## 目录结构

```
.
├── backend/                     # FastAPI 后端
│   ├── app/
│   │   ├── api/routes/          # health, modules, chat, 各模块占位路由
│   │   ├── services/            # llm_client（Anthropic 协议客户端）
│   │   ├── config.py            # 配置（含 LLM / DB 连接项）
│   │   └── main.py
│   ├── requirements.txt
│   ├── .env.example             # 环境变量模板（复制为 .env）
│   └── Dockerfile
├── frontend/                    # Vue3 前端
│   ├── src/                     # views / components / api / router / styles
│   ├── nginx.conf               # 反代 /api、SSE 不缓冲、缓存策略
│   └── Dockerfile
├── deploy/
│   ├── docker-compose.yml       # 全部服务的编排
│   └── .env.example             # 端口 / 数据库密码（可选）
├── start.bat / start.sh         # 一键启动脚本
├── 面向时间序列预测的科研辅助Agent系统设计方案.md
└── 项目执行计划.md
```

---

## 快速开始（Docker，推荐）

### 前置条件
- 已安装并**启动** [Docker Desktop](https://www.docker.com/products/docker-desktop/)（含 Docker Compose v2）。
- 首次构建需联网（拉取基础镜像、安装依赖）。

### 1. 配置 LLM 密钥
```bash
cp backend/.env.example backend/.env
# 编辑 backend/.env，填入你的 LLM_API_KEY 等
```
`backend/.env` 已在 `.gitignore` 中，不会被提交，也不会打进镜像（经 `env_file` 在运行时注入）。

### 准备嵌入模型（首次一次）
知识库使用本地 **BGE-M3** 生成向量（自建，不消耗外部额度）。模型约 2.2GB，**不随仓库分发**（`deploy/models/` 已在 `.gitignore`）。首次运行前下载到 `deploy/models/bge-m3`：

```bash
cd backend && uv pip install huggingface_hub && cd ..
HF_ENDPOINT=https://hf-mirror.com backend/.venv/Scripts/python -c "from huggingface_hub import snapshot_download; snapshot_download('BAAI/bge-m3', local_dir=r'deploy/models/bge-m3')"
```

> 若本机无 `backend/.venv`，用任意 Python 环境安装 `huggingface_hub` 执行即可；`tei-embed` 会从 `./models/bge-m3` 直接加载。

### 2. 启动
```bash
# 方式一：脚本
start.bat            # Windows 双击
./start.sh           # macOS / Linux

# 方式二：命令
docker compose -f deploy/docker-compose.yml up -d --build
```

### 3. 访问
| 地址 | 说明 |
| --- | --- |
| http://localhost | 前端工作台 |
| http://localhost/api/health | 健康检查 |
| http://localhost:8000/docs | 后端 Swagger 文档 |

### 4. 关闭 / 运维
```bash
# 查看状态
docker compose -f deploy/docker-compose.yml ps

# 查看日志（-f 持续输出）
docker compose -f deploy/docker-compose.yml logs -f backend
docker compose -f deploy/docker-compose.yml logs -f frontend

# 停止（保留数据）
docker compose -f deploy/docker-compose.yml down

# 停止并删除数据卷（清空数据库/向量库，慎用）
docker compose -f deploy/docker-compose.yml down -v

# 代码更新后重建并重启
docker compose -f deploy/docker-compose.yml up -d --build
```

---

## 配置说明

### LLM（`backend/.env`）
```env
LLM_BASE_URL=https://opencode.ai/inference/go/anthropic   # Anthropic 兼容网关
LLM_API_KEY=<your-key>                                     # 请勿提交
LLM_MODEL=deepseek-v4.1-flash
LLM_MAX_TOKENS=2048
LLM_PLUGIN_HEADER=opencode-console/0.1.16
```
> 当前 LLM 客户端按 **Anthropic Messages 协议** 调用；若改用其他服务商，需要相应的协议适配。

### 端口 / 数据库（`deploy/.env`，可选）
不创建也会用默认值。可复制 `deploy/.env.example` 调整：
```env
FRONTEND_PORT=80
BACKEND_PORT=8000
MYSQL_PORT=3306
MILVUS_PORT=19530
MYSQL_ROOT_PASSWORD=rootpass
MYSQL_DATABASE=ts_researcher
MYSQL_USER=tsr
MYSQL_PASSWORD=tsrpass
```

---

## API 一览

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/api/health` | 健康检查 |
| GET | `/api/modules` | 六大模块元数据 |
| POST | `/api/chat` | 对话（默认流式 SSE；`stream:false` 为非流式） |
| GET | `/api/papers` | 论文列表（占位） |
| GET | `/api/datasets` | 数据集列表（占位） |
| GET | `/api/repro/cases` | 复现案例列表（占位） |
| GET | `/api/experiments` | 实验列表（占位） |
| GET | `/api/experiences` | 经验列表（占位） |
| GET | `/api/agent/runs` | Agent 运行记录（占位） |

**对话示例**
```bash
# 流式（SSE：session_id / delta / done）
curl -N -X POST http://localhost/api/chat \
  -H "Content-Type: application/json" \
  -d '{"messages":[{"role":"user","content":"hello"}],"stream":true}'
```
> Windows 命令行直接传中文可能因本地编码导致解析失败，建议改用浏览器测试，或用 UTF-8 文件配合 `--data-binary @body.json`。

---

## 本地开发（可选，不使用 Docker）

**前端**
```bash
cd frontend
npm install
npm run dev          # http://localhost:5173 ，已配置 /api 代理到 8000
```

**后端**（需 Python 3.11；本机若用 uv 可自行创建虚拟环境）
```bash
cd backend
cp .env.example .env      # 填入 LLM_API_KEY
python -m venv .venv
# Windows: .venv\Scripts\activate ；macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```

---

## 常见问题

**1. 构建时报 `failed to resolve source metadata ... unexpected EOF`**
访问 Docker Hub 网络不稳定导致基础镜像拉取失败。可改用国内镜像拉取后打回标准标签：
```bash
for img in python:3.11-slim node:20-alpine nginx:alpine; do
  docker pull docker.m.daocloud.io/library/$img
  docker tag docker.m.daocloud.io/library/$img $img
done
```
数据层镜像（MySQL / Milvus / etcd / MinIO）通常已在本地缓存。

**2. 更新后页面还是旧版**
浏览器缓存了旧的 `index.html`。请 **强制刷新**（`Ctrl+Shift+R`）或用无痕窗口；并确认访问的是 `http://localhost`（端口 80），而不是旧的 dev server（5173）。

**3. 端口被占用**
在 `deploy/.env` 中修改 `FRONTEND_PORT` / `BACKEND_PORT` / `MYSQL_PORT` / `MILVUS_PORT` 后重启。

**4. `docker` 命令报连接失败**
请先启动 Docker Desktop。

---

## 安全说明
- `backend/.env`（含 API Key）已被 `.gitignore` 忽略，不会提交到仓库，也不会打包进镜像。
- 请勿将密钥写入前端代码或提交到 Git；若密钥曾泄露，请及时轮换。
