// =====================================================
// error-translator.ts — 错误翻译工具
// 版本：V1.0.0 | 2026-08-06
//
// 职责：
// 1. 将技术错误（TypeError/NetworkError等）翻译为业务语言
// 2. 生成标准错误码 ERR-{MODULE}-{TYPE}-{CODE}
// 3. 维护技术模式 → 业务消息的映射表
// 4. 未知错误兜底通用翻译
// =====================================================

// =====================================================
// 类型定义
// =====================================================

/** 错误严重级别 */
export type ErrorSeverity = 'blocker' | 'error' | 'warning' | 'info'

/** 业务错误对象——永远展示给用户看的东西 */
export interface BusinessError {
  /** 标准错误码，如 ERR-PRODUCT-NET-001 */
  code: string
  /** 业务语言错误描述 */
  message: string
  /** 严重级别 */
  severity: ErrorSeverity
  /** 业务模块名 */
  module: string
  /** 恢复建议 */
  suggestion: string
  /** 是否自动重试 */
  autoRetry: boolean
  /** 是否有缓存降级 */
  hasCacheFallback: boolean
  /** 是否需要自动操作（如跳转到登录页） */
  autoAction?: string
  /** 时间戳 */
  timestamp: string
  /** 原始技术错误（仅开发模式可用） */
  technical?: unknown
}

/** 翻译表条目 */
interface TranslationEntry {
  /** 匹配技术错误的正则模式 */
  technicalPattern: RegExp
  /** 错误码模板 */
  errorCode: string
  /** 业务消息 */
  businessMessage: string
  /** 严重级别 */
  severity: ErrorSeverity
  /** 恢复建议 */
  suggestion: string
  /** 是否自动重试 */
  autoRetry: boolean
  /** 是否有缓存降级 */
  hasCacheFallback: boolean
  /** 自动操作 */
  autoAction?: string
}

// =====================================================
// 翻译表——技术模式 → 业务语言
// =====================================================

const translationTable: TranslationEntry[] = [
  // --- 网络类错误 ---
  {
    technicalPattern: /NetworkError|Failed to fetch|ECONNREFUSED|ERR_CONNECTION_REFUSED/i,
    errorCode: 'ERR-{MODULE}-NET-001',
    businessMessage: '网络连接异常，请检查网络后重试',
    severity: 'error',
    suggestion: '请检查网络连接或服务是否启动（后端地址：http://localhost:3000）',
    autoRetry: true,
    hasCacheFallback: true,
  },
  {
    technicalPattern: /timeout|TIMED_OUT|\b408\b|\b504\b/i,
    errorCode: 'ERR-{MODULE}-NET-002',
    businessMessage: '请求超时，系统正在努力响应，请稍后重试',
    severity: 'error',
    suggestion: '系统处理时间较长，请稍后重试',
    autoRetry: true,
    hasCacheFallback: false,
  },
  {
    technicalPattern: /\b404\b(?:\s*Not Found)?/i,
    errorCode: 'ERR-{MODULE}-NET-003',
    businessMessage: '您访问的页面或数据不存在，已自动返回上一页',
    severity: 'info',
    suggestion: '该内容可能已被删除或移动',
    autoRetry: false,
    hasCacheFallback: false,
    autoAction: 'redirect',
  },
  {
    technicalPattern: /\b(?:500|502|503)\b(?:\s*(?:Internal Server|Bad Gateway|Service Unavailable))?/i,
    errorCode: 'ERR-{MODULE}-NET-004',
    businessMessage: '系统繁忙，请稍后重试',
    severity: 'error',
    suggestion: '后端服务器暂时无法响应，请稍后重试',
    autoRetry: true,
    hasCacheFallback: false,
  },

  // --- 渲染类错误 ---
  {
    technicalPattern: /TypeError: Cannot read propert(?:y|ies) of undefined/i,
    errorCode: 'ERR-{MODULE}-RENDER-001',
    businessMessage: '数据加载不完整，请刷新页面重试',
    severity: 'warning',
    suggestion: '部分数据尚未准备就绪，刷新页面后数据会更完整',
    autoRetry: true,
    hasCacheFallback: true,
  },
  {
    technicalPattern: /TypeError: Cannot read propert(?:y|ies) of null/i,
    errorCode: 'ERR-{MODULE}-RENDER-002',
    businessMessage: '页面数据异常，系统将尝试自动恢复',
    severity: 'warning',
    suggestion: '页面显示的数据可能存在异常，系统正在尝试修复',
    autoRetry: true,
    hasCacheFallback: true,
  },
  {
    technicalPattern: /ReferenceError:.*is not defined/i,
    errorCode: 'ERR-{MODULE}-RENDER-003',
    businessMessage: '页面功能暂时不可用，请刷新后重试',
    severity: 'warning',
    suggestion: '页面加载过程中出现了问题，刷新页面可解决',
    autoRetry: false,
    hasCacheFallback: false,
  },

  // --- 数据类错误 ---
  {
    technicalPattern: /Invalid|ValidationError|\b422\b/i,
    errorCode: 'ERR-{MODULE}-DATA-001',
    businessMessage: '输入信息格式不正确，请检查后重试',
    severity: 'info',
    suggestion: '请检查输入内容是否符合要求',
    autoRetry: false,
    hasCacheFallback: false,
  },
  {
    technicalPattern: /empty (response|array)|no data found/i,
    errorCode: 'ERR-{MODULE}-DATA-002',
    businessMessage: '暂无数据，系统正在准备中',
    severity: 'info',
    suggestion: '数据尚在准备中，请稍后刷新查看',
    autoRetry: false,
    hasCacheFallback: false,
  },

  // --- 认证类错误 ---
  {
    technicalPattern: /\b401\b(?:\s*Unauthorized)?|token.*expired|jwt.*expired/i,
    errorCode: 'ERR-{MODULE}-AUTH-001',
    businessMessage: '登录已过期，请重新登录',
    severity: 'error',
    suggestion: '登录有效期已过，需要重新登录才能继续使用',
    autoRetry: false,
    hasCacheFallback: false,
    autoAction: 'redirect_to_login',
  },
  {
    technicalPattern: /\b403\b(?:\s*Forbidden)?|permission denied/i,
    errorCode: 'ERR-{MODULE}-AUTH-002',
    businessMessage: '您没有权限访问此功能',
    severity: 'info',
    suggestion: '该功能需要特定权限，请联系管理员',
    autoRetry: false,
    hasCacheFallback: false,
  },

  // --- 存储类错误 ---
  {
    technicalPattern: /IndexedDB|localStorage.*full|QuotaExceeded|storage.*error/i,
    errorCode: 'ERR-{MODULE}-STORE-001',
    businessMessage: '本地存储空间不足或不可用，部分数据可能丢失',
    severity: 'warning',
    suggestion: '浏览器存储空间不足，建议清理缓存后重试',
    autoRetry: false,
    hasCacheFallback: false,
  },
]

