<script setup lang="ts">
import { computed, nextTick, ref } from 'vue'
import { useRouter } from 'vue-router'

import { streamChat, type ChatMessage } from '@/api/client'
import AppIcon from '@/components/AppIcon.vue'

const router = useRouter()

const question = ref('')
const messages = ref<ChatMessage[]>([])
const sessionId = ref<string | null>(null)
const sending = ref(false)
const errorMsg = ref('')
const endRef = ref<HTMLElement | null>(null)
let controller: AbortController | null = null

const isChat = computed(() => messages.value.length > 0)

const chips = [
  { label: '搜索相关论文', icon: 'document', prompt: '帮我检索时间序列预测领域与「」相关的重要论文。' },
  { label: '分析数据集', icon: 'chart', prompt: '我想分析一个时间序列数据集，请告诉我应该关注哪些数据质量与统计特征。' },
  { label: '生成实验代码', icon: 'code', prompt: '请给我一份时间序列预测模型复现所需的实验代码框架。' },
  { label: '撰写开题报告', icon: 'book', prompt: '帮我梳理时间序列预测方向的研究现状，用于撰写开题报告。' },
]

const features = [
  { icon: 'document', color: 'blue', title: '论文与知识检索', desc: '检索海量论文与开源代码', to: '/knowledge' },
  { icon: 'chart', color: 'green', title: '数据分析与预处理', desc: '探索数据特征，推荐处理方案', to: '/data' },
  { icon: 'book', color: 'purple', title: '文献综述与开题辅助', desc: '梳理研究现状，生成研究报告', to: '/literature' },
  { icon: 'report', color: 'orange', title: '实验报告生成', desc: '分析结果，生成科研报告', to: '/experiments' },
  { icon: 'star', color: 'amber', title: '科研经验沉淀', desc: '记录过程，沉淀可复用经验', to: '/experiences' },
  { icon: 'code', color: 'blue', title: '代码复现与调试', desc: '生成执行指南，解决代码问题', to: '/repro' },
]

const recentTasks = [
  { title: '分析某时序预测问题的建模方案', time: '今天 14:32', to: '/workbench' },
  { title: '复现 Informer 模型在 ETTh1 数据集上的结果', time: '昨天 17:20', to: '/repro' },
  { title: '生成缺失值序列的预处理方案', time: '前天 21:15', to: '/data' },
]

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
  question.value = ''
  sending.value = false
  errorMsg.value = ''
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
    await scrollToBottom()
  }
}
</script>

<template>
  <div class="chat-page">
    <div class="chat-inner" :class="{ 'is-chat': isChat }">
      <template v-if="!isChat">
        <div class="brand-mark"><AppIcon name="wave" :size="34" /></div>
        <h1 class="greeting">你好！我是你的时间序列科研助手</h1>
        <p class="greeting-sub">我可以陪你进行文献调研、数据分析、实验复现及科研报告生成</p>
      </template>

      <div v-else class="chat-header">
        <span class="chat-title">科研对话</span>
        <button class="link" type="button" @click="reset">
          <AppIcon name="chat" :size="14" /> 新建对话
        </button>
      </div>

      <div v-if="isChat" class="conversation">
        <div v-for="(m, i) in messages" :key="i" class="msg" :class="m.role">
          <div class="bubble" :class="m.role">
            <span v-if="m.content" class="bubble-text">{{ m.content }}</span>
            <span v-else class="typing"><i></i><i></i><i></i></span>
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

      <template v-if="!isChat">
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
          <div class="feature-grid">
            <button
              v-for="feature in features"
              :key="feature.title"
              class="feature-card"
              type="button"
              @click="go(feature.to)"
            >
              <span class="feature-icon" :class="`tint-${feature.color}`">
                <AppIcon :name="feature.icon" :size="20" />
              </span>
              <span class="feature-text">
                <span class="feature-title">{{ feature.title }}</span>
                <span class="feature-desc">{{ feature.desc }}</span>
              </span>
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

.chat-inner {
  display: flex;
  flex-direction: column;
  align-items: center;
  width: 100%;
  max-width: 920px;
}

.chat-inner.is-chat {
  max-width: 820px;
}

.brand-mark {
  margin-bottom: 14px;
  color: var(--brand);
}

