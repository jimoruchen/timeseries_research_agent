# timeseries_research_agent 设计决策记录

> 最后更新：2026-12-04
> 目的：避免重复推荐同一案例、记录取舍依据、支持回退。

| 日期 | 位置 | 采用的模式/案例 | 来源 | 决定 | 原因 | 状态 |
|---|---|---|---|---|---|---|
| 2026-12-04 | `src/styles/tokens.css` | 三层 token（primitive→semantic） | interface-craft design-system.md | 采用 | 消除 51 处硬编码色/散落时长；改主题只改一处 | 已落地 |
| 2026-12-04 | `views/ChatView.vue` | 移除 5 套粉彩 tint，功能卡统一强调图标 | interface-craft audit.md「去 AI 味」 | 采用 | 粉彩卡片是模板化表现，层级应靠排版/留白 | 已落地 |
| 2026-12-04 | 全局 | `--motion-*` 动效 token + 明文过渡属性 | interface-craft motion.md | 采用 | 去掉 `transition: all`、阴影过渡，只动 transform/opacity/border-color | 已落地 |
| 2026-12-04 | `global.css` | `prefers-reduced-motion` + `:focus-visible` | interface-craft design-system.md | 采用 | 无障碍硬性要求；audit 原报 high | 已落地 |
| 2026-12-04 | `tokens.css` | 次要文本 `#6a6f78`、成功文本 `#166b45`、图标 `#8a9099` | check_contrast.py 实测 | 采用 | 原 `#8a9099`(3.2:1)、绿字 on 绿底(2.4:1) 不达标 | 已落地 |

## 规则

- 每条只写一个决策，来源必须是可访问的具体链接或文件。
- “否决”也要记录：避免下次重新讨论同一方案。
- 涉及全局视觉、导航、新依赖的决策，注明谁确认。
- 引用外部代码/字体/图标时记录许可证。