// =====================================================
// 翻译引擎
// =====================================================

/**
 * 将原始错误翻译为业务语言
 *
 * @param err - 原始错误对象
 * @param moduleName - 业务模块名，如 'product', 'order'
 * @returns BusinessError - 业务语言错误对象
 *
 * @example
 * ```typescript
 * try {
 *   await fetch('/api/products')
 * } catch (e) {
 *   const bizError = translateError(e, 'product')
 *   // bizError.message === '网络连接异常，请检查网络后重试'
 *   // bizError.code === 'ERR-PRODUCT-NET-001'
 * }
 * ```
 */
export function translateError(
  err: unknown,
  moduleName: string
): BusinessError {
  // 提取错误文本（支持 Error 对象、字符串、原生错误事件等）
  const errorText = extractErrorText(err)

  // 查找匹配的翻译条目
  const matchedEntry = translationTable.find((entry) =>
    entry.technicalPattern.test(errorText)
  )

  if (matchedEntry) {
    return buildBusinessError(matchedEntry, moduleName, err)
  }

  // 兜底：未知错误的通用翻译
  return buildFallbackError(moduleName, err)
}

/**
 * 提取错误文本（兼容多种错误类型）
 */
function extractErrorText(err: unknown): string {
  if (err instanceof Error) {
    return `${err.name}: ${err.message}`
  }
  if (typeof err === 'string') {
    return err
  }
  if (err && typeof err === 'object') {
    // 处理 fetch Response 对象
    const response = err as Record<string, unknown>
    return `${response.status || ''} ${response.statusText || ''} ${
      response.url || ''
    }`.trim()
  }
  return String(err)
}

/**
 * 基于匹配条目构建业务错误对象
 */
function buildBusinessError(
  entry: TranslationEntry,
  moduleName: string,
  originalError: unknown
): BusinessError {
  const code = entry.errorCode.replace('{MODULE}', moduleName.toUpperCase())

  return {
    code,
    message: entry.businessMessage,
    severity: entry.severity,
    module: moduleName,
    suggestion: entry.suggestion,
    autoRetry: entry.autoRetry,
    hasCacheFallback: entry.hasCacheFallback,
    autoAction: entry.autoAction,
    timestamp: new Date().toISOString(),
    technical: import.meta.env.DEV ? originalError : undefined,
  }
}

/**
 * 兜底：未知错误的通用翻译
 */
function buildFallbackError(
  moduleName: string,
  originalError: unknown
): BusinessError {
  return {
    code: `ERR-${moduleName.toUpperCase()}-UNKNOWN-000`,
    message: '出了一点小问题，请刷新页面重试',
    severity: 'error',
    module: moduleName,
    suggestion: '如果问题持续出现，请联系技术团队',
    autoRetry: true,
    hasCacheFallback: false,
    timestamp: new Date().toISOString(),
    technical: import.meta.env.DEV ? originalError : undefined,
  }
}

// =====================================================
// 工具函数
// =====================================================

/**
 * 判断是否为业务错误对象
 */
export function isBusinessError(err: unknown): err is BusinessError {
  return (
    typeof err === 'object' &&
    err !== null &&
    'code' in err &&
    typeof (err as BusinessError).code === 'string' &&
    (err as BusinessError).code.startsWith('ERR-')
  )
}

/**
 * 获取错误码对应的用户友好描述（只取严重级别和消息）
 */
export function getErrorSummary(err: BusinessError): string {
  const severityIcons: Record<ErrorSeverity, string> = {
    blocker: '🔴',
    error: '🟠',
    warning: '🟡',
    info: 'ℹ️',
  }
  return `${severityIcons[err.severity]} ${err.message}`
}

/**
 * 检查是否应该自动重试
 */
export function shouldAutoRetry(err: BusinessError): boolean {
  return err.autoRetry
}

/**
 * 检查是否应该使用缓存降级
 */
export function shouldUseCacheFallback(err: BusinessError): boolean {
  return err.hasCacheFallback
}

/**
 * 注册自定义翻译条目（扩展翻译表）
 */
export function registerTranslation(entry: Omit<TranslationEntry, 'technicalPattern'> & { pattern: string }): void {
  translationTable.push({
    ...entry,
    technicalPattern: new RegExp(entry.pattern, 'i'),
  })
}
