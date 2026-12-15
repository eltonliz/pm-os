// =====================================================
// graceful-fallback.ts — 降级策略工具
// 版本：V1.0.0 | 2026-08-06
//
// 职责：
// 1. API 层降级 — 管理 Stale-While-Revalidate 缓存
// 2. 组件层降级 — 管理组件崩溃的降级占位
// 3. Store 层降级 — IndexedDB → localStorage 自动降级
// 4. Route 层降级 — 404 自动跳转
//
// 使用方式：
//   import { gracefulFallback } from '@/utils/graceful-fallback'
//   gracefulFallback.applyFallback('product', fallbackData)
// =====================================================

import { getCurrentScope, onScopeDispose, ref } from 'vue'

// =====================================================
// 类型定义
// =====================================================

/** 降级状态 */
interface FallbackState {
  /** 是否处于降级模式 */
  active: boolean
  /** 降级时间 */
  timestamp: string
  /** 降级原因 */
  reason?: string
}

/** 模块降级记录 */
interface ModuleFallbackRecord {
  /** 降级状态 */
  state: FallbackState
  /** 存储的降级数据 */
  data: unknown | null
}

// =====================================================
// 降级管理器实现
// =====================================================

class GracefulFallback {
  /** 降级状态 Map —— key: moduleName, value: FallbackState */
  private fallbackStates: Map<string, ModuleFallbackRecord> = new Map()

  /** 缓存存储 —— 基于 localStorage 的 Stale-While-Revalidate */
  private cachePrefix = '__graceful_cache__'

  // =====================================================
  // API 降级层
  // =====================================================

  /**
   * 应用降级值（当 API 调用失败时）
   * 将降级数据存储到内存 + localCache
   */
  applyFallback<T>(moduleName: string, fallbackData: T): void {
    const record: ModuleFallbackRecord = {
      state: {
        active: true,
        timestamp: new Date().toISOString(),
        reason: `API 调用失败，已切换到降级模式`,
      },
      data: fallbackData,
    }

    this.fallbackStates.set(moduleName, record)

    // 同时存储到 localCache
    this.setCacheData(moduleName, fallbackData)
  }

  /**
   * 获取降级缓存数据
   */
  getCachedData<T>(moduleName: string): T | null {
    // 优先从内存获取
    const record = this.fallbackStates.get(moduleName)
    if (record && record.data !== null) {
      return record.data as T
    }

    // 从 localCache 获取
    try {
      const raw = localStorage.getItem(`${this.cachePrefix}${moduleName}`)
      if (raw) {
        const parsed = JSON.parse(raw)
        // Stale-While-Revalidate: 检查缓存年龄
        const age = Date.now() - parsed.timestamp
        if (age < 5 * 60 * 1000) {
          // 5分钟内为新鲜
          return parsed.data as T
        }
      }
    } catch {
      // localStorage 不可用时静默失败
    }

    return null
  }

  /**
   * 显示「数据可能不是最新」提示
   * 渲染黄色提示条在页面顶部
   */
  showStaleDataWarning(moduleName: string): void {
    const existing = document.querySelectorAll('.stale-data-warning')
    existing.forEach((el) => {
      if ((el as HTMLElement).dataset.module === moduleName) {
        el.remove()
      }
    })

    const warningEl = document.createElement('div')
    warningEl.className = 'stale-data-warning'
    warningEl.dataset.module = moduleName
    warningEl.innerHTML = `
      <div class="stale-data-warning__content">
        <span class="stale-data-warning__icon">⚠️</span>
        <span class="stale-data-warning__text">
          数据可能不是最新的，点击
          <a href="javascript:void(0)" class="stale-data-warning__refresh" onclick="window.location.reload()">刷新</a>
          获取最新数据
        </span>
        <button class="stale-data-warning__dismiss" onclick="this.parentElement.parentElement.remove()">×</button>
      </div>
    `

    // 添加到页面顶部
    const app = document.getElementById('app')
    if (app) {
      app.insertBefore(warningEl, app.firstChild)
      // 5秒后自动消失
      setTimeout(() => warningEl.remove(), 5000)
    }
  }

  /**
   * 检查模块是否处于降级模式
   */
  isFallbackActive(moduleName: string): boolean {
    const record = this.fallbackStates.get(moduleName)
    return record?.state.active ?? false
  }

  /**
   * 清除降级状态（当 API 恢复时）
   */
  clearFallback(moduleName: string): void {
    this.fallbackStates.delete(moduleName)
    this.removeCacheData(moduleName)

    // 隐藏该模块的陈旧数据警告（如果有）
    const warnings = document.querySelectorAll('.stale-data-warning')
    warnings.forEach((el) => {
      if ((el as HTMLElement).dataset.module === moduleName) {
        el.remove()
      }
    })
  }

  /**
   * 获取所有降级模块列表（用于仪表盘展示）
   */
  getFallbackModules(): string[] {
    const modules: string[] = []
    this.fallbackStates.forEach((record, moduleName) => {
      if (record.state.active) {
        modules.push(moduleName)
      }
    })
    return modules
  }

  /**
   * 获取降级状态摘要（用于 PM 仪表盘）
   */
  getFallbackSummary(): string {
    const modules = this.getFallbackModules()
    if (modules.length === 0) {
      return '✅ 所有模块正常运行'
    }
    const list = modules.join('、')
    return `⚠️ ${modules.length} 个模块处于降级模式（${list}）——数据可能不是最新的`
  }

  // =====================================================
  // Store 降级层 —— IndexedDB → localStorage
  // =====================================================

