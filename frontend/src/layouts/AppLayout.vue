<script setup lang="ts">
import Sidebar from '@/components/Sidebar.vue'
</script>

<template>
  <div class="app-shell">
    <Sidebar />
    <main class="app-main">
      <router-view />
    </main>
  </div>
</template>

<style scoped>
.app-shell {
  display: flex;
  width: 100%;
  height: 100vh;
  background: var(--bg);
}

.app-main {
  flex: 1;
  min-width: 0;
  overflow-y: auto;
}

@media (max-width: 820px) {
  .app-shell {
    flex-direction: column;
  }
}
</style>
