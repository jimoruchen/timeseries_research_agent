<script setup lang="ts">
import { computed, nextTick, onMounted, ref, watch } from 'vue'

import {
  deletePaper,
  getPaper,
  ingestArxiv,
  journalImpact,
  listPapers,
  streamRagQuery,
  uploadPaper,
  type JournalImpact,
  type PaperDetail,
  type PaperItem,
  type RagFilters,
  type RagSource,
} from '@/api/client'

const papers = ref<PaperItem[]>([])
const loadingList = ref(false)
const page = ref(1)
const pageSize = 5
const expandedId = ref<string | null>(null)
const detailCache = ref<Record<string, PaperDetail>>({})
const impactCache = ref<Record<string, JournalImpact>>({})
const impactInflight = new Set<string>()

const file = ref<File | null>(null)
const fileInput = ref<HTMLInputElement | null>(null)
const uploading = ref(false)
const uploadMsg = ref('')
const uploadError = ref(false)

const arxivInput = ref('')
const arxivLoading = ref(false)
const arxivMsg = ref('')
const arxivError = ref(false)

interface QAItem {
  id: number
  question: string
  answer: string
  sources: RagSource[]
  error: string
  asking: boolean
  open: boolean
  ts?: number
}

const query = ref('')
const fYearFrom = ref('')
const fYearTo = ref('')
const fVenue = ref('')
const fModels = ref('')
const fDatasets = ref('')
const history = ref<QAItem[]>([])
const listTop = ref<HTMLElement | null>(null)
const busy = computed(() => history.value.some((item) => item.asking))
const displayHistory = computed(() => [...history.value].reverse())
const displayPapers = computed(() =>
  papers.value.slice((page.value - 1) * pageSize, page.value * pageSize),
)
const totalPages = computed(() => Math.max(1, Math.ceil(papers.value.length / pageSize)))
let seq = 0

let pollTimer: number | undefined
let askController: AbortController | null = null

const STORAGE_KEY = 'tsr_kb_history_v1'

function loadHistory() {
  try {
    const raw = localStorage.getItem(STORAGE_KEY)
    if (!raw) return
    const arr = JSON.parse(raw) as QAItem[]
    if (!Array.isArray(arr)) return
    history.value = arr.map((item) => ({ ...item, asking: false, open: false, error: item.error ?? '' }))
    seq = history.value.reduce((max, item) => Math.max(max, item.id || 0), 0)
  } catch {
    /* ignore corrupted storage */
  }
}

function saveHistory() {
  try {
    const slim = history.value
      .filter((item) => item.answer || item.error)
      .slice(-50)
      .map((item) => ({
        id: item.id,
        question: item.question,
        answer: item.answer,
        sources: item.sources,
        error: item.error,
        open: false,
        asking: false,
        ts: item.ts,
      }))
    localStorage.setItem(STORAGE_KEY, JSON.stringify(slim))
  } catch {
    /* ignore quota errors */
  }
}

function clearHistory() {
  history.value = []
  try {
    localStorage.removeItem(STORAGE_KEY)
  } catch {
    /* ignore */
  }
}

function prevPage() {
  if (page.value > 1) page.value -= 1
}

function nextPage() {
  if (page.value < totalPages.value) page.value += 1
}

const PENDING = ['pending', 'parsing', 'embedding']

function statusText(status: string): string {
  const map: Record<string, string> = {
    pending: '等待',
    parsing: '解析中',
    embedding: '向量化中',
    ready: '已就绪',
    failed: '失败',
  }
  return map[status] ?? status
}

async function refresh() {
  loadingList.value = true
  try {
    const res = await listPapers()
    papers.value = res.data.items
    const maxPage = Math.max(1, Math.ceil(papers.value.length / pageSize))
    if (page.value > maxPage) page.value = maxPage
    ensureImpact()
  } catch {
    /* backend may be starting */
  } finally {
    loadingList.value = false
  }
}

function onFileChange(event: Event) {
  const input = event.target as HTMLInputElement
  file.value = input.files && input.files[0] ? input.files[0] : null
}