  /**
   * 创建带降级的 Store（IndexedDB 失败时自动降级到 localStorage）
   */
  async getStoreWithFallback<T>(
    storeKey: string,
    fetchFromIndexedDB: () => Promise<T>,
    fallbackFetch: () => T
  ): Promise<{ data: T; source: 'indexeddb' | 'localstorage' | 'fallback' }> {
    try {
      // 尝试 IndexedDB
      const data = await fetchFromIndexedDB()
      return { data, source: 'indexeddb' }
    } catch {
      // IndexedDB 失败 → 降级到 localStorage
      try {
        const raw = localStorage.getItem(storeKey)
        if (raw) {
          return { data: JSON.parse(raw), source: 'localstorage' }
        }
      } catch {
        // localStorage 也失败 → 使用内置降级值
      }

      // 最终降级
      const data = fallbackFetch()
      return { data, source: 'fallback' }
    }
  }

  // =====================================================
  // Route 降级层 —— 404 自动跳转
  // =====================================================

  /**
   * 404 自动跳转逻辑
   */
  handleRouteNotFound(currentPath: string): {
    redirect: string
    message: string
  } {
    const routeMap: Array<{ prefix: string; redirect: string; label: string }> = [
      { prefix: '/product', redirect: '/products', label: '商品列表' },
      { prefix: '/order', redirect: '/orders', label: '订单列表' },
      { prefix: '/cart', redirect: '/cart', label: '购物车' },
      { prefix: '/aftersale', redirect: '/aftersales', label: '售后列表' },
      { prefix: '/payment', redirect: '/payments', label: '支付记录' },
      { prefix: '/settlement', redirect: '/settlements', label: '结算记录' },
    ]

    for (const entry of routeMap) {
      if (currentPath.startsWith(entry.prefix)) {
        return {
          redirect: entry.redirect,
          message: `页面不存在，已自动跳转到${entry.label}`,
        }
      }
    }

    // 兜底跳转到首页
    return {
      redirect: '/',
      message: '页面不存在，已自动跳转到首页',
    }
  }

  // =====================================================
  // API 降级智能决策
  // =====================================================

  /**
   * 智能降级决策：根据错误码决定是否降级以及如何降级
   */
  getDegradationStrategy(errorCode: string): {
    shouldDegrade: boolean
    strategy: 'cache' | 'empty_state' | 'none'
    message: string
  } {
    // 网络错误 → 使用缓存降级
    if (errorCode.includes('-NET-')) {
      return {
        shouldDegrade: true,
        strategy: 'cache',
        message: '网络异常，显示缓存数据',
      }
    }

    // 数据加载不完整 → 使用空状态降级
    if (errorCode.includes('-DATA-002')) {
      return {
        shouldDegrade: true,
        strategy: 'empty_state',
        message: '暂无数据，显示空状态引导',
      }
    }

    // 认证错误 → 不需要数据降级（引导重新登录）
    if (errorCode.includes('-AUTH-')) {
      return {
        shouldDegrade: false,
        strategy: 'none',
        message: '需要重新登录',
      }
    }

    // 默认 → 不降级
    return {
      shouldDegrade: false,
      strategy: 'none',
      message: '需要人工介入',
    }
  }

  // =====================================================
  // 内部工具方法
  // =====================================================

  private setCacheData(moduleName: string, data: unknown): void {
    try {
      localStorage.setItem(
        `${this.cachePrefix}${moduleName}`,
        JSON.stringify({
          data,
          timestamp: Date.now(),
        })
      )
    } catch {
      // localStorage 不可用时静默失败
    }
  }

  private removeCacheData(moduleName: string): void {
    try {
      localStorage.removeItem(`${this.cachePrefix}${moduleName}`)
    } catch {
      // 静默失败
    }
  }
}

// =====================================================
// 单例导出
// =====================================================

/** 全局降级管理器单例 */
export const gracefulFallback = new GracefulFallback()

// =====================================================
// Vue Composable 封装（响应式接入）
// =====================================================

/**
 * 降级状态响应式封装
 * 用于在 Vue 组件中响应式监听降级状态变化
 */
export function useFallbackStatus(moduleName: string) {
  const isActive = ref(gracefulFallback.isFallbackActive(moduleName))

  // 定期检查降级状态（在响应式作用域销毁时自动清理定时器）
  const checkInterval = setInterval(() => {
    isActive.value = gracefulFallback.isFallbackActive(moduleName)
  }, 1000)

  const cleanup = () => clearInterval(checkInterval)
  if (getCurrentScope()) {
    onScopeDispose(cleanup)
  }

  return {
    isActive,
    cleanup,
  }
}

// =====================================================
// 全局样式注入（一次性）
// =====================================================

if (typeof document !== 'undefined') {
  const styleId = '__graceful_fallback_styles__'
  if (!document.getElementById(styleId)) {
    const style = document.createElement('style')
    style.id = styleId
    style.textContent = `
      .stale-data-warning {
        position: sticky;
        top: 0;
        left: 0;
        right: 0;
        z-index: 9999;
        background: #fefce8;
        border-bottom: 1px solid #facc15;
        padding: 0.5rem 1rem;
      }

      .stale-data-warning__content {
        display: flex;
        align-items: center;
        justify-content: center;
        gap: 0.5rem;
        font-size: 0.8125rem;
        color: #854d0e;
        max-width: 1200px;
        margin: 0 auto;
      }

      .stale-data-warning__icon {
        font-size: 1rem;
      }

      .stale-data-warning__text {
        flex: 1;
        text-align: center;
      }

      .stale-data-warning__refresh {
        color: #b45309;
        text-decoration: underline;
        cursor: pointer;
      }

      .stale-data-warning__dismiss {
        background: none;
        border: none;
        font-size: 1.25rem;
        cursor: pointer;
        color: #a16207;
        padding: 0 0.25rem;
        line-height: 1;
      }

      .stale-data-warning__dismiss:hover {
        color: #713f12;
      }
    `
    document.head.appendChild(style)
  }
}
