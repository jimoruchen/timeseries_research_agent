<script setup lang="ts">
import { useRouter } from 'vue-router'

import AppIcon from '@/components/AppIcon.vue'

const router = useRouter()

function go(to?: string) {
  if (to) router.push(to)
}

const quickStart = [
  { icon: 'chart', title: '数据分析与预处理', desc: '探索数据特征，处理缺失与异常值', to: '/data' },
  { icon: 'document', title: '文献综述与开题辅助', desc: '梳理研究现状，生成开题报告', to: '/literature' },
  { icon: 'presentation', title: '论文转 PPT', desc: '一键生成专业的学术演示文稿', to: '/workbench' },
  { icon: 'image', title: 'Nature Skill 画图', desc: '根据公式/论文生成高质量图表', to: '/workbench' },
  { icon: 'table', title: '数据可视化', desc: '选择数据与图表类型，生成可视化', to: '/data' },
  { icon: 'code', title: '代码复现与实验', desc: '配置环境，运行代码，验证结果', to: '/repro' },
]

interface TaskRow {
  name: string
  type: string
  typeClass: string
  status: '进行中' | '已完成'
  time: string
  icon: string
}

const tasks: TaskRow[] = [
  { name: 'PEMS04 数据集分析与可视化', type: '数据分析', typeClass: 't-data', status: '进行中', time: '今天 14:32', icon: 'chart' },
  { name: '基于 ODGNet 的实验复现', type: '代码复现', typeClass: 't-code', status: '已完成', time: '昨天 17:20', icon: 'code' },
  { name: '时序预测研究综述与开题报告', type: '文献辅助', typeClass: 't-lit', status: '已完成', time: '前天 21:15', icon: 'document' },
]

const files = [
  { ext: 'PDF', kind: 'pdf', name: 'ODGNet.pdf', meta: '2 小时前 · 1.2 MB' },
  { ext: 'CSV', kind: 'csv', name: 'PEMS04.csv', meta: '昨天 · 5.8 MB' },
  { ext: 'PPT', kind: 'ppt', name: '时序预测研究进展.pptx', meta: '3 天前 · 3.1 MB' },
  { ext: 'MD', kind: 'md', name: '实验报告.md', meta: '4 天前 · 62 KB' },
]

const tools = [
  { icon: 'download', label: '数据集下载' },
  { icon: 'code', label: '公式解析' },
  { icon: 'image', label: '画图建议' },
  { icon: 'document', label: '实验模板' },
]

const tips = ['总结研究方法', '对比不同模型', '生成实验方案']
</script>

