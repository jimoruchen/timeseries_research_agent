<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'

import {
  analyzeDataset,
  deleteDataset,
  getDataset,
  listDatasets,
  preprocessDataset,
  previewDataset,
  uploadDataset,
  type AnalysisPayload,
  type DatasetDetail,
  type DatasetItem,
  type DatasetSchema,
  type PreprocessResult,
  type PreviewData,
} from '@/api/datasets'
import AppIcon from '@/components/AppIcon.vue'

const datasets = ref<DatasetItem[]>([])
const loadingList = ref(false)
const selectedId = ref<string | null>(null)
const detail = ref<DatasetDetail | null>(null)
const preview = ref<PreviewData | null>(null)

const file = ref<File | null>(null)
const fileInput = ref<HTMLInputElement | null>(null)
const uploading = ref(false)
const message = ref('')
const isError = ref(false)

const analyses = ref<Record<string, AnalysisPayload>>({})
const analyzing = ref(false)

interface StepOption {
  key: string
  label: string
  method: string
  params: Record<string, unknown>
}
const stepOptions: StepOption[] = [
  { key: 'clip', label: '异常值 IQR 裁剪', method: 'clip_outliers', params: { k: 1.5 } },
  { key: 'smooth', label: 'Savitzky–Golay 去噪', method: 'smooth', params: { window: 7 } },
  { key: 'normalize', label: 'Z-score 标准化', method: 'normalize', params: { strategy: 'zscore' } },
  { key: 'difference', label: '一阶差分', method: 'difference', params: { order: 1 } },
]
const selectedSteps = ref<Set<string>>(new Set(['clip', 'normalize']))

const imputeOptions = [
  { value: 'linear', label: '线性插值' },
  { value: 'zero', label: '0 填充' },
  { value: 'ffill', label: '前向填充' },
  { value: 'bfill', label: '后向填充' },
  { value: 'mean', label: '均值填充' },
  { value: 'median', label: '中位数填充' },
  { value: 'knn', label: 'KNN' },
  { value: 'linear_regression', label: '线性回归' },
  { value: 'xgboost', label: 'XGBoost' },
]
const imputeMethod = ref('linear')
const advancedImpute = computed(() =>
  ['knn', 'linear_regression', 'xgboost'].includes(imputeMethod.value),
)
const trainRatio = ref(0.8)
const preprocessing = ref(false)
const preprocessResult = ref<PreprocessResult | null>(null)

const detailSchema = computed(() => detail.value?.schema ?? null)

const is3d = computed(() => {
  const s = detailSchema.value
  return !!s && Array.isArray(s.array_shape) && s.array_shape.length >= 3
})

function shapeLabel(schema: DatasetSchema | null | undefined): string {
  if (!schema) return '—'
  const arr = schema.array_shape
  if (arr && arr.length >= 3) {
    const feats = arr.slice(2).reduce((a, b) => a * b, 1)
    return `${arr[0]}×${arr[1]}×${feats}`
  }
  return `${schema.shape?.rows ?? 0}×${schema.shape?.cols ?? 0}`
}

function toggleStep(key: string) {
  const next = new Set(selectedSteps.value)
  if (next.has(key)) next.delete(key)
  else next.add(key)
  selectedSteps.value = next
}

async function loadList() {
  loadingList.value = true
  try {
    datasets.value = await listDatasets()
  } catch {
    /* backend starting */
  } finally {
    loadingList.value = false
  }
}

async function select(item: DatasetItem) {
  selectedId.value = item.id
  detail.value = { ...item, analyses: {} }
  preview.value = null
  analyses.value = {}
  preprocessResult.value = null
  try {
    detail.value = await getDataset(item.id)
    const map: Record<string, AnalysisPayload> = {}
    for (const [kind, row] of Object.entries(detail.value.analyses || {})) {
      if (row.status === 'succeeded') map[kind] = { ok: true, data: row.result }
    }
    analyses.value = map
  } catch {
    /* ignore */
  }
  try {
    preview.value = await previewDataset(item.id, 12)
  } catch {
    /* ignore */
  }
}

function onFileChange(event: Event) {
  const input = event.target as HTMLInputElement
  file.value = input.files && input.files[0] ? input.files[0] : null
}

