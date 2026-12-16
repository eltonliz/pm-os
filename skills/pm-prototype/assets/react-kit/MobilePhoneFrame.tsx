import React from 'react';

export interface MobileTabItem {
  id: string;
  label: string;
  badge?: number;
}

export interface MobilePhoneFrameProps {
  appTitle: string;
  userLabel?: string;
  tabs: MobileTabItem[];
  activeTabId: string;
  onTabChange: (id: string) => void;
  children: React.ReactNode;
}

/**
 * 移动端 H5 / 小程序真机仿真壳（居中 390px 手机画布 + 顶部栏 + 底部 Tab 导航）。
 */
export const MobilePhoneFrame: React.FC<MobilePhoneFrameProps> = ({
  appTitle,
  userLabel,
  tabs,
  activeTabId,
  onTabChange,
  children,
}) => {
  return (
    <div className="w-full py-4 flex justify-center">
      <div className="w-[390px] max-w-full h-[760px] rounded-[34px] border-[8px] border-slate-900 bg-slate-50 shadow-xl flex flex-col overflow-hidden">
        <div className="h-12 px-4 bg-white border-b border-slate-200 flex items-center justify-between shrink-0">
          <span className="font-semibold text-sm text-slate-900 truncate">{appTitle}</span>
          {userLabel && <span className="text-[11px] text-slate-500 truncate">{userLabel}</span>}
        </div>
        <div className="flex-1 overflow-y-auto p-3 space-y-3 min-h-0">{children}</div>
        <nav className="h-14 bg-white border-t border-slate-200 grid shrink-0" style={{ gridTemplateColumns: `repeat(${Math.max(1, tabs.length)}, minmax(0, 1fr))` }}>
          {tabs.map((t) => {
            const active = t.id === activeTabId;
            return (
              <button
                key={t.id}
                type="button"
                data-nav-id={t.id}
                onClick={() => onTabChange(t.id)}
                className={`relative flex flex-col items-center justify-center text-[11px] transition ${
                  active ? 'text-blue-600 font-semibold' : 'text-slate-500 hover:text-slate-800'
                }`}
              >
                <span>{t.label}</span>
                {typeof t.badge === 'number' && t.badge > 0 && (
                  <span className="absolute top-1.5 right-3 min-w-[16px] h-4 px-1 rounded-full bg-rose-500 text-white text-[10px] leading-4 text-center">
                    {t.badge > 99 ? '99+' : t.badge}
                  </span>
                )}
              </button>
            );
          })}
        </nav>
      </div>
    </div>
  );
};
