<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'

import type { RagSource } from '@/api/client'
import {
  streamLiterature,
  type LiteratureKind,
  type LiteratureSource,
} from '@/api/literature'
import AppIcon from '@/components/AppIcon.vue'
import { renderMarkdown } from '@/utils/markdown'

type LitSource = RagSource & { origin?: string; citations?: number | null }

const topic = ref('时间序列预测中的缺失值处理方法')
const kind = ref<LiteratureKind>('review')
const source = ref<LiteratureSource>('both')
const topK = ref(8)

const generating = ref(false)
const answer = ref('')
const sources = ref<LitSource[]>([])
const error = ref('')
const warning = ref('')
let controller: AbortController | null = null

interface HistoryItem {
  id: string
  topic: string
  kind: LiteratureKind
  source: LiteratureSource
  answer: string
  sources: LitSource[]
  createdAt: number
}

const HISTORY_KEY = 'tsr_literature_history_v1'
const history = ref<HistoryItem[]>([])

function loadHistory() {
  try {
    const raw = localStorage.getItem(HISTORY_KEY)
    if (!raw) return
    const arr = JSON.parse(raw) as HistoryItem[]
    if (Array.isArray(arr)) history.value = arr
  } catch {
    /* ignore */
  }
}

function persistHistory() {
  try {
    localStorage.setItem(HISTORY_KEY, JSON.stringify(history.value.slice(0, 30)))
  } catch {
    /* ignore */
  }
}

function newId(): string {
  try {
    return crypto.randomUUID()
  } catch {
    return `l_${Date.now().toString(36)}_${Math.random().toString(36).slice(2, 8)}`
  }
}

function saveCurrent() {
  if (!answer.value.trim()) return
  const item: HistoryItem = {
    id: newId(),
    topic: topic.value.trim(),
    kind: kind.value,
    source: source.value,
    answer: answer.value,
    sources: sources.value,
    createdAt: Date.now(),
  }
  history.value = [item, ...history.value].slice(0, 30)
  persistHistory()
}

function openItem(item: HistoryItem) {
  topic.value = item.topic
  kind.value = item.kind
  source.value = item.source
  answer.value = item.answer
  sources.value = item.sources
  error.value = ''
  warning.value = ''
}

function removeItem(id: string) {
  history.value = history.value.filter((h) => h.id !== id)
  persistHistory()
}

function relTime(ts: number): string {
  const min = Math.floor((Date.now() - ts) / 60000)
  if (min < 1) return '刚刚'
  if (min < 60) return `${min} 分钟前`
  const hr = Math.floor(min / 60)
  if (hr < 24) return `${hr} 小时前`
  return `${Math.floor(hr / 24)} 天前`
}

onMounted(loadHistory)

const hasResult = computed(() => answer.value.length > 0 || sources.value.length > 0)

async function generate() {
  const text = topic.value.trim()
  if (!text || generating.value) return
  generating.value = true
  error.value = ''
  warning.value = ''
  answer.value = ''
  sources.value = []
  controller = new AbortController()
  try {
    await streamLiterature(
      text,
      kind.value,
      source.value,
      topK.value,
      undefined,
      (event) => {
        if (event.sources) sources.value = event.sources as LitSource[]
        if (event.delta) answer.value += event.delta
        if (event.warning) warning.value = event.warning
        if (event.error) error.value = event.error
      },
      controller.signal,
    )
    if (answer.value.trim()) saveCurrent()
  } catch (err) {
    const anyErr = err as { name?: string; message?: string }
    if (anyErr?.name !== 'AbortError') {
      error.value = anyErr?.message ? String(anyErr.message) : '生成失败'
    }
  } finally {
    generating.value = false
    controller = null
  }
}

function stop() {
  controller?.abort()
}

async function copyDoc() {
  try {
    await navigator.clipboard.writeText(answer.value)
  } catch {
    /* ignore */
  }
}

function downloadDoc() {
  const name = kind.value === 'proposal' ? '开题报告.md' : '文献综述.md'
  const blob = new Blob([answer.value], { type: 'text/markdown;charset=utf-8' })
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  a.download = name
  a.click()
  URL.revokeObjectURL(url)
}
</script>

