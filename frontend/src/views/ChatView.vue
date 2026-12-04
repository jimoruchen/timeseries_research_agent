<script setup lang="ts">
import { computed, nextTick, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import { listPapers, streamChat, type ChatMessage, type PaperItem } from '@/api/client'
import AppIcon from '@/components/AppIcon.vue'
import HomeView from '@/views/HomeView.vue'
import { deriveTitle, getSession, newSession, upsertSession, type ChatSession } from '@/utils/chatStore'
import { renderMarkdown } from '@/utils/markdown'

const router = useRouter()
const route = useRoute()

const question = ref('')
const messages = ref<ChatMessage[]>([])
const sessionId = ref<string | null>(null)
const sending = ref(false)
const errorMsg = ref('')
const endRef = ref<HTMLElement | null>(null)
let controller: AbortController | null = null

const currentId = ref<string | null>(null)

function applySession(session: ChatSession | null) {
  if (session) {
    messages.value = session.messages.slice()
    sessionId.value = session.sessionId
    currentId.value = session.id
  } else {
    messages.value = []
    sessionId.value = null
    currentId.value = null
  }
  nextTick(() => void scrollToBottom())
}

function loadFromRoute() {
  const sid = route.query.session
  const session = typeof sid === 'string' ? getSession(sid) : undefined
  applySession(session ?? null)
}

function persistCurrent() {
  if (!messages.value.length) return
  const existing = currentId.value ? getSession(currentId.value) : undefined
  const session: ChatSession = existing ?? newSession()
  session.messages = messages.value.slice(-100)
  session.sessionId = sessionId.value
  if (!session.title || session.title === '新对话') session.title = deriveTitle(messages.value)
  session.updatedAt = Date.now()
  upsertSession(session)
  currentId.value = session.id
  if (route.query.session !== session.id) {
    router.replace({ path: '/chat', query: { session: session.id } })
  }
}

const isChat = computed(() => messages.value.length > 0)

// On the 会话 route with no active session, show the conversation history list.
const showHistory = computed(
  () => route.path === '/chat' && route.query.new !== '1' && !route.query.session && !isChat.value,
)

const chips = [
  { label: '搜索相关论文', icon: 'document', prompt: '帮我检索时间序列预测领域与「」相关的重要论文。' },
  { label: '分析数据集', icon: 'chart', prompt: '我想分析一个时间序列数据集，请告诉我应该关注哪些数据质量与统计特征。' },
  { label: '生成实验代码', icon: 'code', prompt: '请给我一份时间序列预测模型复现所需的实验代码框架。' },
  { label: '撰写开题报告', icon: 'book', prompt: '帮我梳理时间序列预测方向的研究现状，用于撰写开题报告。' },
]

const features = [
  { icon: 'document', title: '论文与知识检索', desc: '检索海量论文与开源代码', to: '/knowledge' },
  { icon: 'chart', title: '数据分析与预处理', desc: '探索数据特征，推荐处理方案', to: '/data' },
  { icon: 'book', title: '文献综述与开题辅助', desc: '梳理研究现状，生成研究报告', to: '/literature' },
  { icon: 'report', title: '实验报告生成', desc: '分析结果，生成科研报告', to: '/experiments' },
  { icon: 'star', title: '科研经验沉淀', desc: '记录过程，沉淀可复用经验', to: '/experiences' },
  { icon: 'code', title: '代码复现与调试', desc: '生成执行指南，解决代码问题', to: '/repro' },
]

const recentTasks = [
  { title: '分析某时序预测问题的建模方案', time: '今天 14:32', to: '/workbench' },
  { title: '复现 Informer 模型在 ETTh1 数据集上的结果', time: '昨天 17:20', to: '/repro' },
  { title: '生成缺失值序列的预处理方案', time: '前天 21:15', to: '/data' },
]

const tips = [
  '最新的时序预测方法有哪些？',
  '如何处理多变量时间序列缺失？',
  '帮我分析这组实验结果',
]

interface ActivityItem {
  title: string
  time: string
}

interface TimedActivity extends ActivityItem {
  ts: number
}

const activity = ref<ActivityItem[]>([])

function relTime(iso?: string | null): string {
  if (!iso) return ''
  const t = new Date(iso).getTime()
  if (Number.isNaN(t)) return ''
  const min = Math.floor((Date.now() - t) / 60000)
  if (min < 1) return '刚刚'
  if (min < 60) return `${min} 分钟前`
  const hr = Math.floor(min / 60)
  if (hr < 24) return `${hr} 小时前`
  return `${Math.floor(hr / 24)} 天前`
}

function truncate(text: string, n: number): string {
  return text.length > n ? `${text.slice(0, n)}…` : text
}

function paperActivity(p: PaperItem): TimedActivity {
  const name = p.model_name || p.title || '未命名论文'
  const verb = p.status === 'ready' ? '完成入库' : p.status === 'failed' ? '入库失败' : '正在解析'
  const parsed = p.created_at ? new Date(p.created_at).getTime() : 0
  return {
    title: `${verb}：${name}`,
    time: relTime(p.created_at),
    ts: Number.isNaN(parsed) ? 0 : parsed,
  }
}

function recentQuestions(): TimedActivity[] {
  try {
    const raw = localStorage.getItem('tsr_kb_history_v1')
    if (!raw) return []
    const arr = JSON.parse(raw) as { question?: string; ts?: number }[]
    if (!Array.isArray(arr)) return []
    return arr
      .filter((x) => x.question && typeof x.ts === 'number')
      .slice(-3)
      .map((x) => ({
        title: `最近提问：${truncate(x.question as string, 20)}`,
        time: relTime(new Date(x.ts as number).toISOString()),
        ts: x.ts as number,
      }))
  } catch {
    return []
  }
}

onMounted(async () => {
  loadFromRoute()
  let items: TimedActivity[] = []
  try {
    const res = await listPapers()
    items = res.data.items.map(paperActivity)
  } catch {
    items = []
  }
  activity.value = items
    .concat(recentQuestions())
    .filter((x) => x.ts > 0)
    .sort((a, b) => b.ts - a.ts)
    .slice(0, 4)
    .map(({ title, time }) => ({ title, time }))
})

watch(
  () => route.query.session,
  (sid) => {
    if (sending.value) return
    if (typeof sid === 'string' && sid === currentId.value) return
    loadFromRoute()
  },
)

watch(
  () => route.path,
  (path) => {
    if (path === '/' && messages.value.length && !sending.value) {
      messages.value = []
      sessionId.value = null
      currentId.value = null
    }
  },
)

function go(to: string) {
  if (to) router.push(to)
}

async function scrollToBottom() {
  await nextTick()
  endRef.value?.scrollIntoView({ behavior: 'smooth', block: 'end' })
}

function reset() {
  controller?.abort()
  controller = null
  messages.value = []
  sessionId.value = null
  currentId.value = null
  question.value = ''
  sending.value = false
  errorMsg.value = ''
  if (route.query.session) router.replace({ path: '/chat' })
}

function useChip(prompt: string) {
  question.value = prompt
}

async function onSend() {
  const text = question.value.trim()
  if (!text || sending.value) return

  errorMsg.value = ''
  messages.value.push({ role: 'user', content: text })
  question.value = ''
  persistCurrent()

  // History to send excludes the empty assistant placeholder below.
  const history = messages.value.map((m) => ({ role: m.role, content: m.content }))

  messages.value.push({ role: 'assistant', content: '' })
  const assistant = messages.value[messages.value.length - 1]
  sending.value = true
  await scrollToBottom()

  controller = new AbortController()
  try {
    await streamChat(
      history,
      sessionId.value,
      (event) => {
        if (event.session_id) sessionId.value = event.session_id
        if (event.delta) {
          assistant.content += event.delta
          scrollToBottom()
        }
        if (event.error) {
          errorMsg.value = event.error
        }
      },
      controller.signal,
    )
    if (!assistant.content) assistant.content = '（模型未返回内容，请重试）'
  } catch (err) {
    const anyErr = err as { name?: string; message?: string }
    if (anyErr?.name === 'AbortError') {
      if (!assistant.content) assistant.content = '（已取消）'
    } else {
      errorMsg.value = `对话失败：${anyErr?.message ?? String(err)}`
      if (!assistant.content) {
        assistant.content = '（未能获取回复，请检查后端服务与 LLM 配置）'
      }
    }
  } finally {
    sending.value = false
    controller = null
    persistCurrent()
    await scrollToBottom()
  }
}
</script>

<template>
  <HomeView v-if="showHistory" />
  <div v-else class="chat-page" :class="{ 'page-chat': isChat || route.path === '/chat' }">
    <div
      class="chat-inner"
      :class="{
        'is-chat': isChat,
        compose: !isChat && route.path === '/chat',
        landing: !isChat && route.path === '/',
      }"
    >
      <template v-if="!isChat && route.path === '/'">
        <header class="hero">
          <div class="hero-text">
            <span class="hero-eyebrow">时间序列 · 科研工作台</span>
            <h1 class="hero-title">研究时间序列，<br />从检索走到复现</h1>
            <p class="hero-sub">检索论文、剖析数据、复现实验 — 每条结论都附来源。</p>
            <button class="hero-history" type="button" @click="go('/chat')">
              <AppIcon name="document" :size="15" /> 查看历史对话
            </button>
          </div>
          <svg class="hero-signal" viewBox="0 0 220 72" preserveAspectRatio="none" aria-hidden="true">
            <polyline
              points="0,54 18,44 36,50 54,28 72,38 90,18 108,32 126,14 144,26 162,12 180,22 198,18 220,30"
            />
            <line class="hero-axis" x1="0" y1="60" x2="220" y2="60" />
          </svg>
        </header>
      </template>

      <div v-if="isChat || route.path === '/chat'" class="chat-header">
        <span class="chat-title">科研对话</span>
        <button class="link" type="button" @click="reset">
          <AppIcon name="chat" :size="14" /> 新建对话
        </button>
      </div>

      <div v-if="isChat" class="conversation">
        <div v-for="(m, i) in messages" :key="i" class="msg" :class="m.role">
          <div class="bubble" :class="m.role">
            <span v-if="!m.content" class="typing"><i></i><i></i><i></i></span>
            <div v-else-if="m.role === 'assistant'" class="md" v-html="renderMarkdown(m.content)"></div>
            <span v-else class="bubble-text">{{ m.content }}</span>
          </div>
        </div>
        <div ref="endRef"></div>
      </div>

      <div class="ask-box">
        <textarea
          v-model="question"
          class="ask-input"
          :rows="isChat ? 1 : 2"
          :placeholder="
            isChat
              ? '继续追问…'
              : '有什么科研问题想和我探讨吗？例如：分析某篇论文的方法、设计实验方案…'
          "
          @keydown.enter.exact.prevent="onSend"
        ></textarea>
        <button
          class="ask-send"
          type="button"
          :disabled="!question.trim() || sending"
          aria-label="发送"
          @click="onSend"
        >
          <AppIcon name="send" :size="18" />
        </button>
      </div>

      <div v-if="errorMsg" class="error">{{ errorMsg }}</div>

      <template v-if="!isChat && route.path === '/'">
        <div class="chips">
          <button v-for="chip in chips" :key="chip.label" class="chip" type="button" @click="useChip(chip.prompt)">
            <AppIcon :name="chip.icon" :size="16" />
            <span>{{ chip.label }}</span>
          </button>
        </div>

        <section class="block">
          <div class="block-head">
            <h2>你可以试试这些功能</h2>
            <button class="link" type="button" @click="go('/knowledge')">
              查看全部 <AppIcon name="arrow-right" :size="14" />
            </button>
          </div>
          <div class="cap-panel">
            <button
              v-for="feature in features"
              :key="feature.title"
              class="cap-row"
              type="button"
              @click="go(feature.to)"
            >
              <span class="cap-icon"><AppIcon :name="feature.icon" :size="18" /></span>
              <span class="cap-body">
                <span class="cap-title">{{ feature.title }}</span>
                <span class="cap-desc">{{ feature.desc }}</span>
              </span>
              <AppIcon name="arrow-right" :size="15" class="cap-arrow" />
            </button>
          </div>
        </section>

        <section class="block">
          <div class="block-head">
            <h2>最近任务</h2>
            <button class="link" type="button" @click="go('/workbench')">
              查看全部 <AppIcon name="arrow-right" :size="14" />
            </button>
          </div>
          <ul class="task-list">
            <li v-for="task in recentTasks" :key="task.title" class="task-row" @click="go(task.to)">
              <span class="task-icon"><AppIcon name="doc" :size="16" /></span>
              <span class="task-title">{{ task.title }}</span>
              <span class="task-time">{{ task.time }}</span>
              <AppIcon name="arrow-right" :size="14" class="task-arrow" />
            </li>
          </ul>
        </section>
      </template>

      <aside v-if="!isChat && route.path === '/'" class="home-rail">
        <section class="rail-section">
          <h3 class="rail-title"><span class="rail-bar"></span>科研工作提示</h3>
          <div class="tip-card">
            <div class="tip-head">
              <span class="tip-icon"><AppIcon name="bulb" :size="18" /></span>
              <span>试试这样问我</span>
            </div>
            <ul class="tip-list">
              <li v-for="t in tips" :key="t">
                <button type="button" class="tip-q" @click="useChip(t)">“{{ t }}”</button>
              </li>
            </ul>
          </div>
        </section>

        <div class="rail-divider"></div>

        <section class="rail-section">
          <div class="rail-head-row">
            <h3 class="rail-title"><span class="rail-bar"></span>最新动态</h3>
            <button class="link" type="button" @click="go('/knowledge')">
              查看全部 <AppIcon name="arrow-right" :size="13" />
            </button>
          </div>
          <ul class="activity">
            <li
              v-for="a in activity"
              :key="a.title"
              class="activity-item"
              @click="go('/knowledge')"
            >
              <span class="activity-dot"></span>
              <div class="activity-body">
                <span class="activity-title">{{ a.title }}</span>
                <span v-if="a.time" class="activity-time">{{ a.time }}</span>
              </div>
            </li>
            <li v-if="activity.length === 0" class="activity-empty">暂无动态</li>
          </ul>
        </section>
      </aside>
    </div>
  </div>
