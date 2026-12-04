<script setup lang="ts">
import { computed } from 'vue'
import { useRoute } from 'vue-router'

import AppIcon from '@/components/AppIcon.vue'

const route = useRoute()

const title = computed(() => (route.meta.title as string) ?? '模块')
const desc = computed(() => (route.meta.desc as string) ?? '该模块正在建设中。')
const icon = computed(() => (route.meta.icon as string) ?? 'document')
</script>

<template>
  <div class="placeholder-page">
    <div class="placeholder-card">
      <span class="placeholder-icon"><AppIcon :name="icon" :size="26" /></span>
      <h1>{{ title }}</h1>
      <p>{{ desc }}</p>
      <div class="placeholder-badge">模块建设中 · 基座框架已就绪</div>
    </div>
  </div>
</template>

<style scoped>
.placeholder-page {
  display: flex;
  justify-content: center;
  padding: 80px 24px;
}

.placeholder-card {
  width: 100%;
  max-width: 560px;
  padding: 40px;
  background: var(--color-surface);
  border: 1px solid var(--line);
  border-radius: var(--radius-lg);
  text-align: center;
}

.placeholder-icon {
  display: inline-grid;
  place-items: center;
  width: 52px;
  height: 52px;
  margin-bottom: 16px;
  border-radius: 14px;
  background: var(--brand-soft);
  color: var(--brand);
}

.placeholder-card h1 {
  margin: 0 0 10px;
  font-size: 20px;
  color: var(--text);
}

.placeholder-card p {
  margin: 0 0 20px;
  font-size: 14px;
  line-height: 1.7;
  color: var(--text-2);
}

.placeholder-badge {
  display: inline-block;
  padding: 6px 14px;
  border-radius: 999px;
  background: var(--color-surface-muted);
  color: var(--color-text-muted);
  font-size: 12px;
}
</style>
