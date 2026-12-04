<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'

import AppIcon from '@/components/AppIcon.vue'
import { deleteSession, loadSessions, type ChatSession } from '@/utils/chatStore'

const router = useRouter()

const sessions = ref<ChatSession[]>([])
const showAll = ref(false)

const ordered = computed(() => [...sessions.value].sort((a, b) => b.updatedAt - a.updatedAt))
const visible = computed(() => (showAll.value ? ordered.value : ordered.value.slice(0, 4)))

function refresh() {
  sessions.value = loadSessions()
}

onMounted(refresh)

function startNew() {
  router.push({ path: '/chat', query: { new: '1' } })
}

function open(s: ChatSession) {
  router.push({ path: '/chat', query: { session: s.id } })
}

function remove(s: ChatSession) {
  if (!window.confirm('确定删除这条对话记录吗？')) return
  deleteSession(s.id)
  refresh()
}

function toggleAll() {
  showAll.value = !showAll.value
}

function snippet(s: ChatSession): string {
  const last = [...s.messages].reverse().find((m) => m.content.trim())
  if (!last) return '（空对话）'
  const text = last.content.trim().replace(/\s+/g, ' ')
  return text.length > 60 ? `${text.slice(0, 60)}…` : text
}

function relTime(ts: number): string {
  const min = Math.floor((Date.now() - ts) / 60000)
  if (min < 1) return '刚刚'
  if (min < 60) return `${min} 分钟前`
  const hr = Math.floor(min / 60)
  if (hr < 24) return `${hr} 小时前`
  const day = Math.floor(hr / 24)
  return `${day} 天前`
}
</script>

<template>
  <div class="home-page">
    <div class="home-inner">
      <div class="eyebrow">会话</div>
      <h1 class="home-title">历史对话</h1>
      <p class="home-sub">查看并继续你的历史对话，或开始一次新的对话。</p>

      <div class="home-actions">
        <button class="btn primary" type="button" @click="startNew">
          <AppIcon name="chat" :size="16" /> 开始新对话
        </button>
      </div>

      <section class="history">
        <div class="history-head">
          <h2 class="section-title"><span class="bar"></span>历史对话</h2>
          <button v-if="sessions.length > 4" class="link" type="button" @click="toggleAll">
            {{ showAll ? '收起' : '查看全部' }}
            <AppIcon name="arrow-right" :size="13" />
          </button>
        </div>

        <p v-if="sessions.length === 0" class="empty">
          还没有历史对话，点击「开始新对话」开始你的第一次科研交流。
        </p>

        <ul v-else class="session-list">
          <li v-for="s in visible" :key="s.id" class="session" @click="open(s)">
            <span class="session-icon"><AppIcon name="chat" :size="16" /></span>
            <div class="session-body">
              <span class="session-title">{{ s.title }}</span>
              <span class="session-snippet">{{ snippet(s) }}</span>
              <span class="session-meta">{{ relTime(s.updatedAt) }} · {{ s.messages.length }} 条消息</span>
            </div>
            <button class="session-del" type="button" title="删除" @click.stop="remove(s)">删除</button>
            <AppIcon name="arrow-right" :size="15" class="session-arrow" />
          </li>
        </ul>
      </section>
    </div>
  </div>
</template>

<style scoped>
.home-page {
  min-height: 100%;
}

.home-inner {
  max-width: 860px;
  margin: 0 auto;
  padding: 44px 32px 64px;
}

.eyebrow {
  font-family: var(--font-mono);
  font-size: 11px;
  font-weight: 600;
  letter-spacing: 0.14em;
  text-transform: uppercase;
  color: var(--brand);
}

.home-title {
  margin: 10px 0 8px;
  font-size: 30px;
  font-weight: 700;
  letter-spacing: -0.02em;
  color: var(--text);
}

.home-sub {
  margin: 0 0 24px;
  font-size: var(--fs-3);
  color: var(--text-2);
}

.home-actions {
  display: flex;
  flex-wrap: wrap;
  gap: 10px;
  margin-bottom: 36px;
}

.btn.primary,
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
  transition: background var(--motion-click) var(--motion-ease-out),
    border-color var(--motion-click) var(--motion-ease-out);
}

.btn.primary {
  border: 1px solid var(--brand);
  background: var(--brand);
  color: #fff;
}

.btn.primary:hover {
  background: var(--color-accent-hover);
  border-color: var(--color-accent-hover);
}

.btn.ghost {
  border: 1px solid var(--line);
  background: var(--color-surface);
  color: var(--text);
}

.btn.ghost:hover {
  border-color: var(--color-accent-border);
  background: var(--color-surface-subtle);
}

.history-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 14px;
}

.section-title {
  display: flex;
  align-items: center;
  gap: 8px;
  margin: 0;
  font-size: var(--fs-4);
  font-weight: 700;
  color: var(--text);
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
  border: none;
  background: none;
  color: var(--color-text-subtle);
  font-size: var(--fs-2);
  cursor: pointer;
}

.link:hover {
  color: var(--brand);
}

.empty {
  padding: 18px;
  border: 1px dashed var(--line);
  border-radius: 12px;
  color: var(--text-2);
  font-size: var(--fs-2);
  text-align: center;
}

.session-list {
  display: flex;
  flex-direction: column;
  gap: 10px;
  margin: 0;
  padding: 0;
  list-style: none;
}

.session {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 14px 16px;
  border: 1px solid var(--line);
  border-radius: 12px;
  background: var(--color-surface);
  cursor: pointer;
  transition: border-color var(--motion-click) var(--motion-ease-out),
    background var(--motion-click) var(--motion-ease-out);
}

.session:hover {
  border-color: var(--color-accent-border);
  background: var(--color-surface-subtle);
}

.session-icon {
  display: grid;
  place-items: center;
  flex: 0 0 34px;
  width: 34px;
  height: 34px;
  border-radius: 9px;
  background: var(--brand-soft);
  color: var(--brand);
}

.session-body {
  display: flex;
  flex: 1;
  flex-direction: column;
  gap: 3px;
  min-width: 0;
}

.session-title {
  font-size: var(--fs-3);
  font-weight: 600;
  color: var(--text);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.session-snippet {
  font-size: var(--fs-2);
  color: var(--text-2);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.session-meta {
  font-size: var(--fs-1);
  color: var(--color-text-muted);
}

.session-del {
  flex: 0 0 auto;
  border: none;
  background: none;
  color: var(--color-text-muted);
  font-size: var(--fs-2);
  cursor: pointer;
}

.session-del:hover {
  color: var(--color-danger-strong);
}

.session-arrow {
  flex: 0 0 auto;
  color: var(--color-border-strong);
}

.session:hover .session-arrow {
  color: var(--brand);
}

@media (max-width: 640px) {
  .home-inner {
    padding: 28px 16px 48px;
  }

  .home-title {
    font-size: 24px;
  }
}
</style>