async function upload() {
  if (!file.value || uploading.value) return
  uploading.value = true
  message.value = ''
  isError.value = false
  try {
    const ds = await uploadDataset(file.value)
    const label = ds.schema ? shapeLabel(ds.schema) : ''
    message.value = label
      ? `已上传并识别：${ds.name}（${label}）`
      : `已上传：${ds.name}（结构识别未完成，可删除后重试）`
    file.value = null
    if (fileInput.value) fileInput.value.value = ''
    await loadList()
    await select(ds)
  } catch (err) {
    isError.value = true
    message.value = err instanceof Error ? err.message : String(err)
  } finally {
    uploading.value = false
  }
}

async function runAnalyze() {
  if (!selectedId.value || analyzing.value) return
  analyzing.value = true
  try {
    analyses.value = await analyzeDataset(selectedId.value)
  } catch (err) {
    isError.value = true
    message.value = err instanceof Error ? err.message : String(err)
  } finally {
    analyzing.value = false
  }
}

async function runPreprocess() {
  if (!selectedId.value || preprocessing.value) return
  preprocessing.value = true
  preprocessResult.value = null
  const steps: Record<string, unknown>[] = []
  if (imputeMethod.value !== 'none') {
    steps.push({ method: 'impute', columns: ['*'], params: { strategy: imputeMethod.value } })
  }
  for (const s of stepOptions) {
    if (selectedSteps.value.has(s.key)) {
      steps.push({ method: s.method, columns: ['*'], params: s.params })
    }
  }
  try {
    preprocessResult.value = await preprocessDataset(selectedId.value, steps, trainRatio.value)
  } catch (err) {
    isError.value = true
    message.value = err instanceof Error ? err.message : String(err)
  } finally {
    preprocessing.value = false
  }
}

async function removeSelected() {
  if (!selectedId.value) return
  if (!window.confirm('确定删除该数据集及其分析/处理产物吗？')) return
  await deleteDataset(selectedId.value)
  selectedId.value = null
  detail.value = null
  preview.value = null
  analyses.value = {}
  preprocessResult.value = null
  await loadList()
}