</template>

<style scoped>
.chat-page {
  display: flex;
  justify-content: center;
  min-height: 100%;
  padding: 48px 24px 64px;
}

.chat-page.page-chat {
  height: 100%;
  padding: 20px 24px;
  box-sizing: border-box;
}

.chat-inner {
  display: flex;
  flex-direction: column;
  align-items: stretch;
  width: 100%;
  max-width: 920px;
}

.chat-inner.is-chat {
  max-width: 860px;
  height: 100%;
}

.chat-inner.compose {
  max-width: 860px;
  height: 100%;
}

.chat-inner.compose .ask-box {
  margin-top: auto;
}

/* landing: main column + right rail */
.chat-inner.landing {
  display: grid;
  grid-template-columns: minmax(0, 1fr) 320px;
  column-gap: 32px;
  align-items: start;
  max-width: 1160px;
}

.chat-inner.landing > *:not(.home-rail) {
  grid-column: 1;
}

.hero {
  display: flex;
  align-items: flex-end;
  justify-content: space-between;
  gap: 24px;
  margin-bottom: 24px;
}

.hero-eyebrow {
  display: inline-block;
  font-size: var(--fs-1);
  font-weight: 600;
  letter-spacing: 0.14em;
  text-transform: uppercase;
  color: var(--color-accent);
}

