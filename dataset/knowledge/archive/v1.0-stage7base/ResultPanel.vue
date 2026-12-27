<template>
  <el-card ref="reportCardRef" class="panel-card result-card" shadow="never">
    <template #header>
      <div class="panel-head">
        <div>
          <span class="section-kicker">OUTPUT</span>
          <h2>识别结果</h2>
        </div>
      </div>
    </template>

    <div v-if="loading" class="result-loading">
      <el-skeleton :rows="8" animated />
      <p class="loading-caption">正在识别…</p>
    </div>

    <div v-else-if="!result" class="result-empty">
      <el-empty description="上传一张花卉图片，开始识别" :image-size="112">
        <template #description>
          <p class="empty-title">等待一张花开</p>
          <p class="empty-subtitle">支持真实花卉、干花、插画与卡通风格；最终结论以后端返回的三分支为准。</p>
        </template>
      </el-empty>
      <div class="empty-steps">
        <span>1. 上传或拖拽图片</span>
        <span>2. 点击开始识别</span>
        <span>3. 查看 Top3 与百科</span>
      </div>
    </div>

    <template v-else>
      <div class="report-actions" data-html2canvas-ignore="true">
        <el-button :icon="favorited ? StarFilled : Star" @click="toggleFavoriteResult">
          {{ favorited ? '已收藏' : '收藏' }}
        </el-button>
        <el-button
          :icon="View"
          :disabled="!previewUrl || !showTop3"
          @click="compareVisible = true"
        >
          对比
        </el-button>
        <el-button :icon="Download" :loading="exporting" @click="exportReportPng">
          导出 PNG
        </el-button>
      </div>

      <div class="report-head" :class="branchClass">
        <div class="report-image">
          <img
            v-if="previewUrl"
            :src="previewUrl"
            :alt="result.image?.filename || '上传图片'"
          />
          <div v-else class="report-image-placeholder">
            <el-icon :size="28"><Picture /></el-icon>
            <span>暂无原图</span>
          </div>
        </div>
        <div class="report-identity">
          <span class="report-kicker">IDENTIFICATION REPORT</span>
          <h3 class="report-name">{{ reportHeading.title }}</h3>
          <p class="report-subtitle">{{ reportHeading.subtitle }}</p>
          <div class="report-meta">
            <span class="report-confidence" :class="branchClass">
              {{ confidenceBadge.label }} {{ confidenceBadge.value }}
            </span>
            <span class="report-latency">推理耗时 {{ formatMs(result.latency_ms) }}</span>
          </div>
        </div>
      </div>

      <div class="result-banner" :class="branchClass">
        <div class="banner-icon">
          <el-icon :size="26">
            <CircleCheckFilled v-if="result.branch === 'identified'" />
            <WarningFilled v-else-if="result.branch === 'flower_uncertain'" />
            <InfoFilled v-else />
          </el-icon>
        </div>
        <div class="banner-copy">
          <div class="banner-title">{{ branchTitle }}</div>
          <div class="banner-subtitle">
            <template v-if="result.branch === 'not_flower'">
              <span>
                门控分数 {{ formatScore(result.gate_score) }} 低于阈值
                {{ formatScore(result.confidence?.gate_threshold) }}
              </span>
              <span>未进入 102 类分类</span>
            </template>
            <template v-else>
              <span>gate_score {{ formatScore(result.gate_score) }}</span>
              <span v-if="result.top3?.[0]">
                Top1 {{ formatPercent(result.top3[0].probability) }}
              </span>
            </template>
          </div>
        </div>
      </div>

      <el-alert
        v-if="result.branch === 'flower_uncertain'"
        type="warning"
        :closable="false"
        show-icon
        title="识别结果不确定"
        description="后端判定置信条件未满足（Top1 概率或 Top1-Top2 margin 未达到阈值）；请更换清晰、主体完整的图片。下方 Top3 仅供排查。"
      />

      <section v-if="showTop3" class="block">
        <div class="block-head">
          <h3>{{ result.branch === 'flower_uncertain' ? 'Top3 诊断候选' : 'Top3 识别候选' }}</h3>
          <el-tag v-if="result.top3_provisional" type="warning" effect="plain" round>
            非确定结果
          </el-tag>
          <span v-else class="block-hint">按后端返回顺序</span>
        </div>
        <div class="top-list">
          <div
            v-for="item in result.top3"
            :key="item.rank"
            class="top-row"
            :class="[
              `is-rank-${item.rank}`,
              {
                'is-first': item.rank === top3[0]?.rank,
                'is-tiny': isTinyProbability(item.probability)
              }
            ]"
          >
            <div class="rank">{{ item.rank }}</div>
            <div class="top-main">
              <div class="top-name">
                {{ item.name_en || '未知类别' }}
                <span class="top-id">{{ item.id }}</span>
              </div>
              <div class="top-sub">
                label #{{ item.label_index }}
                <span v-if="item.knowledge_status === 'pending'" class="inline-warning">
                  百科待核验
                </span>
                <span v-if="item.knowledge_risk_level === 'high'" class="inline-danger">
                  高风险
                </span>
              </div>
              <div class="prob-track" aria-hidden="true">
                <div class="prob-fill" :style="{ width: probabilityWidth(item.probability) }" />
              </div>
            </div>
            <div
              class="top-prob"
              :class="{ 'is-tiny': isTinyProbability(item.probability) }"
            >
              {{ formatPercent(item.probability) }}
            </div>
          </div>
        </div>
        <p v-if="result.branch === 'flower_uncertain'" class="muted-note">
          注：Top3 为后端诊断候选，不能作为确定品种展示；当前分支不查询知识库。
        </p>
      </section>

      <el-collapse v-model="thresholdOpen" class="threshold-collapse">
        <el-collapse-item name="thresholds">
          <template #title>
            <span class="threshold-title">阈值明细</span>
            <span class="threshold-hint">gate / Top1 / margin / 推理设备</span>
          </template>
          <div class="metric-grid">
            <div class="metric">
              <span class="metric-label">门控分数 gate_score</span>
              <strong>{{ formatScore(result.gate_score) }}</strong>
              <small>阈值 {{ formatScore(result.confidence?.gate_threshold) }}</small>
            </div>
            <template v-if="result.branch !== 'not_flower'">
              <div class="metric">
                <span class="metric-label">Top1 概率</span>
                <strong>{{ formatScore(result.confidence?.top1_probability) }}</strong>
                <small>阈值 {{ formatScore(result.confidence?.classifier_threshold) }}</small>
              </div>
              <div
                v-if="result.branch === 'flower_uncertain'"
                class="metric metric-reason"
              >
                <span class="metric-label">置信条件</span>
                <p>{{ uncertaintyReason }}</p>
              </div>
              <div v-else class="metric">
                <span class="metric-label">Top1-Top2 margin</span>
                <strong>{{ formatScore(result.confidence?.margin) }}</strong>
                <small>阈值 {{ formatScore(result.confidence?.margin_threshold) }}</small>
              </div>
            </template>
            <div class="metric">
              <span class="metric-label">推理设备</span>
              <strong>{{ result.device === 'cuda' ? 'GPU / CUDA' : 'CPU' }}</strong>
              <small>{{ result.fallback_used ? '已触发 GPU 回退' : '温度 T=' + formatScore(result.confidence?.temperature, 4) }}</small>
            </div>
            <div v-if="result.branch === 'not_flower'" class="metric-note">
              {{ notFlowerReason }}
            </div>
          </div>
          <div class="timing-strip">
            <span>预处理 {{ formatMs(result.timings_ms?.preprocess) }}</span>
            <span>门控 {{ formatMs(result.timings_ms?.gate) }}</span>
            <span>分类 {{ formatMs(result.timings_ms?.classifier) }}</span>
            <span>模型合计 {{ formatMs(result.timings_ms?.total) }}</span>
            <span>服务端总耗时 {{ formatMs(result.latency_ms) }}</span>
          </div>
        </el-collapse-item>
      </el-collapse>

      <section v-if="result.branch === 'identified'" class="block knowledge-block">
        <div class="block-head">
          <h3>花卉百科</h3>
          <div class="knowledge-tags">
            <el-tag v-if="knowledge.production_ready" type="success" effect="light">已核验</el-tag>
            <el-tag v-else type="warning" effect="light">待核验</el-tag>
            <el-tag v-if="knowledge.risk_level" :type="knowledge.risk_level === 'high' ? 'danger' : 'info'" effect="plain">
              {{ knowledge.risk_level === 'high' ? '高风险' : '一般风险' }}
            </el-tag>
          </div>
        </div>

        <el-alert
          v-if="result.knowledge?.warning"
          type="warning"
          :closable="false"
          show-icon
          :title="result.knowledge.warning"
          :description="knowledgeAlertDescription"
        />

        <div v-if="knowledge.display_mode === 'redacted'" class="redacted-box">
          <el-icon :size="24"><Lock /></el-icon>
          <div>
            <strong>高风险条目，百科内容已隐藏</strong>
            <p>当前条目仍处于待核验状态。为避免展示未经确认的内容，前端不会渲染任何百科字段。</p>
          </div>
        </div>

        <div v-else-if="profile" class="profile">
          <div class="profile-title">
            <div>
              <h4>{{ profile.name_zh || profile.name_en || top3[0]?.name_en }}</h4>
              <p>{{ profile.scientific_name || '—' }}</p>
            </div>
            <span class="profile-id">{{ knowledge.id || result.identified?.id }}</span>
          </div>

          <el-descriptions :column="1" border class="profile-descriptions">
            <el-descriptions-item
              v-for="field in identityFields"
              :key="field.label"
              :label="field.label"
            >
              {{ field.value }}
            </el-descriptions-item>
          </el-descriptions>

          <template v-if="knowledge.display_mode === 'full'">
            <el-descriptions :column="1" border class="profile-descriptions extra-descriptions">
              <el-descriptions-item
                v-for="field in fullFields"
                :key="field.label"
                :label="field.label"
              >
                {{ field.value }}
              </el-descriptions-item>
            </el-descriptions>

            <div v-if="careEntries.length" class="care-box">
              <h5>养护建议</h5>
              <div class="care-grid">
                <div v-for="entry in careEntries" :key="entry[0]" class="care-item">
                  <span>{{ careLabels[entry[0]] || entry[0] }}</span>
                  <p>{{ entry[1] }}</p>
                </div>
              </div>
            </div>

            <div v-if="sources.length" class="sources-box">
              <h5>参考来源</h5>
              <a
                v-for="source in sources"
                :key="source.url"
                :href="source.url"
                target="_blank"
                rel="noreferrer"
              >
                {{ source.title || source.url }}
              </a>
            </div>
          </template>

          <p v-else class="muted-note">
            当前为待核验预览：仅展示身份与图像字段，养护、花语、简介等字段不会展示。
          </p>
        </div>

        <div
          v-else-if="knowledge.display_mode !== 'redacted'"
          class="knowledge-missing"
        >
          <el-icon :size="22"><InfoFilled /></el-icon>
          <span>{{ knowledgeMissingText }}</span>
        </div>
      </section>

      <el-collapse v-model="rawOpen" class="raw-collapse" data-html2canvas-ignore="true">
        <el-collapse-item title="查看后端原始 JSON" name="raw">
          <pre class="raw-json">{{ prettyJson }}</pre>
        </el-collapse-item>
      </el-collapse>

      <CompareDialog
        v-model="compareVisible"
        :preview-url="previewUrl"
        :top3="top3"
      />
    </template>
  </el-card>
