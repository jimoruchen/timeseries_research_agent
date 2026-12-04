# TS-Researcher 设计系统

> 最后更新：2026-12-04 · 技术栈：Vue 3 + Vite · 主要平台：Web（桌面优先，移动降级）
> 本文件是视觉与交互的唯一事实来源。改样式前先读，改完同步。

## 1. 视觉方向

- 产品定位与受众：时间序列预测方向的科研辅助工作台，服务研究生 / 研究人员，桌面长时段使用。
- 三个关键词：中性纸白、排版分层、克制动效。
- 明确的非目标：不做每页同一套三列卡片网格、不用粉彩 tint + 发光 + 毛玻璃堆层级、不做模板化 Hero。
- 层级靠排版与留白建立；一处强调色承担主操作与选中，不靠装饰。

## 2. 令牌（唯一来源：`frontend/src/styles/tokens.css`）

三层：primitive（`--gray-*`/`--blue-*`）→ semantic（`--color-*`）→ 组件只引用 semantic。
`main.ts` 先导入 `tokens.css` 再导入 `global.css`。

### 颜色

| 语义 | 亮色 | 用途 |
|---|---|---|
| `--color-bg` | `#f7f8fa` | 页面背景 |
| `--color-surface` | `#ffffff` | 卡片 / 面板 |
| `--color-surface-muted` | `#f2f5fa` | 次级表面、图标底 |
| `--color-surface-subtle` | `#fbfcfe` | 行 hover、内嵌块 |
| `--color-text` | `#1f2329` | 正文（15.8:1） |
| `--color-text-muted` | `#6a6f78` | 次要信息（4.8:1） |
| `--color-text-subtle` | `#6b7280` | 第三级（4.6:1） |
| `--color-border` | `#eceef2` | 发丝分割 / 描边 |
| `--color-accent` | `#0f766e` | 主操作 / 选中 / 链接（5.47:1） |
| `--color-accent-soft` | `#e7f5f2` | 强调底、图标底 |
| `--color-success` | `#166b45` | 成功文本（5.9:1 on soft） |
| `--color-danger` | `#e5533d` / `--color-danger-strong:#c0392b` | 错误 / 破坏性 |
| `--color-focus` | `#0f766e` | 焦点环 |

### 字体与间距

- 字族：`--font-ui`（Inter / PingFang SC / 系统栈）。
- 字号阶梯 `--fs-1..8`：12 / 13 / 14 / 15 / 18 / 22 / 26 / 32。
- 行高：`--lh-tight 1.25` / `--lh-normal 1.5` / `--lh-relaxed 1.7`。
- 间距阶梯（4 基数）`--space-1..8`：4 / 8 / 12 / 16 / 24 / 32 / 48 / 64。
- 圆角 `--radius-sm 8` / `--radius-md 12` / `--radius-lg 16` / `--radius-pill 999`。
- 阴影 `--shadow-sm` / `--shadow-md`（层级绑定，不随手加；卡片默认 `--shadow-sm`）。
- 数字用 `.tabular`（`font-variant-numeric: tabular-nums`）避免跳动。

### 动效

见 `docs/motion-guidelines.md`；令牌在 `tokens.css` `--motion-*`，组件只引用，不写字面量时长。
时长：click 120 / fade 160 / state 200 / reorder 280 / tabs 280 / overlay 320 / nav 380 / shared 500 ms。
缓动：`--motion-ease-out cubic-bezier(.2,0,0,1)`、展开 `.32,.72,0,1`、退出 `.4,0,1,1`。只动 `transform`/`opacity`/`border-color`。

## 3. 组件

| 组件 | 变体 | 状态 | 文件 |
|---|---|---|---|
| 侧栏导航 | 分组项 / 底部设置 | hover / active / focus-visible | `components/Sidebar.vue` |
| 功能卡 | 统一强调图标（无粉彩 tint） | hover（border + translateY） | `views/ChatView.vue` |
| 输入框 / 文本域 | `.field` / `.ask-input` | focus（accent border） | 各视图 |
| 状态标签 | ready / failed / pending | — | `views/KnowledgeView.vue` |
| 问答日志 | 折叠条目 | open / asking | `views/KnowledgeView.vue` |

规则：同类控件只允许一个实现；组件内禁止颜色 / 时长 / 圆角字面量，只用 token。

## 4. 页面骨架

- 侧栏固定 208px，主区滚动；内容最大宽度 1040–1080px 居中。
- 桌面优先；≤820px 侧栏折为横向顶栏，卡片列降为单列。

## 5. 无障碍

- 正文 ≥4.5:1，大字号 ≥3:1，图标/边框非文本 ≥3:1（见上表实测值）。
- `:focus-visible` 2px 焦点环，`--color-focus`。
- `prefers-reduced-motion: reduce` 下动画/过渡归零（`global.css`）。
- 触控目标移动端 ≥44px。

## 6. 禁止事项

- 无理由渐变、发光、毛玻璃、装饰动画。
- 每页同一套卡片网格 / 模板化 Hero / 粉彩 tint 堆层级。
- 组件内硬编码颜色/时长/圆角、`transition: all`、对布局属性做过渡。
- 引入与现有体系冲突的第二个 UI 库（需先确认）。