.hero-title {
  margin: 10px 0;
  font-size: var(--fs-8);
  line-height: 1.12;
  font-weight: 700;
  letter-spacing: -0.02em;
  color: var(--text);
}

.hero-sub {
  margin: 0;
  font-size: var(--fs-3);
  color: var(--text-2);
}

.hero-history {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  margin-top: 16px;
  padding: 8px 14px;
  border: 1px solid var(--line);
  border-radius: 9px;
  background: var(--color-surface);
  color: var(--text);
  font-size: var(--fs-2);
  font-weight: 500;
  cursor: pointer;
  transition: border-color var(--motion-click) var(--motion-ease-out),
    background var(--motion-click) var(--motion-ease-out);
}

.hero-history:hover {
  border-color: var(--color-accent-border);
  background: var(--color-surface-subtle);
}

.hero-signal {
  flex: 0 0 220px;
  width: 220px;
  height: 72px;
  margin-bottom: 6px;
  fill: none;
  stroke: var(--color-accent);
  stroke-width: 1.8;
  stroke-linecap: round;
  stroke-linejoin: round;
}

.hero-signal .hero-axis {
  stroke: var(--line);
  stroke-width: 1;
}

/* right rail */
.home-rail {
  grid-column: 2;
  grid-row: 1 / span 100;
  position: sticky;
  top: 8px;
  align-self: start;
  display: flex;
  flex-direction: column;
  gap: 22px;
}