</template>

<script setup>
import { computed, ref } from 'vue'
import { ElMessage } from 'element-plus'
import {
  CircleCheckFilled,
  Download,
  InfoFilled,
  Lock,
  Picture,
  Star,
  StarFilled,
  View,
  WarningFilled
} from '@element-plus/icons-vue'
import { useFavorites } from '../composables/useFavorites'
import { imageUrlToDataUrl } from '../utils/image'
import { captureElementPng } from '../utils/export'
import CompareDialog from './CompareDialog.vue'

const props = defineProps({
  result: {
    type: Object,
    default: null
  },
  loading: {
    type: Boolean,
    default: false
  },
  previewUrl: {
    type: String,
    default: ''
  }
})

const rawOpen = ref('')
const thresholdOpen = ref('')
const reportCardRef = ref(null)
const exporting = ref(false)
const compareVisible = ref(false)
const { isFavorite, toggleFavorite, favoriteId } = useFavorites()

const BRANCH_META = {
  identified: { title: '识别成功', className: 'is-success' },
  flower_uncertain: { title: '识别结果不确定', className: 'is-uncertain' },
  not_flower: { title: '未识别为花卉', className: 'is-not-flower' }
}

const careLabels = {
  light: '光照',
  water: '浇水',
  soil: '土壤',
  temperature: '温度',
  pruning: '修剪',
  fertilizer: '施肥'
}

