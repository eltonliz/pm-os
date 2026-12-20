import React, { createContext, useContext, useState } from 'react';

interface InspectionContextValue {
  enabled: boolean;
  toggle: () => void;
}

const InspectionContext = createContext<InspectionContextValue>({
  enabled: false,
  toggle: () => {},
});

function detectInitialInspectionState(defaultEnabled: boolean): boolean {
  if (defaultEnabled) return true;
  if (typeof window !== 'undefined') {
    const params = new URLSearchParams(window.location.search);
    return params.get('pm_qa') === '1';
  }
  return false;
}

/**
 * 顶部演示工具栏包裹组件：一键开启/关闭 PRD 用例验收模式（问号验收浮标）
 * 支持通过 URL 参数 ?pm_qa=1 自动开启，同时在关闭状态下保留轻量的 data-uc 隐藏锚点供 E2E 定位。
 */
export const UseCaseInspectionProvider: React.FC<{
  defaultEnabled?: boolean;
  children: React.ReactNode;
}> = ({ defaultEnabled = false, children }) => {
  const [enabled, setEnabled] = useState(() => detectInitialInspectionState(defaultEnabled));
  return (
    <InspectionContext.Provider value={{ enabled, toggle: () => setEnabled((v) => !v) }}>
      {children}
    </InspectionContext.Provider>
  );
};

export const useCaseInspection = () => useContext(InspectionContext);

export interface UseCaseBadgeProps {
  ucId: string;
  title: string;
  summary: string;
  rules?: string[];
  preconditions?: string[];
  onInspect?: (ucId: string) => void;
}

/**
 * 页面元素旁的问号验收浮标（带 data-uc 属性，供 PM 与研发 1:1 对照 PRD）
 */
export const UseCaseBadge: React.FC<UseCaseBadgeProps> = ({
  ucId,
  title,
  summary,
  rules = [],
  preconditions = [],
  onInspect,
}) => {
  const { enabled } = useCaseInspection();
  const [open, setOpen] = useState(false);

  if (!enabled) {
    return <span data-uc={ucId} data-uc-badge="hidden" hidden />;
  }

  return (
    <span className="relative inline-flex items-center ml-1.5" data-uc={ucId} data-uc-badge="visible">
      <button
        type="button"
        onClick={(e) => {
          e.stopPropagation();
          setOpen((v) => !v);
          onInspect?.(ucId);
        }}
        title={`${ucId}: ${title}`}
        className="inline-flex h-5 w-5 items-center justify-center rounded-full bg-blue-600 text-[11px] font-bold text-white shadow hover:bg-blue-700 focus:outline-none"
      >
        ?
      </button>
      {open && (
        <div
          onClick={(e) => e.stopPropagation()}
          className="absolute left-0 top-7 z-50 w-80 rounded-xl border border-slate-200 bg-white p-4 text-left text-xs text-slate-700 shadow-xl"
        >
          <div className="mb-2 flex items-center justify-between gap-2">
            <span className="rounded bg-blue-50 px-2 py-0.5 font-mono font-semibold text-blue-700">
              {ucId}
            </span>
            <button
              type="button"
              onClick={() => setOpen(false)}
              className="text-slate-400 hover:text-slate-600"
            >
              ✕
            </button>
          </div>
          <div className="mb-1.5 text-sm font-semibold text-slate-900">{title}</div>
          <p className="mb-2 leading-relaxed text-slate-600">{summary}</p>
          {preconditions.length > 0 && (
            <div className="mb-2">
              <div className="font-semibold text-slate-800">前置条件</div>
              <ul className="mt-1 list-disc pl-4 space-y-0.5">
                {preconditions.map((item, idx) => (
                  <li key={idx}>{item}</li>
                ))}
              </ul>
            </div>
          )}
          {rules.length > 0 && (
            <div>
              <div className="font-semibold text-slate-800">关键业务规则</div>
              <ul className="mt-1 list-disc pl-4 space-y-0.5">
                {rules.map((r, idx) => (
                  <li key={idx}>{r}</li>
                ))}
              </ul>
            </div>
          )}
        </div>
      )}
    </span>
  );
};