.rail-section {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.rail-title {
  display: flex;
  align-items: center;
  gap: 8px;
  margin: 0;
  font-size: var(--fs-3);
  font-weight: 700;
  color: var(--text);
}

.rail-bar {
  width: 3px;
  height: 16px;
  border-radius: 2px;
  background: var(--color-accent);
}

.tip-card {
  padding: 16px;
  border-radius: var(--radius-lg);
  background: var(--color-accent-soft);
}

.tip-head {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: var(--fs-3);
  font-weight: 600;
  color: var(--text);
}

.tip-icon {
  display: inline-grid;
  place-items: center;
  color: var(--color-accent);
}

.tip-list {
  display: flex;
  flex-direction: column;
  gap: 10px;
  margin: 12px 0 0;
  padding: 0;
  list-style: none;
}

.tip-q {
  padding: 0;
  border: none;
  background: none;
  text-align: left;
  font-family: inherit;
  font-size: var(--fs-2);
  line-height: 1.6;
  color: var(--text);
  cursor: pointer;
  transition: color var(--motion-click) var(--motion-ease-out);
}

.tip-q:hover {
  color: var(--color-accent);
}

.rail-divider {
  height: 1px;
  background: var(--line);
}

.rail-head-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
}

.activity {
  display: flex;
  flex-direction: column;
  gap: 16px;
  margin: 0;
  padding: 0;
  list-style: none;
}