const branchMeta = computed(() => BRANCH_META[props.result?.branch] || BRANCH_META.not_flower)
const branchTitle = computed(() => branchMeta.value.title)
const branchClass = computed(() => branchMeta.value.className)
const top3 = computed(() => props.result?.top3 || [])
const knowledge = computed(() => props.result?.knowledge || {})
const profile = computed(() => knowledge.value.profile)
const showTop3 = computed(
  () => props.result?.branch !== 'not_flower' && top3.value.length > 0
)
const careEntries = computed(() => Object.entries(profile.value?.care || {}))
const sources = computed(() =>
  Array.isArray(profile.value?.sources) ? profile.value.sources.filter((item) => item?.url) : []
)

const identityFields = computed(() => {
  const value = profile.value
  if (!value) return []
  return compactFields([
    ['英文名', value.name_en],
    ['科', value.family],
    ['属', value.genus],
    ['别名', Array.isArray(value.aliases) ? value.aliases.join('、') : value.aliases],
    ['百科配图', value.image],
    ['图片署名', value.image_credit]
  ])
})

const fullFields = computed(() => {
  const value = profile.value
  if (!value) return []
  return compactFields([
    ['花期', value.bloom_period],
    ['花语', value.flower_language],
    ['简介', value.intro],
    ['标签', Array.isArray(value.category_tags) ? value.category_tags.join('、') : value.category_tags]
  ])
})

