<template>
  <div v-if="error" class="error-fallback" role="alert">
    <div class="error-fallback__icon">⚠️</div>
    <h3 class="error-fallback__title">{{ displayTitle }}</h3>
    <p class="error-fallback__message">{{ error.message }}</p>
    <p v-if="error.code" class="error-fallback__code">{{ error.code }}</p>
    <div class="error-fallback__actions">
      <button
        v-if="showRetry && manualRetryVisible"
        class="error-fallback__btn error-fallback__btn--primary"
        @click="handleRetry"
      >
        重试
      </button>
      <button
        class="error-fallback__btn error-fallback__btn--secondary"
        @click="handleRefresh"
      >
        刷新页面
      </button>
    </div>
    <p v-if="autoRetryInfo" class="error-fallback__retry-info">{{ autoRetryInfo }}</p>
  </div>
  <slot v-else />
</template>

<script setup lang="ts">
import { ref, computed, onMounted, onUnmounted, onErrorCaptured } from 'vue'
import { translateError, type BusinessError } from '../utils/error-translator'

// =====================================================
// ErrorBoundary.vue — 原型韧性全局错误边界
// 版本：V1.0.0 | 2026-08-06
//
// 职责：
// 1. 捕获子组件树中所有未处理的错误
// 2. 只崩溃出错组件，不影响兄弟组件
// 3. 显示业务语言错误描述（不显示技术栈）
// 4. 支持自动重试 + 手动重试 + 刷新页面
//
// 使用方式：
//   <ErrorBoundary module-name="product">
//     <ProductList />
//   </ErrorBoundary>
// =====================================================

const props = withDefaults(
  defineProps<{
    /** 自定义降级标题 */
    fallbackTitle?: string
    /** 业务模块名（必填），用于错误翻译 */
    moduleName: string
    /** 错误回调 */
    onCatchError?: (error: BusinessError) => void
    /** 是否显示重试按钮 */
    showRetry?: boolean
    /** 自动重试次数 */
    autoRetryCount?: number
    /** 是否捕获全局未处理 Promise 异常（多区块页面建议保持 false，避免击穿兄弟组件） */
    captureGlobalRejection?: boolean
  }>(),
  {
    fallbackTitle: '',
    showRetry: true,
    autoRetryCount: 3,
    captureGlobalRejection: false,
  }
)

const emit = defineEmits<{
  (e: 'error', error: BusinessError): void
  (e: 'retry', attempt: number): void
}>()

// =====================================================
// 状态
// =====================================================
const error = ref<BusinessError | null>(null)
const retryCount = ref(0)
const autoRetryTimer = ref<ReturnType<typeof setTimeout> | null>(null)

// =====================================================
// 计算属性
// =====================================================
const displayTitle = computed(() => {
  return props.fallbackTitle || '该区域暂时无法加载'
})

const manualRetryVisible = computed(() => {
  return retryCount.value >= props.autoRetryCount
})

const autoRetryInfo = computed(() => {
  if (!error.value || retryCount.value >= props.autoRetryCount) return null
  const remain = props.autoRetryCount - retryCount.value
  return `系统将自动重试（剩余 ${remain}/${props.autoRetryCount} 次）`
})

// =====================================================
// 方法
// =====================================================

/**
 * 核心错误处理函数——捕获错误并翻译
 */
function handleError(err: unknown): void {
  // 翻译为业务语言
  const businessError = translateError(err, props.moduleName)

  // 设置状态
  error.value = businessError

  // 触发事件
  emit('error', businessError)
  props.onCatchError?.(businessError)

  // 开发模式下打印技术详情（不暴露给用户）
  if (import.meta.env.DEV) {
    console.groupCollapsed(
      `[ErrorBoundary] ${props.moduleName} - ${businessError.code}`
    )
    console.log('Business:', businessError.message)
    console.log('Technical:', err)
    console.groupEnd()
  }

  // 启动自动重试
  if (props.autoRetryCount > 0) {
    scheduleAutoRetry()
  }
}

/**
 * 自动重试调度器
 */