.activity-item {
  display: flex;
  gap: 10px;
  cursor: pointer;
}

.activity-item:hover .activity-title {
  color: var(--color-accent);
}

.activity-empty {
  font-size: var(--fs-2);
  color: var(--text-2);
}

.activity-dot {
  flex: 0 0 auto;
  width: 6px;
  height: 6px;
  margin-top: 7px;
  border-radius: 50%;
  background: var(--color-accent);
}

.activity-body {
  display: flex;
  flex-direction: column;
  gap: 4px;
  min-width: 0;
}

.activity-title {
  font-size: var(--fs-2);
  line-height: 1.5;
  color: var(--text);
}

.activity-time {
  font-size: var(--fs-1);
  color: var(--text-2);
}

.chat-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  width: 100%;
  margin-bottom: 14px;
}

.chat-title {
  font-size: 16px;
  font-weight: 600;
  color: var(--text);
}

.conversation {
  display: flex;
  flex-direction: column;
  gap: 14px;
  width: 100%;
  max-height: 54vh;
  overflow-y: auto;
  padding: 4px 2px 16px;
}

.chat-inner.is-chat .conversation {
  flex: 1 1 auto;
  min-height: 0;
  max-height: none;
}

.chat-inner.is-chat .ask-box {
  flex: 0 0 auto;
  margin-top: 10px;
}

.msg {
  display: flex;
  width: 100%;
}

.msg.user {
  justify-content: flex-end;
}

.msg.assistant {
  justify-content: flex-start;
}

