// =====================================================
// useSafeAsync.ts — 安全异步调用 composable
// 版本：V1.0.0 | 2026-08-06
//
// 职责：
// 1. 自动包裹所有异步调用 —— try/catch + 错误翻译 + 降级
// 2. 将技术错误翻译为业务语言
// 3. 应用降级策略（显示缓存数据/空状态）
// 4. 提供统一的加载/错误/数据状态管理
//
// 使用方式：
//   const { data, error, loading, execute } = useSafeAsync(
//     () => api.getProductList(),
//     { module: 'product', fallback: [] }
//   )
// =====================================================

import { ref, type Ref } from 'vue'
import { translateError, type BusinessError } from '@/utils/error-translator'
import { gracefulFallback } from '@/utils/graceful-fallback'

// =====================================================
// 类型定义
// =====================================================

/** useSafeAsync 配置选项 */
export interface UseSafeAsyncOptions<T> {
  /** 业务模块名（必填），如 'product', 'order' */
  module: string
  /** 降级默认值（API 失败时使用） */
  fallback?: T
  /** 错误回调 */
  onError?: (error: BusinessError) => void
  /** 成功回调 */
  onSuccess?: (data: T) => void
  /** 是否静默处理（不显示 toast / 不触发全局通知） */
  silent?: boolean
  /** 是否立即执行（默认 true，设为 false 需手动调用 execute） */
  immediate?: boolean
  /** 最大自动重试次数（默认 3） */
  maxRetries?: number
  /** 重试间隔（毫秒，默认 2000） */
  retryDelay?: number
}

/** useSafeAsync 返回值 */
export interface UseSafeAsyncReturn<T> {
  /** 响应数据 */
  data: Ref<T | null>
  /** 业务错误对象 */
  error: Ref<BusinessError | null>
  /** 加载状态 */
  loading: Ref<boolean>
  /** 是否为降级数据 */
  isFallback: Ref<boolean>
  /** 当前重试次数 */
  retryCount: Ref<number>
  /** 执行异步调用 */
  execute: () => Promise<T | null>
  /** 重置状态 */
  reset: () => void
}

// =====================================================
// Composable 实现
// =====================================================

/**
 * 安全异步调用 composable
 *
 * 自动包裹 try/catch + 错误翻译 + 降级策略
 * 所有 API 调用必须使用此 composable 包装
 *
 * @param fn - 原始异步调用函数
 * @param options - 配置选项
 * @returns 响应式状态（data/error/loading）+ 操作方法
 */
export function useSafeAsync<T>(
  fn: () => Promise<T>,
  options: UseSafeAsyncOptions<T>
): UseSafeAsyncReturn<T> {
  const {
    module,
    fallback,
    onError,
    onSuccess,
    silent = false,
    immediate = true,
    maxRetries = 3,
    retryDelay = 2000,
  } = options

  // =====================================================
  // 响应式状态
  // =====================================================
  const data: Ref<T | null> = ref(null)
  const error: Ref<BusinessError | null> = ref(null)
  const loading = ref(false)
  const isFallback = ref(false)
  const retryCount = ref(0)

  // =====================================================
  // 自动重试实现
  // =====================================================

  /**
   * 带自动重试的异步执行
   */
  async function executeWithRetry(): Promise<T> {
    let lastError: unknown

    for (let attempt = 1; attempt <= maxRetries; attempt++) {
      try {
        const result = await fn()
        return result
      } catch (e) {
        lastError = e
        retryCount.value = attempt

        // 翻译错误
        const businessError = translateError(e, module)

        // 如果错误不需要自动重试，直接抛出
        if (!businessError.autoRetry) {
          throw e
        }

        // 如果还有重试次数，等待后重试
        if (attempt < maxRetries) {
          await delay(retryDelay)
        }
      }
    }

    // 所有重试都失败
    throw lastError
  }

  /**
   * 执行异步调用（带错误处理）
   */
  async function execute(): Promise<T | null> {
    loading.value = true
    error.value = null
    isFallback.value = false

    try {
      // 执行带重试的异步调用
      const result = await executeWithRetry()

      // 成功——设置数据 + 通知降级管理器清除降级状态
      data.value = result
      gracefulFallback.clearFallback(module)
      onSuccess?.(result)

      return result
    } catch (e: unknown) {
      // 失败——翻译错误并应用降级策略
      const businessError = translateError(e, module)

      error.value = businessError

      // 应用降级策略
      if (fallback !== undefined) {
        // 有降级值 → 使用降级值
        data.value = fallback
        isFallback.value = true
        gracefulFallback.applyFallback(module, fallback)

        if (!silent) {
          gracefulFallback.showStaleDataWarning(module)
        }
      } else {
        // 无降级值 → 数据置空
        data.value = null
      }

      // 触发错误回调
      if (!silent) {
        onError?.(businessError)
      }

      // 结构化日志（仅开发模式）
      if (import.meta.env.DEV) {
        console.groupCollapsed(
          `[useSafeAsync] ${module} — ${businessError.code}`
        )
        console.log('Business:', businessError.message)
        console.log('Severity:', businessError.severity)
        console.log('Suggestion:', businessError.suggestion)
        console.log('Technical:', e)
        console.groupEnd()
      }

      return null
    } finally {
      loading.value = false
    }
  }

  /**
   * 重置所有状态
   */
  function reset(): void {
    data.value = null
    error.value = null
    loading.value = false
    isFallback.value = false
    retryCount.value = 0
  }

  // =====================================================
  // 立即执行（如果配置了 immediate: true）
  // =====================================================
  if (immediate) {
    execute()
  }

  return {
    data,
    error,
    loading,
    isFallback,
    retryCount,
    execute,
    reset,
  }
}

// =====================================================
// 工具函数
// =====================================================

/**
 * 延迟工具函数
 */
function delay(ms: number): Promise<void> {
  return new Promise((resolve) => setTimeout(resolve, ms))
}

// =====================================================
// 便捷工厂函数
// =====================================================

/**
 * 创建安全 API 调用（预设 module 和重试配置）
 *
 * @example
 * ```typescript
 * const safeProductApi = createSafeApi('product')
 * const { data, execute } = safeProductApi(() => api.getProducts(), { fallback: [] })
 * ```
 */
export function createSafeApi(module: string) {
  return function <T>(
    fn: () => Promise<T>,
    options?: Omit<UseSafeAsyncOptions<T>, 'module'>
  ): UseSafeAsyncReturn<T> {
    return useSafeAsync(fn, { ...options, module })
  }
}