<template>
  <div class="wb-page">
    <div class="wb-inner">
      <!-- ===== main ===== -->
      <div class="wb-main">
        <div class="wb-top">
          <span class="wb-pill">工作台</span>
          <div class="wb-top-right">
            <button class="icon-btn" type="button" aria-label="搜索">
              <AppIcon name="search" :size="18" />
            </button>
            <span class="avatar-lg">H</span>
          </div>
        </div>

        <header class="wb-hero">
          <h1>欢迎使用 TS-Researcher</h1>
          <p>选择一个功能开始你的科研工作，或在下方输入需求与我交流</p>
          <svg class="wb-curve" viewBox="0 0 420 160" preserveAspectRatio="none" aria-hidden="true">
            <path d="M0 120 C 90 60, 150 150, 230 100 S 360 40, 420 80" />
            <path d="M60 150 C 140 100, 210 160, 300 120 S 390 90, 420 110" />
            <circle cx="300" cy="120" r="3" />
            <circle cx="230" cy="100" r="3" />
          </svg>
        </header>

        <section class="wb-section">
          <h2 class="section-title"><span class="bar"></span>快速开始</h2>
          <div class="start-grid">
            <button
              v-for="c in quickStart"
              :key="c.title"
              class="start-card"
              type="button"
              @click="go(c.to)"
            >
              <span class="start-icon"><AppIcon :name="c.icon" :size="20" /></span>
              <span class="start-body">
                <span class="start-title">{{ c.title }}</span>
                <span class="start-desc">{{ c.desc }}</span>
              </span>
              <AppIcon name="arrow-right" :size="14" class="start-arrow" />
            </button>
          </div>
        </section>

        <section class="wb-section">
          <div class="section-head">
            <h2 class="section-title"><span class="bar"></span>最近任务</h2>
            <button class="link" type="button">查看全部 <AppIcon name="arrow-right" :size="13" /></button>
          </div>

          <div class="task-table">
            <div class="tt-row tt-head">
              <span>任务名称</span>
              <span>任务类型</span>
              <span>状态</span>
              <span>更新时间</span>
              <span>操作</span>
            </div>
            <div v-for="t in tasks" :key="t.name" class="tt-row">
              <span class="tt-name">
                <span class="tt-file"><AppIcon :name="t.icon" :size="15" /></span>
                {{ t.name }}
              </span>
              <span><span class="type-tag" :class="t.typeClass">{{ t.type }}</span></span>
              <span class="tt-status" :class="t.status === '进行中' ? 'doing' : 'done'">
                <i class="sdot"></i>{{ t.status }}
              </span>
              <span class="tt-time">{{ t.time }}</span>
              <span class="tt-op">
                <button class="op" type="button">查看</button>
                <button class="op-more" type="button" aria-label="更多">⋯</button>
              </span>
            </div>
          </div>
        </section>
      </div>

      <!-- ===== right rail ===== -->
      <aside class="wb-rail">
        <section class="rail-card">
          <div class="rail-card-head">
            <h3>最近文件</h3>
            <button class="link" type="button">查看更多 <AppIcon name="arrow-right" :size="12" /></button>
          </div>
          <ul class="files">
            <li v-for="f in files" :key="f.name" class="file-row">
              <span class="file-badge" :class="f.kind">{{ f.ext }}</span>
              <span class="file-body">
                <span class="file-name">{{ f.name }}</span>
                <span class="file-meta">{{ f.meta }}</span>
              </span>
              <button class="op-more" type="button" aria-label="更多">⋯</button>
            </li>
          </ul>
        </section>

        <section class="rail-card">
          <div class="rail-card-head"><h3>快捷工具</h3></div>
          <div class="tools-grid">
            <button v-for="tool in tools" :key="tool.label" class="tool-btn" type="button">
              <AppIcon :name="tool.icon" :size="16" />
              <span>{{ tool.label }}</span>
            </button>
          </div>
        </section>

        <section class="rail-card tip-mint">
          <div class="tip-head">
            <span class="tip-ico"><AppIcon name="bulb" :size="16" /></span>小贴士
          </div>
          <p class="tip-text">你可以尝试上传论文，让我帮你：</p>
          <ul class="tip-checks">
            <li v-for="t in tips" :key="t"><AppIcon name="check" :size="13" /><span>{{ t }}</span></li>
          </ul>
        </section>
      </aside>
    </div>
  </div>
</template>

<style scoped>
.wb-page {
  min-height: 100%;
}

.wb-inner {
  display: grid;
  grid-template-columns: minmax(0, 1fr) 300px;
  gap: 24px;
  max-width: 1240px;
  margin: 0 auto;
  padding: 20px 32px 48px;
  align-items: start;
}

/* ---- top ---- */
.wb-top {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 14px;
}

.wb-pill {
  display: inline-flex;
  align-items: center;
  height: 30px;
  padding: 0 14px;
  border-radius: 999px;
  background: var(--brand-soft);
  color: var(--brand);
  font-size: var(--fs-2);
  font-weight: 600;
}

.wb-top-right {
  display: flex;
  align-items: center;
  gap: 12px;
}

.icon-btn {
  display: grid;
  place-items: center;
  width: 36px;
  height: 36px;
  border: none;
  border-radius: 50%;
  background: var(--color-surface);
  color: var(--color-text-subtle);
  cursor: pointer;
  transition: background var(--motion-click) var(--motion-ease-out);
}

.icon-btn:hover {
  background: var(--color-surface-muted);
}

.avatar-lg {
  display: grid;
  place-items: center;
  width: 36px;
  height: 36px;
  border-radius: 50%;
  background: var(--brand);
  color: #fff;
  font-size: var(--fs-2);
  font-weight: 700;
}

/* ---- hero ---- */
.wb-hero {
  position: relative;
  margin-bottom: 30px;
}

.wb-hero h1 {
  margin: 0 0 8px;
  font-size: 30px;
  font-weight: 700;
  letter-spacing: -0.02em;
  color: var(--text);
}

.wb-hero p {
  margin: 0;
  font-size: var(--fs-3);
  color: var(--text-2);
}