async function upload() {
  if (!file.value || uploading.value) return
  uploading.value = true
  uploadMsg.value = ''
  uploadError.value = false
  try {
    const res = await uploadPaper(file.value)
    uploadMsg.value = `已上传，正在解析入库（id: ${res.data.id.slice(0, 8)}）…`
    file.value = null
    if (fileInput.value) fileInput.value.value = ''
    await refresh()
    startPolling()
  } catch (err) {
    uploadError.value = true
    uploadMsg.value = err instanceof Error ? err.message : String(err)
  } finally {
    uploading.value = false
  }
}

async function addArxiv() {
  const text = arxivInput.value.trim()
  if (!text || arxivLoading.value) return
  arxivLoading.value = true
  arxivMsg.value = ''
  arxivError.value = false
  try {
    const res = await ingestArxiv(text, 5)
    const created = res.data.created.length
    const skipped = res.data.skipped.length
    arxivMsg.value = `arXiv：新增 ${created} 篇，跳过 ${skipped} 篇，正在解析入库…`
    arxivInput.value = ''
    await refresh()
    startPolling()
  } catch (err) {
    arxivError.value = true
    arxivMsg.value = err instanceof Error ? err.message : String(err)
  } finally {
    arxivLoading.value = false
  }
}

function startPolling() {
  stopPolling()
  let ticks = 0
  pollTimer = window.setInterval(async () => {
    ticks += 1
    await refresh()
    const stillPending = papers.value.some((p) => PENDING.includes(p.status))
    if (!stillPending || ticks >= 30) stopPolling()
  }, 3000)
}

function stopPolling() {
  if (pollTimer) {
    window.clearInterval(pollTimer)
    pollTimer = undefined
  }
}

async function scrollToLatest() {
  await nextTick()
  listTop.value?.scrollIntoView({ behavior: 'smooth', block: 'start' })
}

function toggle(item: QAItem) {
  item.open = !item.open
}

function buildFilters(): RagFilters | undefined {
  const filters: RagFilters = {}
  if (fYearFrom.value.trim()) filters.year_gte = Number(fYearFrom.value)
  if (fYearTo.value.trim()) filters.year_lte = Number(fYearTo.value)
  if (fVenue.value.trim()) filters.venue = fVenue.value.trim()
  const models = fModels.value.split(',').map((s) => s.trim()).filter(Boolean)
  if (models.length) filters.models = models
  const datasets = fDatasets.value.split(',').map((s) => s.trim()).filter(Boolean)
  if (datasets.length) filters.datasets = datasets
  return Object.keys(filters).length ? filters : undefined
}

async function ask() {
  const text = query.value.trim()
  if (!text || busy.value) return
  query.value = ''

  history.value.forEach((entry) => {
    entry.open = false
  })
  history.value.push({
    id: ++seq,
    question: text,
    answer: '',
    sources: [],
    error: '',
    asking: true,
    open: true,
    ts: Date.now(),
  })
  const item = history.value[history.value.length - 1]

  const controller = new AbortController()
  askController = controller
  await scrollToLatest()
  try {
    await streamRagQuery(
      text,
      5,
      buildFilters(),
      (event) => {
        if (event.sources) item.sources = event.sources
        if (event.delta) item.answer += event.delta
        if (event.error) item.error = event.error
      },
      controller.signal,
    )
  } catch (err) {
    const anyErr = err as { name?: string; message?: string }
    if (anyErr?.name !== 'AbortError') {
      item.error = anyErr?.message ? String(anyErr.message) : '检索失败'
    }
  } finally {
    item.asking = false
    askController = null
    saveHistory()
    await scrollToLatest()
  }
}

async function remove(id: string) {
  if (!window.confirm('确定删除这篇论文及其索引吗？')) return
  try {
    await deletePaper(id)
  } catch {
    /* ignore */
  }
  await refresh()
}

function letpubUrl(venue: string): string {
  return `https://www.letpub.com.cn/index.php?page=journalapp&view=search&searchname=${encodeURIComponent(venue)}`
}

function impactLabel(venue: string): string {
  const value = impactCache.value[venue]?.impact_factor
  if (value && /^\d{1,2}\.\d{1,3}$/.test(value) && Number(value) > 0 && Number(value) < 100) {
    return `IF ${value} ↗`
  }
  return 'LetPub 影响因子 ↗'
}

