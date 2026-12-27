<template>
  <el-card class="panel-card upload-card" shadow="never">
    <template #header>
      <div class="panel-head">
        <div>
          <span class="section-kicker">INPUT</span>
          <h2>上传花卉图片</h2>
        </div>
        <div class="upload-head-tools">
          <span class="panel-tip">JPG / PNG · 最大 8MB</span>
          <el-button
            class="upload-camera-button"
            size="small"
            :icon="Camera"
            :disabled="disabled || loading"
            @click="cameraVisible = true"
          >
            拍照
          </el-button>
        </div>
      </div>
    </template>

    <div
      v-loading="loading"
      element-loading-text="正在识别…"
      class="upload-stage"
    >
      <div v-if="!previewUrl">
        <el-upload
          ref="uploadRef"
          class="flower-upload"
          drag
          :auto-upload="false"
          :show-file-list="false"
          :limit="1"
          accept=".jpg,.jpeg,.png,image/jpeg,image/png"
          :disabled="disabled || loading"
          :on-change="handleChange"
        >
          <el-icon class="upload-icon"><UploadFilled /></el-icon>
          <div class="upload-text">
            拖拽图片到此处，或 <span>点击选择</span>
          </div>
          <div class="upload-subtext">支持一张图片上传，上传前可预览</div>
        </el-upload>
      </div>

      <div v-else class="preview-stage">
        <div class="preview-frame">
          <el-image
            :src="previewUrl"
            :preview-src-list="[previewUrl]"
            :preview-teleported="true"
            :hide-on-click-modal="true"
            fit="contain"
            class="preview-image"
            alt="待识别图片预览"
          />
          <div class="preview-badge">待识别</div>
        </div>
        <div class="file-meta">
          <div class="file-name" :title="file?.name">{{ file?.name }}</div>
          <div class="file-size">{{ formatSize(file?.size) }}</div>
        </div>
        <div class="upload-actions">
          <el-button
            type="primary"
            size="large"
            :icon="Search"
            :loading="loading"
            :disabled="loading || disabled"
            @click="submit"
          >
            开始识别
          </el-button>
          <el-button
            size="large"
            :icon="Delete"
            :disabled="loading"
            @click="clear"
          >
            移除
          </el-button>
        </div>
        <p class="preview-note">点击图片可放大查看原始上传图</p>
      </div>
    </div>

    <CameraCapture
      v-model="cameraVisible"
      @captured="handleCameraCaptured"
    />
  </el-card>
</template>

<script setup>
import { onBeforeUnmount, ref, watch } from 'vue'
import { ElMessage } from 'element-plus'
import { Camera, Delete, Search, UploadFilled } from '@element-plus/icons-vue'
import CameraCapture from './CameraCapture.vue'

const props = defineProps({
  file: {
    type: [File, Object],
    default: null
  },
  loading: {
    type: Boolean,
    default: false
  },
  disabled: {
    type: Boolean,
    default: false
  }
})

const emit = defineEmits(['update:file', 'submit'])
const uploadRef = ref(null)
const previewUrl = ref('')
const cameraVisible = ref(false)
let objectUrl = ''

const MAX_SIZE = 8 * 1024 * 1024
const ALLOWED_EXTENSIONS = ['jpg', 'jpeg', 'png']
const ALLOWED_TYPES = ['image/jpeg', 'image/jpg', 'image/png']

function formatSize(size) {
  if (!size) return '—'
  if (size < 1024) return `${size} B`
  if (size < 1024 * 1024) return `${(size / 1024).toFixed(1)} KB`
  return `${(size / 1024 / 1024).toFixed(2)} MB`
}

function revokePreview() {
  if (objectUrl) {
    URL.revokeObjectURL(objectUrl)
    objectUrl = ''
  }
}

watch(
  () => props.file,
  (file) => {
    revokePreview()
    if (file) {
      objectUrl = URL.createObjectURL(file)
      previewUrl.value = objectUrl
    } else {
      previewUrl.value = ''
    }
  },
  { immediate: true }
)

function validateFile(raw) {
  if (!raw) return '未选择图片'
  const extension = raw.name?.split('.').pop()?.toLowerCase() || ''
  if (!ALLOWED_EXTENSIONS.includes(extension)) {
    return '仅支持 JPG / JPEG / PNG 图片'
  }
  if (raw.type && !ALLOWED_TYPES.includes(raw.type.toLowerCase())) {
    return '文件类型不是 JPG / PNG'
  }
  if (raw.size > MAX_SIZE) {
    return '单张图片不能超过 8MB'
  }
  return ''
}

function acceptFile(raw) {
  if (props.disabled || props.loading) return
  const error = validateFile(raw)
  if (error) {
    ElMessage.error(error)
    uploadRef.value?.clearFiles()
    return
  }
  emit('update:file', raw)
  uploadRef.value?.clearFiles()
}

function handleChange(uploadFile) {
  acceptFile(uploadFile.raw)
}

function handleCameraCaptured(file) {
  acceptFile(file)
}

function submit() {
  if (!props.file || props.loading || props.disabled) return
  emit('submit')
}

function clear() {
  if (props.loading) return
  uploadRef.value?.clearFiles()
  emit('update:file', null)
}
</script>