.wb-curve {
  position: absolute;
  top: -10px;
  right: -8px;
  width: 360px;
  height: 150px;
  fill: none;
  stroke: var(--brand);
  stroke-width: 1.2;
  opacity: 0.28;
  pointer-events: none;
}

.wb-curve circle {
  fill: var(--brand);
  stroke: none;
  opacity: 0.8;
}

/* ---- sections ---- */
.wb-section {
  margin-bottom: 30px;
}

.section-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
}

.section-title {
  display: flex;
  align-items: center;
  gap: 8px;
  margin: 0 0 16px;
  font-size: var(--fs-4);
  font-weight: 700;
  color: var(--text);
}

.section-head .section-title {
  margin-bottom: 14px;
}

.bar {
  width: 3px;
  height: 16px;
  border-radius: 2px;
  background: var(--brand);
}

.link {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  padding: 0;
  border: none;
  background: none;
  color: var(--color-text-subtle);
  font-family: var(--font-ui);
  font-size: var(--fs-2);
  cursor: pointer;
}

.link:hover {
  color: var(--brand);
}

/* ---- quick start ---- */
.start-grid {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 16px;
}

.start-card {
  display: flex;
  align-items: flex-start;
  gap: 12px;
  padding: 16px;
  border: 1px solid var(--line);
  border-radius: 14px;
  background: var(--color-surface);
  text-align: left;
  cursor: pointer;
  transition: border-color var(--motion-state) var(--motion-ease-out),
    background var(--motion-state) var(--motion-ease-out);
}

.start-card:hover {
  border-color: var(--color-accent-border);
  background: var(--color-surface-subtle);
}

.start-icon {
  display: grid;
  place-items: center;
  flex: 0 0 38px;
  width: 38px;
  height: 38px;
  border-radius: 10px;
  background: var(--brand-soft);
  color: var(--brand);
}

.start-body {
  display: flex;
  flex: 1;
  flex-direction: column;
  gap: 4px;
  min-width: 0;
}

.start-title {
  font-size: var(--fs-3);
  font-weight: 600;
  color: var(--text);
}

.start-desc {
  font-size: var(--fs-1);
  line-height: 1.5;
  color: var(--text-2);
}

.start-arrow {
  flex: 0 0 auto;
  margin-top: 11px;
  color: var(--color-border-strong);
}

/* ---- task table ---- */
.task-table {
  border: 1px solid var(--line);
  border-radius: 14px;
  background: var(--color-surface);
  overflow: hidden;
}

.tt-row {
  display: grid;
  grid-template-columns: minmax(0, 2.2fr) 1fr 1fr 1fr auto;
  align-items: center;
  gap: 12px;
  padding: 12px 18px;
  border-top: 1px solid var(--line);
  font-size: var(--fs-2);
}

.tt-row:first-child {
  border-top: none;
}

.tt-head {
  background: var(--color-surface-muted);
  color: var(--color-text-muted);
  font-size: var(--fs-1);
  font-weight: 500;
}

.tt-name {
  display: flex;
  align-items: center;
  gap: 9px;
  min-width: 0;
  color: var(--text);
  font-weight: 500;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.tt-file {
  display: grid;
  place-items: center;
  flex: 0 0 auto;
  width: 26px;
  height: 26px;
  border-radius: 7px;
  background: var(--brand-soft);
  color: var(--brand);
}

.type-tag {
  display: inline-flex;
  align-items: center;
  height: 22px;
  padding: 0 9px;
  border-radius: 6px;
  font-size: var(--fs-1);
  font-weight: 500;
  white-space: nowrap;
}

.t-data {
  background: var(--brand-soft);
  color: var(--brand);
}

.t-code {
  background: var(--color-success-soft);
  color: var(--color-success);
}

.t-lit {
  background: var(--color-surface-muted);
  color: var(--color-text-muted);
}

.tt-status {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  color: var(--color-text-subtle);
  font-size: var(--fs-2);
  white-space: nowrap;
}

.tt-status .sdot {
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: var(--color-success);
}

.tt-status.doing {
  color: var(--color-warning-strong);
}

.tt-status.doing .sdot {
  background: var(--color-warning);
}

.tt-time {
  color: var(--color-text-subtle);
  white-space: nowrap;
}

.tt-op {
  display: flex;
  align-items: center;
  gap: 8px;
  justify-content: flex-end;
}

.op {
  border: none;
  background: none;
  color: var(--brand);
  font-size: var(--fs-2);
  cursor: pointer;
}

.op-more {
  border: none;
  background: none;
  color: var(--color-border-strong);
  font-size: 16px;
  line-height: 1;
  cursor: pointer;
}

.op-more:hover {
  color: var(--text-2);
}

/* ---- rail ---- */
.wb-rail {
  display: flex;
  flex-direction: column;
  gap: 18px;
  position: sticky;
  top: 12px;
}

.rail-card {
  padding: 16px;
  border: 1px solid var(--line);
  border-radius: 14px;
  background: var(--color-surface);
}

.rail-card-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 12px;
}

