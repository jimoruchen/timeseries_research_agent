<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import { checkHealth } from '@/api/client'
import AppIcon from '@/components/AppIcon.vue'

const route = useRoute()
const router = useRouter()

const navItems = [
  { key: 'home', label: '首页', icon: 'home', to: '/' },
  { key: 'chat', label: '会话', icon: 'chat', to: '/chat' },
  { key: 'workbench', label: '工作台', icon: 'workbench', to: '/workbench' },
  { key: 'knowledge', label: '知识库', icon: 'book', to: '/knowledge' },
  { key: 'data', label: '数据分析', icon: 'chart', to: '/data' },
  { key: 'literature', label: '文献与开题', icon: 'document', to: '/literature' },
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
      <span class="brand-mark"><AppIcon name="wave" :size="24" /></span>
      <span class="brand-text">
        <span class="brand-name">TS-Researcher</span>
        <span class="brand-sub">科研辅助助手</span>
      </span>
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
      <div class="side-tip">
        <span class="side-tip-line">
          <i class="status-dot" :class="statusClass" :title="statusTitle"></i>
          研究，让科研更高效
        </span>
        <svg class="side-spark" viewBox="0 0 120 24" preserveAspectRatio="none" aria-hidden="true">
          <polyline points="0,18 14,14 28,16 42,9 56,13 70,7 84,11 98,6 112,10 120,8" />
        </svg>
      </div>

      <button class="user-row" type="button">
        <span class="avatar">H</span>
        <span class="user-name">用户</span>
        <span class="user-caret">›</span>
      </button>
    </div>
  </aside>
</template>

<style scoped>
.sidebar {
  width: 216px;
  flex: 0 0 216px;
  height: 100%;
  display: flex;
  flex-direction: column;
  padding: 16px 12px 14px;
  background: var(--color-surface);
  border-right: 1px solid var(--line);
}

.brand {
  display: flex;
  align-items: center;
  gap: 9px;
  padding: 4px 8px 18px;
  color: var(--text);
}

.brand-mark {
  display: inline-grid;
  place-items: center;
  color: var(--brand);
}

.brand-text {
  display: flex;
  flex-direction: column;
  gap: 1px;
}

.brand-name {
  font-size: 15px;
  font-weight: 700;
  letter-spacing: 0.2px;
}

.brand-sub {
  font-size: 11px;
  color: var(--text-2);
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
  flex-direction: column;
  gap: 10px;
  padding-top: 12px;
}

.side-tip {
  padding: 12px;
  border-radius: 12px;
  background: var(--brand-soft);
}

.side-tip-line {
  display: flex;
  align-items: center;
  gap: 6px;
  font-size: var(--fs-2);
  font-weight: 500;
  color: var(--color-text);
}

.status-dot {
  width: 7px;
  height: 7px;
  border-radius: 50%;
  background: var(--color-border-strong);
  flex: 0 0 auto;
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

.side-spark {
  width: 100%;
  height: 24px;
  margin-top: 8px;
  fill: none;
  stroke: var(--brand);
  stroke-width: 1.4;
  stroke-linecap: round;
  stroke-linejoin: round;
  opacity: 0.7;
}

.user-row {
  display: flex;
  align-items: center;
  gap: 9px;
  width: 100%;
  padding: 6px 8px;
  border: none;
  border-radius: 10px;
  background: none;
  color: var(--text);
  font-size: var(--fs-2);
  font-weight: 500;
  cursor: pointer;
}

.user-row:hover {
  background: var(--color-surface-muted);
}

.avatar {
  display: grid;
  place-items: center;
  width: 28px;
  height: 28px;
  border-radius: 50%;
  background: var(--brand);
  color: #fff;
  font-size: var(--fs-2);
  font-weight: 700;
}

.user-name {
  flex: 1;
  text-align: left;
  color: var(--color-text-subtle);
}

.user-caret {
  color: var(--text-2);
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

  .brand-text {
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
    gap: 0;
  }

  .side-tip {
    display: none;
  }

  .user-name,
  .user-caret {
    display: none;
  }
}
</style>