<template>
  <div class="lit-page">
    <div class="wrap">
      <header class="page-head">
        <h1 class="title">文献综述与开题辅助</h1>
        <p class="sub">
          按「检索 → 评估 → 主题归纳 → 结构规划 → 写作」方法生成带来源引用的综述或开题报告。数据源可选本地知识库、在线检索（arXiv / Semantic Scholar）或两者并用。
        </p>
      </header>

      <div class="lit-grid">
        <section class="panel form">
          <div class="panel-head"><span class="eyebrow">课题设置</span></div>

          <label class="field-label mono">研究主题 / 研究问题</label>
          <textarea
            v-model="topic"
            class="field topic"
            rows="4"
            placeholder="例如：多变量时间序列的缺失值插补方法综述"
            @keydown.enter.ctrl.prevent="generate"
          ></textarea>

          <div class="row">
            <label class="field-label mono">类型</label>
            <select v-model="kind" class="field">
              <option value="review">文献综述</option>
              <option value="proposal">开题报告</option>
            </select>
          </div>

          <div class="row">
            <label class="field-label mono">数据源</label>
            <select v-model="source" class="field">
              <option value="both">本地 + 在线</option>
              <option value="local">本地知识库</option>
              <option value="online">在线检索（arXiv / Semantic Scholar）</option>
            </select>
          </div>

          <div class="row">
            <label class="field-label mono">检索条数</label>
            <input v-model.number="topK" type="number" min="3" max="15" class="field" />
          </div>

          <div class="actions">
            <button v-if="!generating" class="btn signal" :disabled="!topic.trim()" @click="generate">
              <AppIcon name="document" :size="16" /> 生成{{ kind === 'proposal' ? '开题报告' : '综述' }}
            </button>
            <button v-else class="btn ghost" @click="stop">
              <AppIcon name="chat" :size="16" /> 停止生成
            </button>
          </div>
          <p class="hint mono">Ctrl + Enter 生成 · 结果仅供参考，请核对原文</p>
        </section>

        <section class="panel result">
          <div class="panel-head">
            <span class="eyebrow">生成结果</span>
            <div v-if="hasResult && !generating" class="tools">
              <button class="link" @click="copyDoc">复制</button>
              <button class="link" @click="downloadDoc">下载 .md</button>
            </div>
          </div>

          <p v-if="error && !answer" class="note err">{{ error }}</p>

          <p v-if="!hasResult && !generating && !error" class="empty mono">
            // 输入研究主题并生成，结果将基于知识库中已入库的论文
          </p>

          <article v-if="answer || generating" class="doc md" v-html="renderMarkdown(answer)"></article>
          <span v-if="generating" class="caret">▍</span>
          <p v-if="warning" class="note warn">{{ warning }}</p>

          <div v-if="sources.length" class="sources">
            <h3 class="src-head">来源（{{ sources.length }}）</h3>
            <ol>
              <li v-for="(s, i) in sources" :key="s.id" class="source">
                <div class="src-title">
                  <span class="src-idx mono">[{{ i + 1 }}]</span>
                  {{ s.title || '（无标题）' }}
                  <span class="src-meta mono">· {{ s.section }} (p.{{ s.page }})<template v-if="s.venue"> · {{ s.venue }}</template></span>
                  <span class="src-origin" :class="s.origin === 'online' ? 'online' : 'local'">
                    {{ s.origin === 'online' ? '在线' : '本地' }}
                  </span>
                </div>
                <div class="src-text">{{ s.text }}</div>
              </li>
            </ol>
          </div>
        </section>

        <aside class="panel history">
          <div class="panel-head">
            <span class="eyebrow">历史综述</span>
            <span class="hcount mono">{{ history.length }}</span>
          </div>
          <p v-if="history.length === 0" class="empty mono">// 暂无历史</p>
          <ul v-else class="hlist">
            <li v-for="item in history" :key="item.id" class="hitem" @click="openItem(item)">
              <div class="hbody">
                <span class="htitle">{{ item.topic }}</span>
                <span class="hmeta mono">{{ item.kind === 'proposal' ? '开题报告' : '文献综述' }} · {{ relTime(item.createdAt) }}</span>
              </div>
              <button class="hdel" type="button" title="删除" @click.stop="removeItem(item.id)">删除</button>
            </li>
          </ul>
        </aside>
      </div>
    </div>
  </div>
</template>

<style scoped>
.lit-page {
  min-height: 100%;
}

.wrap {
  max-width: 1160px;
  margin: 0 auto;
  padding: 44px 32px 72px;
}

.lit-grid {
  display: grid;
  grid-template-columns: 340px minmax(0, 1fr) 280px;
  gap: 16px;
  align-items: start;
}

.hcount {
  color: var(--text-2);
  font-size: var(--fs-2);
}

.hlist {
  display: flex;
  flex-direction: column;
  gap: 4px;
  margin: 0;
  padding: 0;
  list-style: none;
  max-height: 560px;
  overflow-y: auto;
}

.hitem {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 9px 10px;
  border-radius: 9px;
  cursor: pointer;
}

.hitem:hover {
  background: var(--color-surface-muted);
}

.hbody {
  display: flex;
  flex: 1;
  flex-direction: column;
  gap: 2px;
  min-width: 0;
}

.htitle {
  font-size: var(--fs-2);
  font-weight: 600;
  color: var(--text);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.hmeta {
  font-size: 11px;
  color: var(--text-2);
}

.hdel {
  flex: 0 0 auto;
  border: none;
  background: none;
  color: var(--text-2);
  font-size: 11px;
  cursor: pointer;
}

.hdel:hover {
  color: var(--color-danger-strong);
}

.panel {
  padding: 20px;
  background: var(--color-surface);
  border: 1px solid var(--line);
  border-radius: 14px;
}

.panel-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding-bottom: 12px;
  margin-bottom: 16px;
  border-bottom: 1px solid var(--line);
}

