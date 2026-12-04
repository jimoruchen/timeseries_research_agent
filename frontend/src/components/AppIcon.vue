<script setup lang="ts">
import { computed } from 'vue'

interface IconSpec {
  paths?: string[]
  circles?: [number, number, number][]
}

const props = withDefaults(defineProps<{ name: string; size?: number }>(), { size: 18 })

const ICONS: Record<string, IconSpec> = {
  wave: { paths: ['M2 13c2.2-6 4.2-6 6.4 0s4.2 6 6.4 0 4.2-6 6.4 0'] },
  chat: { paths: ['M20.5 11.5a8 8 0 0 1-11.8 7.1L4 20l1.4-4.5A8 8 0 1 1 20.5 11.5z'] },
  workbench: { paths: ['M4 4h7v7H4z', 'M13 4h7v7h-7z', 'M4 13h7v7H4z', 'M13 13h7v7h-7z'] },
  book: {
    paths: ['M5 4.5A2.5 2.5 0 0 1 7.5 2H19v16H7.5A2.5 2.5 0 0 0 5 20.5V4.5z', 'M9 7h6', 'M9 10h4'],
  },
  flask: { paths: ['M9 3h6', 'M10 3v6l-5 9a2 2 0 0 0 1.8 3h10.4a2 2 0 0 0 1.8-3l-5-9V3'] },
  star: { paths: ['M12 3l2.2 5.4L20 9.6l-4.4 4 1 6-4.6-3.2L7.4 19.6l1-6-4.4-4 5.8-1.2z'] },
  settings: { paths: ['M4 7h8', 'M16 7h4', 'M4 17h4', 'M12 17h8'], circles: [[14, 7, 2.2], [8, 17, 2.2]] },
  user: { paths: ['M12 12a4 4 0 1 0 0-8 4 4 0 0 0 0 8z', 'M4.5 20.5a7.5 7.5 0 0 1 15 0'] },
  document: {
    paths: ['M14 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8z', 'M14 3v5h5', 'M9 13h6', 'M9 17h5'],
  },
  doc: { paths: ['M14 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8z', 'M14 3v5h5'] },
  chart: { paths: ['M4 20V4', 'M4 20h16', 'M8 17v-4', 'M12 17V8', 'M16 17v-6', 'M20 17v-9'] },
  report: {
    paths: ['M14 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8z', 'M14 3v5h5', 'M8 17v-3', 'M11 17v-5', 'M14 17v-2'],
  },
  code: { paths: ['M8.5 9.5 5 12l3.5 2.5', 'M15.5 9.5 19 12l-3.5 2.5', 'M13 6.5l-2 11'] },
  send: { paths: ['M12 19V5', 'M6 11l6-6 6 6'] },
  'arrow-right': { paths: ['M5 12h14', 'M13 6l6 6-6 6'] },
  bulb: {
    paths: [
      'M9.5 18h5',
      'M10.5 21h3',
      'M12 3a6 6 0 0 0-3.6 10.8c.7.5 1.1 1.3 1.1 2.2h5c0-.9.4-1.7 1.1-2.2A6 6 0 0 0 12 3z',
    ],
  },
  search: { paths: ['M21 21l-4.3-4.3'], circles: [[11, 11, 7]] },
  download: { paths: ['M12 4v10', 'M7 9l5 5 5-5', 'M5 20h14'] },
  check: { paths: ['M20 6L9 17l-5-5'] },
  presentation: { paths: ['M3 4h18v12H3z', 'M8 8l3 3 5-5', 'M12 16v4', 'M8 20h8'] },
  image: { paths: ['M4 5h16v14H4z', 'M4 15l4-4 3 3 4-4 5 5'], circles: [[15, 8, 1]] },
  table: { paths: ['M4 5h16v14H4z', 'M4 10h16', 'M4 15h16', 'M9 5v14', 'M15 5v14'] },
  home: { paths: ['M4 11l8-7 8 7', 'M6 10v9h12v-9', 'M10 19v-5h4v5'] },
}

const spec = computed<IconSpec>(() => ICONS[props.name] ?? {})
</script>

<template>
  <svg
    :width="size"
    :height="size"
    viewBox="0 0 24 24"
    fill="none"
    stroke="currentColor"
    stroke-width="1.8"
    stroke-linecap="round"
    stroke-linejoin="round"
    aria-hidden="true"
  >
    <path v-for="(d, i) in spec.paths" :key="`p${i}`" :d="d" />
    <circle v-for="(c, i) in spec.circles" :key="`c${i}`" :cx="c[0]" :cy="c[1]" :r="c[2]" />
  </svg>
</template>
