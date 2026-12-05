<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'

import { getPaper, listPapers, uploadPaper, type PaperItem } from '@/api/client'
import { generatePpt, type PptResult } from '@/api/ppt'
import AppIcon from '@/components/AppIcon.vue'

const papers = ref<PaperItem[]>([])
const loadingList = ref(false)
const selected = ref<Set<string>>(new Set())
const count = ref(12)
const generating = ref(false)
const error = ref('')
const result = ref<PptResult | null>(null)

const uploading = ref(false)
const message = ref('')
const fileInput = ref<HTMLInputElement | null>(null)

interface HistoryItem {
  id: string
  title: string
  createdAt: number
  result: PptResult
}

const HISTORY_KEY = 'tsr_ppt_history_v1'
const history = ref<HistoryItem[]>([])

const selectedCount = computed(() => selected.value.size)

function loadHistory() {
  try {
    const raw = localStorage.getItem(HISTORY_KEY)
    if (raw) {
      const arr = JSON.parse(raw) as HistoryItem[]
      if (Array.isArray(arr)) history.value = arr
    }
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
    return `h_${Date.now().toString(36)}_${Math.random().toString(36).slice(2, 8)}`
  }
}

async function loadPapers() {
  loadingList.value = true
  try {
    papers.value = (await listPapers()).data.items
    if (selected.value.size === 0 && papers.value.length) {
      selected.value = new Set([papers.value[0].id])
    }
  } catch {
    /* ignore */
  } finally {
    loadingList.value = false
  }
}

function toggle(id: string) {
  const next = new Set(selected.value)
  if (next.has(id)) next.delete(id)
  else next.add(id)
  selected.value = next
}

async function onFileChange(event: Event) {
  const input = event.target as HTMLInputElement
  const file = input.files && input.files[0] ? input.files[0] : null
  if (!file) return
  uploading.value = true
  message.value = ''
  error.value = ''
  try {
    const res = await uploadPaper(file)
    const id = res.data.id
    message.value = `已上传「${file.name}」，正在解析入库…`
    const deadline = Date.now() + 180000
    while (Date.now() < deadline) {
      await new Promise((r) => setTimeout(r, 2500))
      try {
        const detail = await getPaper(id)
        if (detail.data.status === 'ready') break
        if (detail.data.status === 'failed') throw new Error('解析失败')
      } catch (err) {
        if (err instanceof Error && err.message === '解析失败') throw err
      }
    }
    message.value = `已入库：${file.name}`
    await loadPapers()
    selected.value = new Set([id])
  } catch (err) {
    error.value = err instanceof Error ? err.message : String(err)
  } finally {
    uploading.value = false
    if (fileInput.value) fileInput.value.value = ''
  }
}

function selectedTitle(): string {
  const names = papers.value
    .filter((p) => selected.value.has(p.id))
    .map((p) => p.model_name || p.title || '论文')
  return names.slice(0, 3).join('、') + (names.length > 3 ? ` 等 ${names.length} 篇` : '')
}

async function generate() {
  const ids = Array.from(selected.value)
  if (!ids.length || generating.value) return
  generating.value = true
  error.value = ''
  result.value = null
  try {
    result.value = await generatePpt(ids, count.value)
    const item: HistoryItem = {
      id: newId(),
      title: selectedTitle(),
      createdAt: Date.now(),
      result: result.value,
    }
    history.value = [item, ...history.value].slice(0, 30)
    persistHistory()
  } catch (err) {
    error.value = err instanceof Error ? err.message : String(err)
  } finally {
    generating.value = false
  }
}