.greeting {
  margin: 0 0 10px;
  font-size: 26px;
  font-weight: 700;
  color: var(--text);
  text-align: center;
}

.greeting-sub {
  margin: 0 0 26px;
  font-size: 14px;
  color: var(--text-2);
  text-align: center;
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
  color: #fff;
  border-bottom-right-radius: 4px;
}

.bubble.assistant {
  background: #fff;
  border: 1px solid var(--line);
  color: var(--text);
  border-bottom-left-radius: 4px;
}

.bubble-text {
  white-space: pre-wrap;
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
  background: #c3c8d0;
  animation: blink 1.2s infinite;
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
  background: #fff;
  border: 1px solid var(--line);
  border-radius: 16px;
  box-shadow: 0 6px 20px rgba(24, 39, 75, 0.05);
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
  color: #b6bbc4;
}

.ask-send {
  display: grid;
  place-items: center;
  width: 38px;
  height: 38px;
  border: none;
  border-radius: 12px;
  background: var(--navy);
  color: #fff;
  cursor: pointer;
  transition: background 0.15s, opacity 0.15s;
}

.ask-send:disabled {
  opacity: 0.4;
  cursor: not-allowed;
}

.ask-send:not(:disabled):hover {
  background: #2b3a5c;
}

.error {
  width: 100%;
  margin-top: 10px;
  padding: 10px 14px;
  border-radius: 10px;
  background: #fdecea;
  color: #c0392b;
  font-size: 13px;
}

.chips {
  display: flex;
  flex-wrap: wrap;
  gap: 10px;
  justify-content: center;
  margin-top: 18px;
}

.chip {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 8px 14px;
  border: 1px solid var(--line);
  border-radius: 999px;
  background: #fff;
  color: #4a515b;
  font-size: 13px;
  cursor: pointer;
  transition: all 0.15s;
}

.chip:hover {
  border-color: #d7e0f5;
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

.feature-grid {
  display: grid;
  grid-template-columns: repeat(3, 1fr);
  gap: 14px;
}

.feature-card {
  display: flex;
  align-items: flex-start;
  gap: 12px;
  padding: 16px;
  border: 1px solid var(--line);
  border-radius: 14px;
  background: #fff;
  text-align: left;
  cursor: pointer;
  transition: border-color 0.15s, box-shadow 0.15s, transform 0.15s;
}

.feature-card:hover {
  border-color: #dbe4f6;
  box-shadow: 0 8px 24px rgba(24, 39, 75, 0.06);
  transform: translateY(-1px);
}

.feature-icon {
  display: grid;
  place-items: center;
  flex: 0 0 40px;
  width: 40px;
  height: 40px;
  border-radius: 12px;
}

.feature-text {
  display: flex;
  flex-direction: column;
  min-width: 0;
}

.feature-title {
  margin-bottom: 4px;
  font-size: 14px;
  font-weight: 600;
  color: var(--text);
}

.feature-desc {
  font-size: 12px;
  color: var(--text-2);
  line-height: 1.5;
}

.tint-blue {
  background: #e8f0fe;
  color: #3b6fe0;
}

.tint-green {
  background: #e6f7ee;
  color: #1f9d63;
}

.tint-purple {
  background: #efeafd;
  color: #6b4fd0;
}

.tint-orange {
  background: #fdeee2;
  color: #d9741f;
}

.tint-amber {
  background: #fbf3dc;
  color: #c1912a;
}

.task-list {
  margin: 0;
  padding: 0;
  list-style: none;
  background: #fff;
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
  background: #fafbfd;
}

.task-icon {
  display: grid;
  place-items: center;
  flex: 0 0 30px;
  width: 30px;
  height: 30px;
  border-radius: 9px;
  background: #f2f5fa;
  color: #6b7280;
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
  color: #c3c8d0;
}

@media (max-width: 900px) {
  .feature-grid {
    grid-template-columns: repeat(2, 1fr);
  }
}

@media (max-width: 640px) {
  .chat-page {
    padding: 28px 16px 48px;
  }

  .greeting {
    font-size: 21px;
  }

  .feature-grid {
    grid-template-columns: 1fr;
  }

  .bubble {
    max-width: 88%;
  }
}
</style>