function fmtSize(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`
  return `${(bytes / 1024 / 1024).toFixed(1)} MB`
}

function fmtInterval(sec: number | null | undefined): string {
  if (!sec) return '—'
  if (sec < 60) return `${sec}s`
  if (sec < 3600) return `${(sec / 60).toFixed(1)} min`
  return `${(sec / 3600).toFixed(2)} h`
}

function acfPoints(acf: number[]): string {
  const n = acf.length
  if (!n) return ''
  const w = 180
  const h = 44
  return acf
    .map((v, i) => `${(i / (n - 1 || 1)) * w},${h / 2 - v * (h / 2 - 3)}`)
    .join(' ')
}

function corrStyle(v: number): Record<string, string> {
  const a = Math.min(1, Math.abs(v)) * 0.55 + 0.08
  return { background: v >= 0 ? `rgba(15,118,110,${a})` : `rgba(192,57,43,${a})` }
}

function a<T = any>(kind: string): T | null {
  const payload = analyses.value[kind]
  return payload && payload.ok ? (payload.data as T) : null
}

onMounted(loadList)
</script>

<template>
  <div class="data-page">
    <div class="wrap">
      <header class="page-head">
        <h1 class="title">数据分析与预处理</h1>
        <p class="sub">
          上传 CSV / Excel / Parquet / NPZ，自动识别时间列、节点与特征，分析缺失、异常、相关性、趋势、周期与平稳性，并执行预处理。
        </p>
      </header>

      <div class="top-grid">
        <section class="panel">
          <div class="panel-head"><span class="eyebrow">01 · 上传数据集</span></div>
          <label class="dropfile">
            <input
              ref="fileInput"
              class="sr-only"
              type="file"
              accept=".csv,.xlsx,.xls,.parquet,.npz"
              @change="onFileChange"
            />
            <span class="dropfile-icon"><AppIcon name="upload" :size="20" /></span>
            <span class="dropfile-text">
              <span class="dropfile-title">{{ file ? file.name : '选择数据文件' }}</span>
              <span class="dropfile-sub mono">{{ file ? 'READY' : 'CSV / XLSX / PARQUET / NPZ' }}</span>
            </span>
          </label>
          <button class="btn" :disabled="!file || uploading" @click="upload">
            {{ uploading ? '上传解析中…' : '上传并识别' }}
          </button>
          <p v-if="message" class="note" :class="{ err: isError }">{{ message }}</p>
        </section>

        <section class="panel">
          <div class="panel-head">
            <span class="eyebrow">02 · 数据集</span>
            <button class="link" :disabled="loadingList" @click="loadList">
              <AppIcon name="refresh" :size="12" /> 刷新
            </button>
          </div>
          <p v-if="datasets.length === 0" class="empty mono">// 暂无数据集 — 先上传一个</p>
          <ul v-else class="ds-list">
            <li v-for="d in datasets" :key="d.id">
              <button
                class="ds-row"
                :class="{ active: d.id === selectedId }"
                type="button"
                @click="select(d)"
              >
                <span class="ds-name">{{ d.name }}</span>
                <span class="ds-meta mono">
                  {{ d.format.toUpperCase() }} · {{ fmtSize(d.size_bytes) }} ·
                  {{ shapeLabel(d.schema) }}
                </span>
                <span class="ds-status" :class="d.status">{{ d.status }}</span>
              </button>
            </li>
          </ul>
        </section>
      </div>

      <section v-if="detail" class="panel detail">
        <div class="panel-head">
          <span class="eyebrow">03 · {{ detail.name }}</span>
          <button class="link danger" @click="removeSelected">删除数据集</button>
        </div>

        <div v-if="detailSchema" class="schema-grid">
          <div class="spec"><span class="k mono">时间列</span><span class="v">{{ detailSchema.time_col || '未识别（用行号）' }}</span></div>
          <div class="spec"><span class="k mono">目标 / 节点</span><span class="v">{{ is3d ? `${detailSchema.nodes} 节点 × ${detailSchema.features} 特征` : ((detailSchema.target_cols || []).join('、') || '—') + ' · ' + (detailSchema.nodes ?? '—') }}</span></div>
          <div class="spec"><span class="k mono">采样间隔</span><span class="v">{{ fmtInterval(detailSchema.interval_seconds) }} · {{ detailSchema.regular ? '规则' : '不规则' }}</span></div>
          <div class="spec"><span class="k mono">形状</span><span class="v">{{ is3d ? `时间 ${detailSchema.array_shape?.[0]} × 节点 ${detailSchema.array_shape?.[1]} × 特征 ${detailSchema.features}` : `${detailSchema.shape?.rows ?? '?'} 行 × ${detailSchema.shape?.cols ?? '?'} 列` }}</span></div>
          <div class="spec"><span class="k mono">缺失率</span><span class="v">{{ ((detailSchema.missing_rate ?? 0) * 100).toFixed(2) }}%</span></div>
          <div class="spec"><span class="k mono">特征数</span><span class="v">{{ detailSchema.features ?? '—' }}</span></div>
        </div>

        <div class="table-wrap">
          <table v-if="preview && preview.rows.length" class="preview">
            <thead>
              <tr>
                <th v-for="c in preview.columns" :key="c">{{ c }}</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="(row, i) in preview.rows" :key="i">
                <td v-for="c in preview.columns" :key="c">{{ row[c] }}</td>
              </tr>
            </tbody>
          </table>
        </div>

        <div class="actions">
          <button class="btn signal" :disabled="analyzing" @click="runAnalyze">
            {{ analyzing ? '分析中…' : analyses && Object.keys(analyses).length ? '重新分析' : '开始分析' }}
          </button>
        </div>

        <div v-if="analyses && Object.keys(analyses).length" class="analysis-grid">
          <!-- missing -->
          <article v-if="a('missing')" class="acard">
            <h3>缺失值分析</h3>
            <p class="acard-note">整体缺失率 {{ ((a('missing').overall_rate || 0) * 100).toFixed(2) }}%</p>
            <div v-for="c in a('missing').by_column" :key="c.column" class="bar-row">
              <span class="bar-label">{{ c.column }}</span>
              <span class="bar"><i :style="{ width: Math.max(2, c.rate * 100) + '%' }"></i></span>
              <span class="bar-val mono">{{ (c.rate * 100).toFixed(2) }}% · 缺口{{ c.longest_gap }}</span>
            </div>
          </article>

          <!-- outliers -->
          <article v-if="a('outliers')" class="acard">
            <h3>异常值检测</h3>
            <p class="acard-note">方法 {{ a('outliers').method.toUpperCase() }} · 共 {{ a('outliers').total }} 个</p>
            <div v-for="c in a('outliers').by_column" :key="c.column" class="kv-row">
              <span>{{ c.column }}</span>
              <span class="mono">{{ c.count }}（{{ (c.rate * 100).toFixed(2) }}%）</span>
            </div>
          </article>

          <!-- correlation -->
          <article v-if="a('correlation')" class="acard wide">
            <h3>相关性矩阵</h3>
            <p class="acard-note">方法 {{ a('correlation').method }}</p>
            <div v-if="a('correlation').matrix.length" class="corr">
              <div class="corr-row corr-head">
                <span></span>
                <span v-for="c in a('correlation').columns" :key="c" class="corr-h">{{ c }}</span>
              </div>
              <div v-for="(row, i) in a('correlation').matrix" :key="i" class="corr-row">
                <span class="corr-h">{{ a('correlation').columns[i] }}</span>
                <span v-for="(v, j) in row" :key="j" class="corr-cell mono" :style="corrStyle(v)">{{ v }}</span>
              </div>
            </div>
          </article>

          <!-- trend -->
          <article v-if="a('trend')" class="acard">
            <h3>趋势</h3>
            <div v-for="c in a('trend').by_column" :key="c.column" class="kv-row">
              <span>{{ c.column }}</span>
              <span class="mono">{{ c.direction }} · 强度 {{ c.trend_strength ?? '—' }}</span>
            </div>
          </article>

          <!-- periodicity -->
          <article v-if="a('periodicity')" class="acard">
            <h3>周期 / 季节性</h3>
            <div v-for="c in a('periodicity').by_column" :key="c.column" class="period-row">
              <div class="kv-row">
                <span>{{ c.column }}</span>
                <span class="mono">主周期 {{ (c.dominant_periods || []).join('、') || '—' }} · 季节强度 {{ c.seasonality_strength ?? '—' }}</span>
              </div>
              <svg class="acf" viewBox="0 0 180 44" preserveAspectRatio="none">
                <line x1="0" y1="22" x2="180" y2="22" class="acf-axis" />
                <polyline :points="acfPoints(c.acf || [])" class="acf-line" />
              </svg>
            </div>
          </article>

          <!-- stationarity -->
          <article v-if="a('stationarity')" class="acard">
            <h3>平稳性（ADF / KPSS）</h3>
            <div v-for="c in a('stationarity').by_column" :key="c.column" class="kv-row">
              <span>{{ c.column }}</span>
              <span class="mono">
                ADF p={{ c.adf_pvalue ?? '—' }} · KPSS p={{ c.kpss_pvalue ?? '—' }} ·
                <b class="concl">{{ c.conclusion }}</b>
              </span>
            </div>
          </article>
        </div>

        <div class="preprocess">
          <h3 class="sub-title">预处理</h3>
          <div class="impute-row">
            <label class="field-label mono impute-label">缺失值填充</label>
            <select v-model="imputeMethod" class="field impute-select">
              <option value="none">不填充</option>
              <option v-for="o in imputeOptions" :key="o.value" :value="o.value">{{ o.label }}</option>
            </select>
          </div>
          <p v-if="advancedImpute" class="hint mono">
            高级方法将处理「所有有缺失的列」，数据量大（如 pems04）时可能较慢，请耐心等待。
          </p>
          <div class="step-list">
            <label v-for="s in stepOptions" :key="s.key" class="step">
              <input type="checkbox" :checked="selectedSteps.has(s.key)" @change="toggleStep(s.key)" />
              <span>{{ s.label }}</span>
            </label>
          </div>
          <div class="pre-row">
            <label class="ratio">训练集比例
              <input v-model.number="trainRatio" type="number" min="0.5" max="0.95" step="0.05" class="field ratio-input" />
            </label>
            <button
              class="btn signal"
              :disabled="preprocessing || (selectedSteps.size === 0 && imputeMethod === 'none')"
              @click="runPreprocess"
            >
              {{ preprocessing ? '处理中…' : '执行预处理' }}
            </button>
          </div>

          <div v-if="preprocessResult" class="pr-result">
            <div class="kv-row"><span>状态</span><span class="mono">{{ preprocessResult.status }}</span></div>
            <div v-if="preprocessResult.before_stats" class="kv-row">
              <span>缺失率</span>
              <span class="mono">
                {{ (preprocessResult.before_stats.missing_rate * 100).toFixed(2) }}% →
                {{ ((preprocessResult.after_stats?.missing_rate ?? 0) * 100).toFixed(2) }}%
              </span>
            </div>
            <div class="kv-row"><span>处理步骤</span><span class="mono">{{ (preprocessResult.applied || []).length }} 项</span></div>
            <template v-if="preprocessResult.download_url">
              <p class="pr-note">预处理已完成，可下载处理后的数据集（CSV，含时间索引列）。</p>
              <a class="download-btn" :href="preprocessResult.download_url" download>
                <AppIcon name="download" :size="16" /> 下载处理后数据（CSV）
              </a>
            </template>
            <p v-if="preprocessResult.error" class="note err">{{ preprocessResult.error }}</p>
          </div>
        </div>
      </section>
    </div>
  </div>
</template>

<style scoped>
.data-page {
  min-height: 100%;
}

.wrap {
  max-width: 1160px;
  margin: 0 auto;
  padding: 44px 32px 72px;
}

.top-grid {
  display: grid;
  grid-template-columns: 360px minmax(0, 1fr);
  gap: 16px;
  align-items: start;
}

.panel {
  padding: 20px;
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

.dropfile {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 14px;
  background: var(--color-surface-muted);
  border-radius: 10px;
  cursor: pointer;
}

.dropfile-icon {
  display: grid;
  place-items: center;
  width: 36px;
  height: 36px;
  color: var(--brand);
  background: var(--brand-soft);
  border-radius: 9px;
}

.dropfile-text {
  display: flex;
  flex-direction: column;
  gap: 2px;
  min-width: 0;
}

.dropfile-title {
  font-size: var(--fs-3);
  font-weight: 600;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.dropfile-sub {
  font-size: 11px;
  color: var(--text-2);
}

.panel .btn {
  width: 100%;
  margin-top: 12px;
  height: 40px;
  border: none;
  border-radius: 10px;
  background: var(--brand);
  color: #fff;
  font-size: var(--fs-3);
  font-weight: 600;
  cursor: pointer;
}

.panel .btn:disabled {
  opacity: 0.4;
  cursor: not-allowed;
}

.note {
  margin: 10px 0 0;
  font-size: var(--fs-2);
  color: var(--color-success);
  line-height: 1.5;
}

.note.err {
  color: var(--color-danger-strong);
}

.empty {
  color: var(--text-2);
  font-size: var(--fs-2);
}

.ds-list {
  display: flex;
  flex-direction: column;
  gap: 4px;
  margin: 0;
  padding: 0;
  list-style: none;
  max-height: 320px;
  overflow-y: auto;
}

.ds-row {
  display: flex;
  align-items: center;
  gap: 10px;
  width: 100%;
  padding: 10px;
  border: 1px solid transparent;
  border-radius: 9px;
  background: none;
  text-align: left;
  cursor: pointer;
}

.ds-row:hover {
  background: var(--color-surface-muted);
}

.ds-row.active {
  background: var(--brand-soft);
  border-color: var(--color-accent-border);
}

.ds-name {
  flex: 1;
  min-width: 0;
  font-size: var(--fs-3);
  font-weight: 600;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.ds-meta {
  font-size: 11px;
  color: var(--text-2);
  white-space: nowrap;
}

.ds-status {
  font-size: 11px;
  padding: 2px 7px;
  border-radius: 6px;
  background: var(--color-surface-muted);
  color: var(--color-text-subtle);
}

.ds-status.ready {
  background: var(--color-success-soft);
  color: var(--color-success);
}

.ds-status.failed {
  background: var(--color-danger-soft);
  color: var(--color-danger-strong);
}

.detail {
  margin-top: 16px;
}

.schema-grid {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 10px 20px;
  margin-bottom: 16px;
}

.spec {
  display: flex;
  flex-direction: column;
  gap: 3px;
}

.spec .k {
  font-size: 11px;
  color: var(--text-2);
}

.spec .v {
  font-size: var(--fs-3);
  color: var(--text);
}

.table-wrap {
  overflow-x: auto;
  border: 1px solid var(--line);
  border-radius: 10px;
  margin-bottom: 16px;
}

.preview {
  border-collapse: collapse;
  width: 100%;
  font-size: 12px;
}

.preview th,
.preview td {
  padding: 6px 10px;
  border-bottom: 1px solid var(--line);
  text-align: left;
  white-space: nowrap;
}

.preview th {
  background: var(--color-surface-muted);
  color: var(--color-text-muted);
  font-weight: 500;
}

.actions {
  display: flex;
  gap: 10px;
  margin-bottom: 18px;
}

.btn.signal {
  height: 38px;
  padding: 0 16px;
  border: none;
  border-radius: 9px;
  background: var(--brand);
  color: #fff;
  font-size: var(--fs-3);
  font-weight: 600;
  cursor: pointer;
}

.btn.signal:disabled {
  opacity: 0.4;
  cursor: not-allowed;
}

.analysis-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 14px;
  margin-bottom: 20px;
}

.acard {
  padding: 16px;
  border: 1px solid var(--line);
  border-radius: 12px;
  background: var(--color-surface-subtle);
}

.acard.wide {
  grid-column: 1 / -1;
}

.acard h3 {
  margin: 0 0 8px;
  font-size: var(--fs-3);
  font-weight: 700;
}

.acard-note {
  margin: 0 0 10px;
  font-size: var(--fs-2);
  color: var(--text-2);
}

.bar-row {
  display: grid;
  grid-template-columns: 90px 1fr auto;
  align-items: center;
  gap: 10px;
  margin-bottom: 6px;
  font-size: 12px;
}

.bar-label {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.bar {
  height: 8px;
  border-radius: 999px;
  background: var(--color-surface-muted);
  overflow: hidden;
}

.bar i {
  display: block;
  height: 100%;
  background: var(--brand);
  border-radius: 999px;
}

.bar-val {
  font-size: 11px;
  color: var(--text-2);
  white-space: nowrap;
}

.kv-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 5px 0;
  font-size: 12.5px;
  border-bottom: 1px dashed var(--line);
}

.kv-row:last-child {
  border-bottom: none;
}

.mono {
  font-family: var(--font-mono);
  font-variant-numeric: tabular-nums;
}

.corr {
  display: inline-block;
}

.corr-row {
  display: flex;
  gap: 2px;
  margin-bottom: 2px;
}

.corr-h {
  width: 64px;
  font-size: 11px;
  color: var(--text-2);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.corr-cell {
  width: 64px;
  height: 28px;
  display: grid;
  place-items: center;
  border-radius: 4px;
  font-size: 11px;
}

.period-row {
  margin-bottom: 10px;
}

.acf {
  width: 100%;
  height: 44px;
  fill: none;
}

.acf-axis {
  stroke: var(--line);
  stroke-width: 1;
}

.acf-line {
  stroke: var(--brand);
  stroke-width: 1.4;
}

.concl {
  color: var(--brand);
}

.preprocess {
  border-top: 1px solid var(--line);
  padding-top: 16px;
}

.sub-title {
  margin: 0 0 10px;
  font-size: var(--fs-3);
  font-weight: 700;
}

.impute-row {
  display: flex;
  align-items: center;
  gap: 12px;
  margin-bottom: 12px;
}

.impute-label {
  margin: 0;
  min-width: 72px;
}

.impute-select {
  max-width: 240px;
  height: 34px;
}

.hint {
  margin: 0 0 12px;
  font-size: 11px;
  line-height: 1.5;
  color: var(--text-2);
}

.step-list {
  display: flex;
  flex-wrap: wrap;
  gap: 10px 18px;
  margin-bottom: 14px;
}

.step {
  display: flex;
  align-items: center;
  gap: 7px;
  font-size: var(--fs-2);
  cursor: pointer;
}

.pre-row {
  display: flex;
  align-items: center;
  gap: 16px;
  flex-wrap: wrap;
}

.ratio {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: var(--fs-2);
  color: var(--text-2);
}

.ratio-input {
  width: 80px;
  height: 34px;
}

.pr-result {
  margin-top: 14px;
  display: flex;
  flex-direction: column;
  gap: 8px;
  padding: 14px;
  border: 1px solid var(--line);
  border-radius: 10px;
  background: var(--color-surface-subtle);
}

.pr-note {
  margin: 4px 0 0;
  font-size: var(--fs-2);
  color: var(--text-2);
}

.download-btn {
  align-self: flex-start;
  display: inline-flex;
  align-items: center;
  gap: 8px;
  height: 38px;
  padding: 0 16px;
  border-radius: 9px;
  background: var(--brand);
  color: #fff;
  font-size: var(--fs-3);
  font-weight: 600;
  text-decoration: none;
  transition: background var(--motion-click) var(--motion-ease-out);
}

.download-btn:hover {
  background: var(--color-accent-hover);
}

@media (max-width: 900px) {
  .top-grid {
    grid-template-columns: 1fr;
  }

  .schema-grid {
    grid-template-columns: 1fr 1fr;
  }

  .analysis-grid {
    grid-template-columns: 1fr;
  }
}

@media (max-width: 640px) {
  .wrap {
    padding: 28px 16px 56px;
  }

  .schema-grid {
    grid-template-columns: 1fr;
  }
}
</style>