async function ensureImpact(venues?: string[]) {
  const list = venues ?? displayPapers.value.map((p) => (p.venue || '').trim())
  for (const venue of list) {
    if (!venue || impactCache.value[venue] || impactInflight.has(venue)) continue
    impactInflight.add(venue)
    try {
      const res = await journalImpact(venue)
      impactCache.value = { ...impactCache.value, [venue]: res.data }
    } catch {
      /* ignore Lookup failures */
    } finally {
      impactInflight.delete(venue)
    }
  }
}

async function toggleDetail(p: PaperItem) {
  if (expandedId.value === p.id) {
    expandedId.value = null
    return
  }
  expandedId.value = p.id
  if (!detailCache.value[p.id]) {
    try {
      const res = await getPaper(p.id)
      detailCache.value = { ...detailCache.value, [p.id]: res.data }
    } catch {
      /* ignore */
    }
  }
  const venue = (p.venue || '').trim()
  if (venue) ensureImpact([venue])
}

watch(displayPapers, () => {
  ensureImpact()
})

onMounted(() => {
  loadHistory()
  refresh()
})
</script>

<template>
  <div class="kb-page">
    <div class="kb-head">
      <h1>知识库</h1>
      <p>上传论文，构建时间序列预测知识库，并基于检索进行带来源的问答。</p>
    </div>

    <div class="kb-grid">
      <section class="card">
        <h2>上传论文</h2>
        <p class="muted">支持 PDF。上传后自动解析、切分、向量化并写入 Milvus。</p>
        <input ref="fileInput" class="file" type="file" accept="application/pdf" @change="onFileChange" />
        <div class="row">
          <button class="btn" :disabled="!file || uploading" @click="upload">
            {{ uploading ? '上传中…' : '上传' }}
          </button>
        </div>
        <p v-if="uploadMsg" class="msg" :class="{ err: uploadError }">{{ uploadMsg }}</p>

        <div class="source-sep">或从 arXiv 添加</div>
        <div class="row">
          <input
            v-model="arxivInput"
            class="filter-input"
            placeholder="arXiv ID 或关键词，如 2012.07436"
            @keydown.enter="addArxiv"
          />
          <button class="btn" :disabled="!arxivInput.trim() || arxivLoading" @click="addArxiv">
            {{ arxivLoading ? '抓取中…' : '添加' }}
          </button>
        </div>
        <p v-if="arxivMsg" class="msg" :class="{ err: arxivError }">{{ arxivMsg }}</p>
      </section>

      <section class="card">
        <div class="card-head">
          <h2>已入库论文</h2>
          <button class="link" :disabled="loadingList" @click="refresh">刷新</button>
        </div>
        <p v-if="papers.length === 0" class="muted">还没有论文，先上传一篇吧。</p>
        <ul v-else class="paper-list">
          <li v-for="p in displayPapers" :key="p.id" class="paper-row">
            <div class="paper-head" @click="toggleDetail(p)">
              <div class="paper-main">
                <div class="paper-model">{{ p.model_name || '—' }}</div>
                <div class="paper-title">{{ p.title || '（解析中…）' }}</div>
                <div class="paper-meta">
                  <span>{{ p.year || '—' }}</span>
                  <span v-if="p.venue"> · {{ p.venue }}</span>
                  <a
                    v-if="p.venue"
                    class="letpub"
                    :href="letpubUrl(p.venue)"
                    target="_blank"
                    rel="noopener"
                    @click.stop
                    >{{ impactLabel(p.venue) }}</a
                  >
                </div>
              </div>
              <span class="status" :class="p.status">{{ statusText(p.status) }}</span>
              <button class="link danger" @click.stop="remove(p.id)">删除</button>
            </div>

            <div v-if="expandedId === p.id" class="paper-detail">
              <div v-if="!detailCache[p.id]" class="muted">加载结构化信息…</div>
              <template v-else-if="detailCache[p.id]?.insights">
                <div v-if="detailCache[p.id]?.insights?.model_full_name" class="insight-row">
                  <span class="insight-label">模型</span>
                  <span
                    >{{ detailCache[p.id]?.insights?.model_name }}
                    {{ detailCache[p.id]?.insights?.model_full_name }}</span
                  >
                </div>
                <div v-if="detailCache[p.id]?.insights?.research_problem" class="insight-row">
                  <span class="insight-label">研究问题</span>
                  <span>{{ detailCache[p.id]?.insights?.research_problem }}</span>
                </div>
                <div v-if="detailCache[p.id]?.insights?.core_method" class="insight-row">
                  <span class="insight-label">核心方法</span>
                  <span>{{ detailCache[p.id]?.insights?.core_method }}</span>
                </div>
                <div
                  v-if="(detailCache[p.id]?.insights?.innovations || []).length"
                  class="insight-row"
                >
                  <span class="insight-label">创新点</span>
                  <ul class="insight-list">
                    <li
                      v-for="(x, idx) in detailCache[p.id]?.insights?.innovations || []"
                      :key="idx"
                    >
                      {{ x }}
                    </li>
                  </ul>
                </div>
                <div v-if="detailCache[p.id]?.insights?.model_architecture" class="insight-row">
                  <span class="insight-label">模型架构</span>
                  <span>{{ detailCache[p.id]?.insights?.model_architecture }}</span>
                </div>
                <div v-if="(detailCache[p.id]?.insights?.datasets || []).length" class="insight-row">
                  <span class="insight-label">数据集</span>
                  <span>{{ (detailCache[p.id]?.insights?.datasets || []).join('、') }}</span>
                </div>
                <div v-if="(detailCache[p.id]?.insights?.metrics || []).length" class="insight-row">
                  <span class="insight-label">评价指标</span>
                  <span>{{ (detailCache[p.id]?.insights?.metrics || []).join('、') }}</span>
                </div>
                <div v-if="detailCache[p.id]?.insights?.experimental_setup" class="insight-row">
                  <span class="insight-label">实验设置</span>
                  <span>{{ detailCache[p.id]?.insights?.experimental_setup }}</span>
                </div>
              </template>
              <div v-else class="muted">暂无结构化信息（解析中或抽取失败）。</div>
            </div>
          </li>
        </ul>
        <div v-if="papers.length > pageSize" class="pager">
          <button class="link" :disabled="page <= 1" @click="prevPage">上一页</button>
          <span class="pager-info">{{ page }} / {{ totalPages }} · 共 {{ papers.length }} 篇</span>
          <button class="link" :disabled="page >= totalPages" @click="nextPage">下一页</button>
        </div>
      </section>
    </div>

    <section class="card ask-card">
      <div class="card-head">
        <h2>检索问答</h2>
        <button v-if="history.length" class="link danger" @click="clearHistory">清空记录</button>
      </div>

      <details class="filters">
        <summary>筛选条件（可选）</summary>
        <div class="filter-grid">
          <input v-model="fYearFrom" class="filter-input" placeholder="起始年份，如 2020" />
          <input v-model="fYearTo" class="filter-input" placeholder="截止年份，如 2024" />
          <input v-model="fVenue" class="filter-input" placeholder="会议/期刊，如 NeurIPS" />
          <input v-model="fModels" class="filter-input wide" placeholder="模型，逗号分隔，如 Informer,Autoformer" />
          <input v-model="fDatasets" class="filter-input wide" placeholder="数据集，逗号分隔，如 ETTh1,Weather" />
        </div>
      </details>
      <div class="ask-row">
        <input
          v-model="query"
          class="ask-input"
          placeholder="例如：Informer 相比 Transformer 做了哪些改进？"
          @keydown.enter="ask"
        />
        <button class="btn" :disabled="!query.trim() || busy" @click="ask">
          {{ busy ? '生成中…' : '提问' }}
        </button>
      </div>

      <p v-if="history.length === 0" class="muted">还没有问答记录，输入问题开始吧。</p>

      <div class="qa-list">
        <div ref="listTop"></div>
        <div v-for="item in displayHistory" :key="item.id" class="qa-item">
          <button class="qa-question" type="button" @click="toggle(item)">
            <span class="qa-q-badge">问</span>
            <span class="qa-q-text">{{ item.question }}</span>
            <span v-if="item.asking" class="qa-badge-live">生成中…</span>
            <span class="qa-caret" :class="{ open: item.open }">▸</span>
          </button>

          <div v-if="item.open" class="qa-body">
            <p v-if="item.error" class="msg err">{{ item.error }}</p>
            <p v-else-if="item.asking && !item.answer" class="muted">正在检索并生成…</p>

            <div v-if="item.answer" class="answer-text">
              {{ item.answer }}<span v-if="item.asking" class="caret">▍</span>
            </div>

            <div v-if="item.sources.length" class="sources">
              <h3>来源</h3>
              <ol>
                <li v-for="(s, i) in item.sources" :key="s.id" class="source">
                  <div class="source-title">
                    [{{ i + 1 }}] {{ s.title || '（无标题）' }} · {{ s.section }} (p.{{ s.page }})<span
                      v-if="s.venue"
                    >
                      · {{ s.venue }}</span
                    >
                  </div>
                  <div class="source-text">{{ s.text }}</div>
                </li>
              </ol>
            </div>
          </div>
        </div>
      </div>
    </section>
  </div>