.rail-card-head h3 {
  margin: 0;
  font-size: var(--fs-3);
  font-weight: 700;
  color: var(--text);
}

.files {
  display: flex;
  flex-direction: column;
  gap: 2px;
  margin: 0;
  padding: 0;
  list-style: none;
}

.file-row {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 8px 0;
}

.file-badge {
  display: grid;
  place-items: center;
  flex: 0 0 auto;
  width: 34px;
  height: 34px;
  border-radius: 8px;
  font-family: var(--font-ui);
  font-size: 11px;
  font-weight: 700;
  letter-spacing: 0.02em;
}

.file-badge.pdf {
  background: var(--color-danger-soft);
  color: var(--color-danger-strong);
}

.file-badge.csv {
  background: var(--color-success-soft);
  color: var(--color-success);
}

.file-badge.ppt {
  background: var(--color-warning-soft);
  color: var(--color-warning-strong);
}

.file-badge.md {
  background: var(--brand-soft);
  color: var(--brand);
}

.file-body {
  display: flex;
  flex: 1;
  flex-direction: column;
  gap: 2px;
  min-width: 0;
}

.file-name {
  font-size: var(--fs-2);
  color: var(--text);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.file-meta {
  font-size: var(--fs-1);
  color: var(--text-2);
}

.tools-grid {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 8px;
}

.tool-btn {
  display: flex;
  align-items: center;
  gap: 7px;
  padding: 10px;
  border: 1px solid var(--line);
  border-radius: 10px;
  background: var(--color-surface);
  color: var(--text);
  font-size: var(--fs-2);
  cursor: pointer;
  transition: border-color var(--motion-click) var(--motion-ease-out),
    background var(--motion-click) var(--motion-ease-out);
}

.tool-btn:hover {
  border-color: var(--color-accent-border);
  background: var(--color-surface-subtle);
}

.tool-btn :deep(svg) {
  color: var(--brand);
}

.tip-mint {
  background: var(--brand-soft);
  border-color: transparent;
}

.tip-head {
  display: flex;
  align-items: center;
  gap: 7px;
  font-size: var(--fs-3);
  font-weight: 700;
  color: var(--text);
}

.tip-ico {
  display: inline-grid;
  place-items: center;
  color: var(--brand);
}

.tip-text {
  margin: 10px 0 8px;
  font-size: var(--fs-2);
  color: var(--color-text-muted);
}

.tip-checks {
  display: flex;
  flex-direction: column;
  gap: 7px;
  margin: 0;
  padding: 0;
  list-style: none;
}

.tip-checks li {
  display: flex;
  align-items: center;
  gap: 7px;
  font-size: var(--fs-2);
  color: var(--text);
}

.tip-checks :deep(svg) {
  color: var(--brand);
}

@media (max-width: 1100px) {
  .wb-inner {
    grid-template-columns: minmax(0, 1fr);
    max-width: 860px;
  }

  .wb-rail {
    position: static;
  }
}

@media (max-width: 720px) {
  .wb-inner {
    padding: 16px 16px 40px;
  }

  .start-grid {
    grid-template-columns: 1fr;
  }

  .wb-hero h1 {
    font-size: 24px;
  }

  .wb-curve {
    display: none;
  }

  .tt-row {
    grid-template-columns: minmax(0, 1fr) auto;
    gap: 8px;
  }

  .tt-head {
    display: none;
  }

  .tt-row .tt-name {
    grid-column: 1;
  }

  .tt-row .type-tag,
  .tt-row .tt-time {
    display: none;
  }

  .tt-op {
    grid-column: 2;
  }
}
</style>