const knowledgeAlertDescription = computed(() => {
  const k = knowledge.value
  if (k.display_mode === 'redacted') {
    return '这是高风险候选条目，百科字段已隐藏；只能展示模型识别结果与风险提示。'
  }
  if (k.display_mode === 'pending_preview') {
    return '当前仅展示待核验的身份/图像字段；涉及养护、花语、简介等未核验字段不会渲染。'
  }
  if (k.display_mode === 'full') {
    return '该条目已通过核验并标记为 production_ready。'
  }
  return ''
})

const knowledgeMissingText = computed(() => {
  const status = knowledge.value.status
  if (status === 'unavailable') return '知识库当前不可用，暂时无法展示百科信息。'
  if (status === 'missing') return '未找到该类别对应的百科条目，已按缺失处理。'
  if (status === 'not_requested') return '当前分支不查询知识库。'
  return '暂无百科内容。'
})

const notFlowerReason = computed(() => {
  if (props.result?.branch !== 'not_flower') return ''
  const gateThreshold = props.result?.confidence?.gate_threshold
  return (
    '本分支未进入 102 类分类，故不计算 Top1 概率与 margin；' +
    `门控分数 ${formatScore(props.result?.gate_score)} 低于阈值 ${formatScore(gateThreshold)}`
  )
})

const uncertaintyReason = computed(() => {
  if (props.result?.branch !== 'flower_uncertain') return ''
  const confidence = props.result?.confidence || {}
  const top1 = toFiniteNumber(confidence.top1_probability)
  const top1Threshold = toFiniteNumber(confidence.classifier_threshold)
  const margin = toFiniteNumber(confidence.margin)
  const marginThreshold = toFiniteNumber(confidence.margin_threshold)
  const reasons = []

  if (top1 !== null && top1Threshold !== null && top1 < top1Threshold) {
    reasons.push(`Top1 概率 ${formatScore(top1)} 低于阈值 ${formatScore(top1Threshold)}`)
  }
  if (margin !== null && marginThreshold !== null && margin < marginThreshold) {
    reasons.push(`margin ${formatScore(margin)} 低于阈值 ${formatScore(marginThreshold)}`)
  }
  return reasons.length ? reasons.join('；') : '后端返回的置信条件未满足'
})