.bubble {
  max-width: 78%;
  padding: 11px 14px;
  border-radius: 14px;
  font-size: 14px;
  line-height: 1.65;
  white-space: pre-wrap;
  word-break: break-word;
}

.bubble.user {
  background: var(--brand);
  color: var(--color-on-accent);
  border-bottom-right-radius: 4px;
}

.bubble.assistant {
  background: var(--color-surface);
  border: 1px solid var(--line);
  color: var(--text);
  border-bottom-left-radius: 4px;
}

.bubble-text {
  white-space: pre-wrap;
}

/* rendered markdown + math inside assistant bubbles */
.bubble .md {
  white-space: normal;
}

.md > :first-child {
  margin-top: 0;
}

.md > :last-child {
  margin-bottom: 0;
}

.md p {
  margin: 0 0 8px;
}

.md ul,
.md ol {
  margin: 0 0 8px;
  padding-left: 20px;
}

.md li {
  margin: 2px 0;
}

.md h1,
.md h2,
.md h3,
.md h4 {
  margin: 12px 0 6px;
  line-height: 1.3;
}

.md h1 {
  font-size: 1.3em;
}

.md h2 {
  font-size: 1.2em;
}

.md h3 {
  font-size: 1.1em;
}

.md code {
  padding: 1px 5px;
  border-radius: 4px;
  background: var(--color-surface-muted);
  font-family: var(--font-mono);
  font-size: 0.92em;
}

.md pre {
  margin: 0 0 8px;
  padding: 10px 12px;
  border-radius: 8px;
  background: var(--color-surface-muted);
  overflow-x: auto;
}

.md pre code {
  padding: 0;
  background: none;
}

.md blockquote {
  margin: 0 0 8px;
  padding-left: 12px;
  border-left: 3px solid var(--line);
  color: var(--text-2);
}

.md a {
  color: var(--brand);
  text-decoration: underline;
}

.md table {
  margin: 0 0 8px;
  border-collapse: collapse;
}

.md th,
.md td {
  padding: 4px 8px;
  border: 1px solid var(--line);
}

.md .katex {
  font-size: 1.05em;
}

.md .katex-display {
  padding: 2px 0;
  overflow-x: auto;
  overflow-y: hidden;
}

.typing {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  height: 20px;
}

.typing i {
  display: inline-block;
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: var(--color-icon-muted);
  animation: blink 1.2s var(--motion-ease-out) infinite;
}

.typing i:nth-child(2) {
  animation-delay: 0.2s;
}

.typing i:nth-child(3) {
  animation-delay: 0.4s;
}

@keyframes blink {
  0%,
  80%,
  100% {
    opacity: 0.3;
  }
  40% {
    opacity: 1;
  }
}

.ask-box {
  display: flex;
  align-items: flex-end;
  gap: 12px;
  width: 100%;
  padding: 14px 16px;
  background: var(--color-surface);
  border: 1px solid var(--line);
  border-radius: var(--radius-lg);
  box-shadow: var(--shadow-md);
}

.ask-input {
  flex: 1;
  min-height: 44px;
  max-height: 140px;
  border: none;
  outline: none;
  resize: none;
  background: transparent;
  color: var(--text);
  font-family: inherit;
  font-size: 14px;
  line-height: 1.6;
}

.ask-input::placeholder {
  color: var(--color-placeholder);
}

.ask-send {
  display: grid;
  place-items: center;
  width: 38px;
  height: 38px;
  border: none;
  border-radius: 12px;
  background: var(--color-ink);
  color: var(--color-on-accent);
  cursor: pointer;
  transition: background var(--motion-click) var(--motion-ease-out),
    opacity var(--motion-click) var(--motion-ease-out);
}

.ask-send:disabled {
  opacity: 0.4;
  cursor: not-allowed;
}

.ask-send:not(:disabled):hover {
  background: var(--color-ink-hover);
}

.error {
  width: 100%;
  margin-top: 10px;
  padding: 10px 14px;
  border-radius: 10px;
  background: var(--color-danger-soft);
  color: var(--color-danger-strong);
  font-size: 13px;
}