function openItem(item: HistoryItem) {
  result.value = item.result
  error.value = ''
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

onMounted(() => {
  loadHistory()
  loadPapers()
})
</script>

<template>
  <div class="ppt-page">
    <div class="wrap">
      <header class="page-head">
        <h1 class="title">论文转 PPT</h1>
        <p class="sub">选择一篇或多篇论文（可上传 PDF），自动整理为中文汇报幻灯片，并把原论文的模型图/表格搬到附页。</p>
      </header>

      <div class="pp-grid">
        <!-- selection -->
        <section class="panel">
          <div class="panel-head">
            <span class="eyebrow">选择论文（可多选）</span>
            <button class="link" :disabled="loadingList" @click="loadPapers">
              <AppIcon name="refresh" :size="12" /> 刷新
            </button>
          </div>

          <label class="dropfile">
            <input ref="fileInput" class="sr-only" type="file" accept="application/pdf" @change="onFileChange" />
            <span class="df-icon"><AppIcon name="upload" :size="18" /></span>
            <span class="df-text">
              <span class="df-title">{{ uploading ? '上传解析中…' : '上传论文 PDF' }}</span>
              <span class="df-sub mono">上传后自动入库并可选</span>
            </span>
          </label>
          <p v-if="message" class="note">{{ message }}</p>

          <p v-if="papers.length === 0" class="empty mono">// 知识库暂无论文</p>
          <ul v-else class="pp-list">
            <li v-for="p in papers" :key="p.id">
              <label class="pp-row" :class="{ active: selected.has(p.id) }">
                <input type="checkbox" :checked="selected.has(p.id)" @change="toggle(p.id)" />
                <span class="pp-body">
                  <span class="pp-model mono">{{ p.model_name || '—' }}</span>
                  <span class="pp-title">{{ p.title || '（解析中…）' }}</span>
                  <span class="pp-meta mono">{{ p.year || '—' }}<template v-if="p.venue"> · {{ p.venue }}</template></span>
                </span>
              </label>
            </li>
          </ul>

          <div class="pp-controls">
            <label class="ratio">页数
              <input v-model.number="count" type="number" min="6" max="18" class="field count-input" />
            </label>
            <button class="btn signal" :disabled="!selectedCount || generating" @click="generate">
              {{ generating ? '生成中…' : `生成 PPT（${selectedCount} 篇）` }}
            </button>
          </div>
          <p v-if="error" class="note err">{{ error }}</p>
        </section>

        <!-- result -->
        <section class="panel">
          <div class="panel-head">
            <span class="eyebrow">幻灯片预览</span>
            <a v-if="result" class="download-btn" :href="result.download_url" download>
              <AppIcon name="download" :size="16" /> 下载 PPTX
            </a>
          </div>

          <p v-if="!result && !generating" class="empty mono">// 选择论文后点击「生成 PPT」</p>
          <p v-if="generating" class="empty mono">正在生成（模型整理 + 抽取图表 + 排版），请稍候…</p>

          <template v-if="result">
            <div class="figure-summary mono">
              共 {{ result.count }} 页（文字 {{ result.text_slides }} + 图表 {{ result.figure_slides }}）
            </div>
            <ol class="slides">
              <li v-for="(s, i) in result.slides" :key="i" class="slide">
                <div class="slide-head">
                  <span class="slide-idx mono">{{ String(i + 1).padStart(2, '0') }}</span>
                  <span class="slide-title">{{ s.title }}</span>
                </div>
                <ul class="slide-bullets">
                  <li v-for="(b, j) in s.bullets" :key="j">{{ b }}</li>
                </ul>
                <p v-if="s.notes" class="slide-notes">备注：{{ s.notes }}</p>
              </li>
            </ol>
            <div v-if="result.assets.length" class="assets">
              <div class="assets-head eyebrow">附页图表（来自原文）</div>
              <ul>
                <li v-for="(a, i) in result.assets" :key="i" class="asset">
                  <span class="asset-kind mono">{{ a.kind === 'table' ? '表' : '图' }}</span>
                  <span class="asset-cap">{{ a.caption }}</span>
                  <span class="asset-meta mono">{{ a.paper }} · p.{{ a.page }}</span>
                </li>
              </ul>
            </div>
          </template>
        </section>

        <!-- history -->
        <aside class="panel history">
          <div class="panel-head">
            <span class="eyebrow">历史 PPT</span>
            <span class="hcount mono">{{ history.length }}</span>
          </div>
          <p v-if="history.length === 0" class="empty mono">// 暂无历史</p>
          <ul v-else class="hlist">
            <li v-for="item in history" :key="item.id" class="hitem" @click="openItem(item)">
              <div class="hbody">
                <span class="htitle">{{ item.title }}</span>
                <span class="hmeta mono">{{ item.result.count }} 页 · {{ relTime(item.createdAt) }}</span>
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
.ppt-page {
  min-height: 100%;
}

.wrap {
  max-width: 1240px;
  margin: 0 auto;
  padding: 44px 32px 72px;
}

.pp-grid {
  display: grid;
  grid-template-columns: 320px minmax(0, 1fr) 260px;
  gap: 16px;
  align-items: start;
}

.panel {
  padding: 18px;
  background: var(--color-surface);
  border: 1px solid var(--line);
  border-radius: 14px;
}

.panel-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding-bottom: 12px;
  margin-bottom: 14px;
  border-bottom: 1px solid var(--line);
}

.link {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  border: none;
  background: none;
  color: var(--text-2);
  font-size: 11px;
  cursor: pointer;
}

.link:hover {
  color: var(--brand);
}

.dropfile {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 12px;
  margin-bottom: 12px;
  border-radius: 10px;
  background: var(--color-surface-muted);
  cursor: pointer;
}

.df-icon {
  display: grid;
  place-items: center;
  width: 34px;
  height: 34px;
  border-radius: 8px;
  background: var(--brand-soft);
  color: var(--brand);
}

.df-text {
  display: flex;
  flex-direction: column;
  min-width: 0;
}