const reportHeading = computed(() => {
  const branch = props.result?.branch
  const first = top3.value[0]
  if (branch === 'identified') {
    const zh = profile.value?.name_zh
    const en = profile.value?.name_en || first?.name_en
    if (zh) {
      return { title: zh, subtitle: en || '识别成功' }
    }
    if (first?.name_en) {
      return {
        title: first.name_en,
        subtitle: first.id ? `Top1 候选 · ${first.id}` : 'Top1 候选'
      }
    }
    return { title: '识别成功', subtitle: 'Identified' }
  }
  if (branch === 'flower_uncertain') {
    return { title: '待确认花卉', subtitle: first?.name_en || '候选类别' }
  }
  return { title: '非花卉', subtitle: 'Not a flower' }
})

const confidenceBadge = computed(() => {
  if (props.result?.branch === 'not_flower') {
    return { label: '门控', value: formatPercent(props.result?.gate_score) }
  }
  return { label: 'Top1 置信度', value: formatPercent(top3.value[0]?.probability) }
})

const favoriteKey = computed(() => favoriteId(props.result))
const favorited = computed(() => isFavorite(favoriteKey.value))

const prettyJson = computed(() => JSON.stringify(props.result, null, 2))

async function toggleFavoriteResult() {
  if (!props.result) return
  if (favorited.value) {
    toggleFavorite({ id: favoriteKey.value, result: props.result })
    ElMessage.success('已取消收藏')
    return
  }
  const preview = props.previewUrl?.startsWith('data:')
    ? props.previewUrl
    : await imageUrlToDataUrl(props.previewUrl)
  toggleFavorite({
    id: favoriteKey.value,
    result: props.result,
    previewUrl: preview,
    source: 'result'
  })
  if (isFavorite(favoriteKey.value)) {
    ElMessage.success('已收藏，可在“收藏”页查看')
  } else {
    ElMessage.error('收藏失败，请检查浏览器 localStorage 空间')
  }
}

async function exportReportPng() {
  if (exporting.value) return
  exporting.value = true
  try {
    const element = reportCardRef.value?.$el || reportCardRef.value
    const stamp = new Date().toISOString().replace(/[:T]/g, '-').slice(0, 19)
    await captureElementPng(element, `flower-report-${stamp}.png`)
    ElMessage.success('PNG 报告已开始下载')
  } catch (error) {
    ElMessage.error('PNG 导出失败，请稍后重试')
  } finally {
    exporting.value = false
  }
}

function compactFields(entries) {
  return entries
    .filter(([, value]) => value !== null && value !== undefined && value !== '')
    .map(([label, value]) => ({ label, value }))
}

function toFiniteNumber(value) {
  if (value === null || value === undefined || value === '') return null
  const number = Number(value)
  return Number.isFinite(number) ? number : null
}

function formatScore(value, digits = 4) {
  if (value === null || value === undefined || Number.isNaN(Number(value))) return '—'
  return Number(value).toFixed(digits)
}

function formatPercent(value) {
  if (value === null || value === undefined || Number.isNaN(Number(value))) return '—'
  const number = Number(value)
  if (number < 0.0001) return '<0.01%'
  return `${(number * 100).toFixed(2)}%`
}

function isTinyProbability(value) {
  const number = toFiniteNumber(value)
  return number !== null && number < 0.0001
}

function formatMs(value) {
  if (value === null || value === undefined || Number.isNaN(Number(value))) return '—'
  return `${Number(value).toFixed(1)} ms`
}

function probabilityWidth(value) {
  if (value === null || value === undefined || Number.isNaN(Number(value))) return '0%'
  const number = Number(value)
  if (number < 0.0001) return '2%'
  return `${Math.max(0, Math.min(100, number * 100))}%`
}
</script>