function scheduleAutoRetry(): void {
  if (retryCount.value >= props.autoRetryCount) return

  autoRetryTimer.value = setTimeout(() => {
    retryCount.value++
    emit('retry', retryCount.value)
    handleRetry()
  }, 2000) // 2秒后自动重试
}

/**
 * 手动重试
 */
function handleRetry(): void {
  // 清除之前的自动重试定时器
  if (autoRetryTimer.value) {
    clearTimeout(autoRetryTimer.value)
    autoRetryTimer.value = null
  }

  // 重置错误状态，重新渲染组件
  error.value = null
}

/**
 * 刷新页面
 */
function handleRefresh(): void {
  window.location.reload()
}

/**
 * 重置组件——外部调用（如数据重新准备好后）
 */
function reset(): void {
  error.value = null
  retryCount.value = 0
  if (autoRetryTimer.value) {
    clearTimeout(autoRetryTimer.value)
    autoRetryTimer.value = null
  }
}

// =====================================================
// Vue 生命周期错误捕获
// =====================================================
onMounted(() => {
  window.addEventListener('error', onWindowError)
  if (props.captureGlobalRejection) {
    window.addEventListener('unhandledrejection', onUnhandledRejection)
  }
})

onUnmounted(() => {
  window.removeEventListener('error', onWindowError)
  if (props.captureGlobalRejection) {
    window.removeEventListener('unhandledrejection', onUnhandledRejection)
  }
  if (autoRetryTimer.value) {
    clearTimeout(autoRetryTimer.value)
  }
})

/**
 * 全局 JS/资源错误捕获（仅响应归属当前模块 DOM 树内的元素错误）
 */
function onWindowError(event: ErrorEvent): void {
  const target = event.target
  if (
    target instanceof HTMLElement &&
    target.closest('[data-module]')?.getAttribute('data-module') === props.moduleName
  ) {
    event.preventDefault()
    handleError(event.error || event.message)
  }
}

/**
 * 未处理的 Promise 拒绝（仅在显式开启 captureGlobalRejection 时生效）
 */
function onUnhandledRejection(event: PromiseRejectionEvent): void {
  event.preventDefault()
  handleError(event.reason)
}

// =====================================================
// 暴露方法给父组件
// =====================================================
defineExpose({
  reset,
  handleError,
  hasError: computed(() => error.value !== null),
  currentError: error,
})

// =====================================================
// Vue 错误捕获（组件渲染错误）
// =====================================================
onErrorCaptured((err: unknown): boolean => {
  handleError(err)
  return false
})
</script>

<style scoped>
.error-fallback {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  padding: 2rem 1.5rem;
  margin: 1rem 0;
  border-radius: 8px;
  background: #fef2f2;
  border: 1px solid #fecaca;
  text-align: center;
  min-height: 180px;
}

.error-fallback__icon {
  font-size: 2rem;
  margin-bottom: 0.75rem;
}

.error-fallback__title {
  font-size: 1rem;
  font-weight: 600;
  color: #991b1b;
  margin: 0 0 0.5rem 0;
}

.error-fallback__message {
  font-size: 0.875rem;
  color: #7f1d1d;
  margin: 0 0 0.25rem 0;
  line-height: 1.5;
  max-width: 400px;
}

.error-fallback__code {
  font-size: 0.75rem;
  color: #9ca3af;
  font-family: monospace;
  margin: 0.25rem 0 1rem 0;
}

.error-fallback__actions {
  display: flex;
  gap: 0.75rem;
  margin-top: 0.5rem;
}

.error-fallback__btn {
  padding: 0.5rem 1.25rem;
  border-radius: 6px;
  font-size: 0.875rem;
  font-weight: 500;
  cursor: pointer;
  border: none;
  transition: all 0.15s ease;
}

.error-fallback__btn--primary {
  background: #dc2626;
  color: white;
}

.error-fallback__btn--primary:hover {
  background: #b91c1c;
}

.error-fallback__btn--secondary {
  background: #fff;
  color: #374151;
  border: 1px solid #d1d5db;
}

.error-fallback__btn--secondary:hover {
  background: #f9fafb;
}

.error-fallback__retry-info {
  font-size: 0.75rem;
  color: #9ca3af;
  margin-top: 0.75rem;
}
</style>