.df-title {
  font-size: var(--fs-3);
  font-weight: 600;
}

.df-sub {
  font-size: 11px;
  color: var(--text-2);
}

.note {
  margin: 0 0 10px;
  font-size: var(--fs-2);
  color: var(--color-text-muted);
}

.note.err {
  color: var(--color-danger-strong);
}

.pp-list {
  display: flex;
  flex-direction: column;
  gap: 4px;
  margin: 0;
  padding: 0;
  list-style: none;
  max-height: 320px;
  overflow-y: auto;
}

.pp-row {
  display: flex;
  align-items: flex-start;
  gap: 9px;
  padding: 8px 9px;
  border: 1px solid transparent;
  border-radius: 9px;
  cursor: pointer;
}

.pp-row:hover {
  background: var(--color-surface-muted);
}

.pp-row.active {
  background: var(--brand-soft);
  border-color: var(--color-accent-border);
}

.pp-row input {
  margin-top: 3px;
  accent-color: var(--brand);
}

.pp-body {
  display: flex;
  flex-direction: column;
  gap: 2px;
  min-width: 0;
}

.pp-model {
  font-size: 12.5px;
  font-weight: 700;
  color: var(--text);
}

.pp-title {
  font-size: 11.5px;
  color: var(--text-2);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.pp-meta {
  font-size: 10.5px;
  color: var(--color-text-muted);
}

.pp-controls {
  display: flex;
  align-items: center;
  gap: 12px;
  margin-top: 14px;
}

.ratio {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: var(--fs-2);
  color: var(--text-2);
}

.count-input {
  width: 68px;
  height: 34px;
  padding: 0 10px;
  border: 1px solid var(--line);
  border-radius: 8px;
  background: var(--color-surface);
}

.btn.signal {
  flex: 1;
  height: 38px;
  border: none;
  border-radius: 9px;
  background: var(--brand);
  color: #fff;
  font-size: var(--fs-2);
  font-weight: 600;
  cursor: pointer;
}

.btn.signal:disabled {
  opacity: 0.4;
  cursor: not-allowed;
}

.empty {
  color: var(--text-2);
  font-size: var(--fs-2);
}

.download-btn {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  height: 34px;
  padding: 0 14px;
  border-radius: 8px;
  background: var(--brand);
  color: #fff;
  font-size: var(--fs-2);
  font-weight: 600;
  text-decoration: none;
}

.download-btn:hover {
  background: var(--color-accent-hover);
}

.figure-summary {
  margin-bottom: 10px;
  font-size: 11px;
  color: var(--text-2);
}

.slides {
  display: flex;
  flex-direction: column;
  gap: 10px;
  margin: 0;
  padding: 0;
  list-style: none;
  max-height: 420px;
  overflow-y: auto;
}

.slide {
  padding: 11px 13px;
  border: 1px solid var(--line);
  border-radius: 10px;
  background: var(--color-surface-subtle);
}

.slide-head {
  display: flex;
  align-items: baseline;
  gap: 8px;
  margin-bottom: 5px;
}

.slide-idx {
  font-size: 11px;
  color: var(--brand);
}

.slide-title {
  font-size: var(--fs-3);
  font-weight: 600;
}

.slide-bullets {
  margin: 0;
  padding-left: 18px;
  font-size: 12.5px;
  line-height: 1.6;
  color: var(--text-2);
}

.slide-notes {
  margin: 6px 0 0;
  font-size: 11.5px;
  color: var(--color-text-muted);
}

.assets {
  margin-top: 14px;
  border-top: 1px solid var(--line);
  padding-top: 10px;
}

.assets ul {
  margin: 8px 0 0;
  padding: 0;
  list-style: none;
}

.asset {
  display: flex;
  align-items: baseline;
  gap: 8px;
  padding: 5px 0;
  font-size: 12px;
  border-bottom: 1px dashed var(--line);
}

.asset-kind {
  flex: 0 0 auto;
  color: var(--brand);
}

.asset-cap {
  flex: 1;
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  color: var(--text);
}

.asset-meta {
  flex: 0 0 auto;
  font-size: 10.5px;
  color: var(--color-text-muted);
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
  gap: 6px;
  padding: 8px 9px;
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
  font-size: 12px;
  font-weight: 600;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.hmeta {
  font-size: 10.5px;
  color: var(--text-2);
}

.hdel {
  flex: 0 0 auto;
  border: none;
  background: none;
  color: var(--text-2);
  font-size: 10.5px;
  cursor: pointer;
}

.hdel:hover {
  color: var(--color-danger-strong);
}

@media (max-width: 1180px) {
  .pp-grid {
    grid-template-columns: 1fr;
  }
}

@media (max-width: 640px) {
  .wrap {
    padding: 28px 16px 56px;
  }
}
</style>