</template>

<style scoped>
.kb-page {
  max-width: 1040px;
  margin: 0 auto;
  padding: 40px 24px 64px;
}

.kb-head h1 {
  margin: 0 0 6px;
  font-size: 22px;
  color: var(--text);
}

.kb-head p {
  margin: 0 0 24px;
  color: var(--text-2);
  font-size: 14px;
}

.kb-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 16px;
}

.card {
  background: var(--color-surface);
  border: 1px solid var(--line);
  border-radius: var(--radius-lg);
  padding: 20px;
  box-shadow: var(--shadow-sm);
}

.card h2 {
  margin: 0 0 10px;
  font-size: 15px;
  color: var(--text);
}

.card-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
}

.muted {
  color: var(--text-2);
  font-size: 13px;
  margin: 0 0 12px;
}

.file {
  display: block;
  width: 100%;
  font-size: 13px;
  margin-bottom: 12px;
}

.row {
  display: flex;
  align-items: center;
  gap: 10px;
}

.source-sep {
  margin: 14px 0 8px;
  font-size: 12px;
  color: var(--text-2);
}

.btn {
  padding: 9px 16px;
  border: none;
  border-radius: 10px;
  background: var(--navy);
  color: #fff;
  font-size: 13px;
  cursor: pointer;
}

