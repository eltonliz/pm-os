import React from 'react';

interface State {
  hasError: boolean;
  message: string;
}

/**
 * 原型全局防白屏边界：将技术异常翻译为业务友好提示，支持一键重试或重置演示数据
 */
export class ErrorBoundary extends React.Component<
  { children: React.ReactNode; onResetDemo?: () => void },
  State
> {
  state: State = { hasError: false, message: '' };

  static getDerivedStateFromError(error: Error): State {
    return {
      hasError: true,
      message: error?.message || '页面遇到临时状态异常',
    };
  }

  componentDidCatch(error: Error) {
    console.error('[PM-OS Prototype ErrorBoundary]', error);
  }

  handleRetry = () => {
    this.setState({ hasError: false, message: '' });
  };

  render() {
    if (!this.state.hasError) return this.props.children;
    return (
      <div className="flex min-h-[280px] flex-col items-center justify-center rounded-xl border border-amber-200 bg-amber-50/60 p-8 text-center">
        <div className="mb-2 text-base font-semibold text-slate-900">
          当前页面加载出现异常，已自动保护演示数据
        </div>
        {this.state.message && (
          <p className="mb-2 max-w-md text-xs text-amber-800">{this.state.message}</p>
        )}
        <p className="mb-5 max-w-md text-sm text-slate-600">
          请点击下方按钮重试；若演示数据状态异常，也可一键恢复初始种子数据。
        </p>
        <div className="flex items-center gap-3">
          <button
            type="button"
            onClick={this.handleRetry}
            className="rounded-lg bg-blue-600 px-4 py-2 text-sm font-medium text-white hover:bg-blue-700"
          >
            重新加载
          </button>
          {this.props.onResetDemo && (
            <button
              type="button"
              onClick={() => {
                this.props.onResetDemo?.();
                this.handleRetry();
              }}
              className="rounded-lg border border-slate-300 bg-white px-4 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50"
            >
              重置演示数据
            </button>
          )}
        </div>
      </div>
    );
  }
}
