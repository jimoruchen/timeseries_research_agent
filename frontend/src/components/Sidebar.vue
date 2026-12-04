<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import { checkHealth } from '@/api/client'
import AppIcon from '@/components/AppIcon.vue'

const route = useRoute()
const router = useRouter()

const navItems = [
  { key: 'chat', label: '对话', icon: 'chat', to: '/' },
  { key: 'workbench', label: '工作台', icon: 'workbench', to: '/workbench' },
  { key: 'knowledge', label: '知识库', icon: 'book', to: '/knowledge' },
  { key: 'experiments', label: '实验记录', icon: 'flask', to: '/experiments' },
  { key: 'experiences', label: '经验中心', icon: 'star', to: '/experiences' },
  { key: 'settings', label: '设置', icon: 'settings', to: '/settings' },
]

const activeNav = computed<string>(() => (route.meta.nav as string) ?? '')

function go(to: string) {
  if (route.path !== to) router.push(to)
}

const online = ref<boolean | null>(null)
const statusClass = computed(() => (online.value === true ? 'ok' : online.value === false ? 'off' : 'wait'))
const statusTitle = computed(() =>
  online.value === true ? '后端已连接' : online.value === false ? '后端未连接' : '连接中…',
)

onMounted(async () => {
  try {
    await checkHealth()
    online.value = true
  } catch {
    online.value = false
  }
})
</script>

<template>
  <aside class="sidebar">
    <div class="brand">
      <span class="brand-mark"><AppIcon name="wave" :size="22" /></span>
      <span class="brand-name">TS-Researcher</span>
    </div>

    <nav class="nav">
      <button
        v-for="item in navItems"
        :key="item.key"
        class="nav-item"
        :class="{ active: activeNav === item.key }"
        type="button"
        @click="go(item.to)"
      >
        <AppIcon :name="item.icon" :size="18" />
        <span>{{ item.label }}</span>
      </button>
    </nav>

    <div class="sidebar-foot">
      <span class="status-dot" :class="statusClass" :title="statusTitle"></span>
      <span class="avatar"><AppIcon name="user" :size="16" /></span>
      <span class="user-name">用户</span>
    </div>
  </aside>
</template>

<style scoped>
.sidebar {
  width: 208px;
  flex: 0 0 208px;
  height: 100%;
  display: flex;
  flex-direction: column;
  padding: 18px 12px 14px;
  background: var(--color-surface);
  border-right: 1px solid var(--line);
}

.brand {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 4px 8px 20px;
  color: var(--text);
}

.brand-mark {
  display: inline-grid;
  place-items: center;
  color: var(--brand);
}

.brand-name {
  font-size: 15px;
  font-weight: 700;
  letter-spacing: 0.2px;
}

.nav {
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.nav-item {
  display: flex;
  align-items: center;
  gap: 10px;
  width: 100%;
  padding: 10px 12px;
  border: none;
  border-radius: 10px;
  background: none;
  color: var(--color-text-subtle);
  font-size: var(--fs-3);
  text-align: left;
  cursor: pointer;
  transition: background var(--motion-click) var(--motion-ease-out),
    color var(--motion-click) var(--motion-ease-out);
}

.nav-item:hover {
  background: var(--color-surface-muted);
}

.nav-item.active {
  background: var(--brand-soft);
  color: var(--brand);
  font-weight: 600;
}

.sidebar-foot {
  margin-top: auto;
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 12px 8px 2px;
  border-top: 1px solid var(--line);
  color: var(--color-text-subtle);
  font-size: var(--fs-2);
}

.status-dot {
  width: 7px;
  height: 7px;
  border-radius: 50%;
  background: var(--color-border-strong);
}

.status-dot.ok {
  background: var(--color-success);
}

.status-dot.off {
  background: var(--color-danger);
}

.status-dot.wait {
  background: var(--color-warning);
}

.avatar {
  width: 26px;
  height: 26px;
  border-radius: 50%;
  background: var(--color-surface-muted);
  color: var(--color-text-subtle);
  display: grid;
  place-items: center;
}

.user-name {
  font-weight: 500;
}

@media (max-width: 820px) {
  .sidebar {
    flex: 0 0 auto;
    flex-direction: row;
    align-items: center;
    gap: 10px;
    width: 100%;
    height: auto;
    padding: 8px 12px;
    overflow: hidden;
    border-right: none;
    border-bottom: 1px solid var(--line);
  }

  .brand {
    flex: 0 0 auto;
    padding: 0;
    gap: 6px;
  }

  .brand-name {
    display: none;
  }

  .nav {
    flex: 1 1 auto;
    flex-direction: row;
    gap: 2px;
    overflow-x: auto;
    scrollbar-width: none;
  }

  .nav::-webkit-scrollbar {
    display: none;
  }

  .nav-item {
    flex: 0 0 auto;
    width: auto;
    min-height: 36px;
    padding: 6px 10px;
    white-space: nowrap;
  }

  .sidebar-foot {
    flex: 0 0 auto;
    margin: 0;
    padding: 0;
    gap: 6px;
    border-top: none;
  }

  .user-name {
    display: none;
  }
}
</style>