.chips {
  display: flex;
  flex-wrap: wrap;
  gap: 10px;
  justify-content: flex-start;
  margin-top: 18px;
}

.chip {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 8px 14px;
  border: 1px solid var(--line);
  border-radius: 999px;
  background: var(--color-surface);
  color: var(--color-text-subtle);
  font-size: 13px;
  cursor: pointer;
  transition: border-color var(--motion-click) var(--motion-ease-out),
    background var(--motion-click) var(--motion-ease-out),
    color var(--motion-click) var(--motion-ease-out);
}

.chip:hover {
  border-color: var(--color-accent-border);
  background: var(--brand-soft);
  color: var(--brand);
}

.block {
  width: 100%;
  margin-top: 40px;
}

.block-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 14px;
}

.block-head h2 {
  margin: 0;
  font-size: 15px;
  font-weight: 600;
  color: var(--text);
}

.link {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  border: none;
  background: none;
  color: var(--text-2);
  font-size: 13px;
  cursor: pointer;
}

.link:hover {
  color: var(--brand);
}

.cap-panel {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 1px;
  background: var(--line);
  border: 1px solid var(--line);
  border-radius: var(--radius-lg);
  overflow: hidden;
}

.cap-row {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 16px;
  border: none;
  background: var(--color-surface);
  text-align: left;
  cursor: pointer;
  transition: background var(--motion-click) var(--motion-ease-out);
}

.cap-row:hover {
  background: var(--color-surface-muted);
}

.cap-icon {
  display: grid;
  place-items: center;
  flex: 0 0 34px;
  width: 34px;
  height: 34px;
  border-radius: var(--radius-sm);
  background: var(--color-accent-soft);
  color: var(--color-accent);
}

.cap-body {
  display: flex;
  flex: 1;
  flex-direction: column;
  gap: 2px;
  min-width: 0;
}

.cap-title {
  font-size: var(--fs-3);
  font-weight: 600;
  color: var(--text);
}

.cap-desc {
  font-size: var(--fs-1);
  line-height: 1.45;
  color: var(--text-2);
}

.cap-arrow {
  color: var(--color-icon-muted);
  transition: color var(--motion-click) var(--motion-ease-out);
}

.cap-row:hover .cap-arrow {
  color: var(--color-accent);
}

.task-list {
  margin: 0;
  padding: 0;
  list-style: none;
  background: var(--color-surface);
  border: 1px solid var(--line);
  border-radius: 14px;
  overflow: hidden;
}

.task-row {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 14px 16px;
  border-bottom: 1px solid var(--line);
  cursor: pointer;
}

.task-row:last-child {
  border-bottom: none;
}

.task-row:hover {
  background: var(--color-surface-subtle);
}

.task-icon {
  display: grid;
  place-items: center;
  flex: 0 0 30px;
  width: 30px;
  height: 30px;
  border-radius: 9px;
  background: var(--color-surface-muted);
  color: var(--color-text-subtle);
}

.task-title {
  flex: 1;
  font-size: 13.5px;
  color: var(--text);
}

.task-time {
  font-size: 12px;
  color: var(--text-2);
}

.task-arrow {
  color: var(--color-icon-muted);
}

@media (max-width: 1024px) {
  .chat-inner.landing {
    grid-template-columns: 1fr;
    max-width: 920px;
  }

  .home-rail {
    grid-column: 1;
    grid-row: auto;
    position: static;
  }
}

@media (max-width: 900px) {
  .cap-panel {
    grid-template-columns: 1fr;
  }
}

@media (max-width: 640px) {
  .chat-page {
    padding: 28px 16px 48px;
  }

  .hero {
    flex-direction: column;
    align-items: stretch;
  }

  .hero-title {
    font-size: var(--fs-7);
  }

  .hero-signal {
    flex-basis: auto;
    width: 100%;
    height: 52px;
  }

  .ask-input {
    font-size: 16px;
  }

  .bubble {
    max-width: 88%;
  }
}
</style>