.field-label {
  display: block;
  margin-bottom: 6px;
  font-size: 11px;
  color: var(--text-2);
}

.field {
  width: 100%;
  padding: 9px 12px;
  border: 1px solid var(--line);
  border-radius: 9px;
  background: var(--color-surface);
  color: var(--text);
  font-size: var(--fs-3);
  font-family: inherit;
  outline: none;
}

.field:focus {
  border-color: var(--color-accent-border);
}

.topic {
  resize: vertical;
  line-height: 1.6;
  margin-bottom: 14px;
}

.row {
  margin-bottom: 14px;
}

.actions {
  display: flex;
  gap: 10px;
}

.btn.signal,
.btn.ghost {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  height: 40px;
  padding: 0 16px;
  border-radius: 10px;
  font-size: var(--fs-3);
  font-weight: 600;
  cursor: pointer;
}

.btn.signal {
  border: none;
  background: var(--brand);
  color: #fff;
}

.btn.signal:disabled {
  opacity: 0.4;
  cursor: not-allowed;
}

.btn.ghost {
  border: 1px solid var(--line);
  background: var(--color-surface);
  color: var(--text);
}

.hint {
  margin: 12px 0 0;
  font-size: 11px;
  color: var(--text-2);
}

.empty {
  color: var(--text-2);
  font-size: var(--fs-2);
}

.note.err {
  color: var(--color-danger-strong);
  font-size: var(--fs-2);
}

.note.warn {
  margin-top: 10px;
  color: var(--color-warning-strong);
  font-size: var(--fs-2);
}

.tools {
  display: flex;
  gap: 12px;
}

.link {
  border: none;
  background: none;
  color: var(--brand);
  font-size: var(--fs-2);
  cursor: pointer;
}

.caret {
  color: var(--brand);
  animation: blink 1s steps(1) infinite;
}

@keyframes blink {
  50% {
    opacity: 0.2;
  }
}

/* markdown doc */
.doc {
  font-size: var(--fs-3);
  line-height: 1.75;
  color: var(--text);
}

.doc :deep(h1) {
  font-size: 1.5em;
  margin: 0 0 12px;
}

.doc :deep(h2) {
  font-size: 1.25em;
  margin: 20px 0 8px;
  padding-bottom: 4px;
  border-bottom: 1px solid var(--line);
}

.doc :deep(h3) {
  font-size: 1.1em;
  margin: 14px 0 6px;
}

.doc :deep(p) {
  margin: 0 0 10px;
}

.doc :deep(ul),
.doc :deep(ol) {
  margin: 0 0 10px;
  padding-left: 22px;
}

.doc :deep(li) {
  margin: 3px 0;
}

.doc :deep(code) {
  padding: 1px 5px;
  border-radius: 4px;
  background: var(--color-surface-muted);
  font-family: var(--font-mono);
  font-size: 0.9em;
}

.doc :deep(pre) {
  margin: 0 0 10px;
  padding: 10px 12px;
  border-radius: 8px;
  background: var(--color-surface-muted);
  overflow-x: auto;
}

.doc :deep(pre code) {
  background: none;
  padding: 0;
}

.doc :deep(blockquote) {
  margin: 0 0 10px;
  padding-left: 12px;
  border-left: 3px solid var(--line);
  color: var(--text-2);
}

.doc :deep(table) {
  border-collapse: collapse;
  margin: 0 0 10px;
}

.doc :deep(th),
.doc :deep(td) {
  border: 1px solid var(--line);
  padding: 4px 8px;
}

.doc :deep(.katex-display) {
  overflow-x: auto;
  overflow-y: hidden;
}

.sources {
  margin-top: 22px;
  border-top: 1px solid var(--line);
  padding-top: 14px;
}

.src-head {
  margin: 0 0 10px;
  font-size: var(--fs-3);
  font-weight: 700;
}

.sources ol {
  margin: 0;
  padding: 0;
  list-style: none;
}

.source {
  padding: 10px 0;
  border-top: 1px dashed var(--line);
}

.source:first-child {
  border-top: none;
}

.src-title {
  font-size: 12.5px;
  font-weight: 600;
  line-height: 1.5;
}

.src-idx {
  color: var(--brand);
  margin-right: 6px;
}

.src-meta {
  font-size: 11px;
  font-weight: 400;
  color: var(--text-2);
}

.src-origin {
  margin-left: 6px;
  padding: 1px 6px;
  border-radius: 5px;
  font-size: 11px;
  font-weight: 500;
}

.src-origin.local {
  background: var(--color-surface-muted);
  color: var(--color-text-muted);
}

.src-origin.online {
  background: var(--brand-soft);
  color: var(--brand);
}

.src-text {
  margin-top: 4px;
  font-size: 12px;
  color: var(--text-2);
  line-height: 1.6;
  white-space: pre-wrap;
}

@media (max-width: 1180px) {
  .lit-grid {
    grid-template-columns: 1fr;
  }
}

@media (max-width: 640px) {
  .wrap {
    padding: 28px 16px 56px;
  }
}
</style>