.btn:disabled {
  opacity: 0.45;
  cursor: not-allowed;
}

.link {
  border: none;
  background: none;
  color: var(--brand);
  font-size: 13px;
  cursor: pointer;
}

.link:disabled {
  opacity: 0.5;
}

.link.danger {
  color: var(--color-danger-strong);
}

.msg {
  margin: 10px 0 0;
  font-size: 13px;
  color: var(--color-success);
}

.msg.err {
  color: var(--color-danger-strong);
}

.paper-list {
  list-style: none;
  margin: 0;
  padding: 0;
  max-height: 320px;
  overflow-y: auto;
}

.paper-row {
  padding: 10px 0;
  border-bottom: 1px solid var(--line);
}

.paper-row:last-child {
  border-bottom: none;
}

.paper-main {
  flex: 1;
  min-width: 0;
}

.paper-model {
  font-size: 15px;
  font-weight: 700;
  color: var(--text);
  line-height: 1.3;
}

.paper-title {
  font-size: 12px;
  color: var(--text-2);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.paper-meta {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 6px;
  font-size: 12px;
  color: var(--text-2);
}

.letpub {
  color: var(--brand);
  font-size: 12px;
  text-decoration: none;
}

.letpub:hover {
  text-decoration: underline;
}

.paper-head {
  display: flex;
  align-items: center;
  gap: 10px;
  cursor: pointer;
}

.paper-detail {
  margin-top: 10px;
  padding: 10px 12px;
  border-radius: 10px;
  background: var(--color-surface-subtle);
  border: 1px solid var(--line);
}

.insight-row {
  display: flex;
  gap: 10px;
  margin-bottom: 6px;
  font-size: 12.5px;
  color: var(--text);
  line-height: 1.6;
}

.insight-row:last-child {
  margin-bottom: 0;
}

.insight-label {
  flex: 0 0 64px;
  color: var(--text-2);
  font-weight: 600;
}

.insight-list {
  margin: 0;
  padding-left: 16px;
}

.pager {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-top: 10px;
}

.pager-info {
  font-size: 12px;
  color: var(--text-2);
}

.status {
  font-size: 12px;
  padding: 3px 9px;
  border-radius: 999px;
  background: var(--color-surface-muted);
  color: var(--color-text-subtle);
}

.status.ready {
  background: var(--color-success-soft);
  color: var(--color-success);
}

.status.failed {
  background: var(--color-danger-soft);
  color: var(--color-danger-strong);
}

.ask-card {
  margin-top: 16px;
}

.filters {
  margin-top: 12px;
  border: 1px solid var(--line);
  border-radius: 10px;
  padding: 10px 12px;
  background: var(--color-surface-subtle);
}

.filters summary {
  cursor: pointer;
  font-size: 13px;
  color: var(--text-2);
  user-select: none;
}

.filter-grid {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  margin-top: 10px;
}

.filter-input {
  flex: 1 1 160px;
  min-width: 140px;
  padding: 8px 10px;
  border: 1px solid var(--line);
  border-radius: 8px;
  font-size: 13px;
  outline: none;
}

.filter-input.wide {
  flex-basis: 240px;
}

.filter-input:focus {
  border-color: var(--color-accent-border);
}

.qa-list {
  display: flex;
  flex-direction: column;
  gap: 14px;
  margin-top: 16px;
}

.qa-item {
  border: 1px solid var(--line);
  border-radius: var(--radius-md);
  padding: 14px 16px;
  background: var(--color-surface);
}

.qa-question {
  display: flex;
  align-items: center;
  gap: 8px;
  width: 100%;
  padding: 0;
  border: none;
  background: none;
  font-family: inherit;
  font-size: 14px;
  font-weight: 600;
  color: var(--text);
  text-align: left;
  cursor: pointer;
}

.qa-q-text {
  flex: 1;
  min-width: 0;
}

.qa-caret {
  flex: 0 0 auto;
  color: var(--text-2);
  font-size: 12px;
  transform: rotate(0deg);
  transition: transform var(--motion-state) var(--motion-ease-out);
}

.qa-caret.open {
  transform: rotate(90deg);
}

.qa-badge-live {
  flex: 0 0 auto;
  padding: 2px 8px;
  border-radius: 999px;
  background: var(--brand-soft);
  color: var(--brand);
  font-size: 11px;
  font-weight: 500;
}

.qa-body {
  margin-top: 12px;
}

.qa-q-badge {
  flex: 0 0 auto;
  display: inline-grid;
  place-items: center;
  width: 20px;
  height: 20px;
  border-radius: 6px;
  background: var(--brand);
  color: var(--color-on-accent);
  font-size: 11px;
  font-weight: 600;
}

.ask-row {
  display: flex;
  gap: 10px;
}

.ask-input {
  flex: 1;
  padding: 10px 14px;
  border: 1px solid var(--line);
  border-radius: 10px;
  font-size: 14px;
  outline: none;
}

.ask-input:focus {
  border-color: var(--color-accent-border);
}

.answer {
  margin-top: 18px;
}

.answer h3,
.sources h3 {
  margin: 0 0 8px;
  font-size: 14px;
  color: var(--text);
}

.answer-text {
  white-space: pre-wrap;
  line-height: 1.7;
  font-size: 14px;
  color: var(--text);
  background: var(--color-surface-subtle);
  border: 1px solid var(--line);
  border-radius: var(--radius-md);
  padding: 14px 16px;
}

.caret {
  display: inline-block;
  margin-left: 2px;
  color: var(--brand);
  animation: caret-blink 1s steps(1) infinite;
}

@keyframes caret-blink {
  50% {
    opacity: 0;
  }
}

.sources {
  margin-top: 18px;
}

.sources ol {
  margin: 0;
  padding-left: 20px;
}

.source {
  margin-bottom: 12px;
}

.source-title {
  font-size: 13px;
  font-weight: 600;
  color: var(--text);
  margin-bottom: 4px;
}

.source-text {
  font-size: 12.5px;
  color: var(--text-2);
  line-height: 1.6;
  white-space: pre-wrap;
}

@media (max-width: 820px) {
  .kb-grid {
    grid-template-columns: minmax(0, 1fr);
  }

  .card {
    min-width: 0;
  }
}

@media (max-width: 640px) {
  .filter-input,
  .ask-input {
    font-size: 16px;
  }
}
</style>
