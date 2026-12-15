import React from 'react';
import { useCaseInspection } from './UseCaseBadge';

export type SimUiState = 'normal' | 'loading' | 'empty' | 'error';

export interface RoleOption {
  id: string;
  label: string;
}

interface DemoControlBarProps {
  title: string;
  roles: RoleOption[];
  currentRole: string;
  onRoleChange: (roleId: string) => void;
  simState: SimUiState;
  onSimStateChange: (state: SimUiState) => void;
  onResetDemo: () => void;
}

/**
 * PM-OS 3.0 顶部原型演示控制栏：多角色切换 + 四态模拟器 + 一键重置 + PRD 验收模式开关
 */
export const DemoControlBar: React.FC<DemoControlBarProps> = ({
  title,
  roles,
  currentRole,
  onRoleChange,
  simState,
  onSimStateChange,
  onResetDemo,
}) => {
  const { enabled, toggle } = useCaseInspection();

  return (
    <header className="sticky top-0 z-40 border-b border-slate-200 bg-slate-900 px-4 py-2.5 text-xs text-slate-100 shadow-sm">
      <div className="mx-auto flex max-w-7xl flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-2 font-semibold">
          <span className="rounded bg-blue-600 px-2 py-0.5 text-[11px]">PM-OS 原型</span>
          <span>{title}</span>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <label className="flex items-center gap-1.5">
            <span className="text-slate-400">当前角色:</span>
            <select
              value={currentRole}
              onChange={(e) => onRoleChange(e.target.value)}
              className="rounded border border-slate-700 bg-slate-800 px-2 py-1 text-slate-100"
            >
              {roles.map((r) => (
                <option key={r.id} value={r.id}>
                  {r.label}
                </option>
              ))}
            </select>
          </label>

          <label className="flex items-center gap-1.5">
            <span className="text-slate-400">四态模拟:</span>
            <select
              value={simState}
              onChange={(e) => onSimStateChange(e.target.value as SimUiState)}
              className="rounded border border-slate-700 bg-slate-800 px-2 py-1 text-slate-100"
            >
              <option value="normal">正常态</option>
              <option value="loading">Loading 骨架屏</option>
              <option value="empty">空态 (Empty)</option>
              <option value="error">接口错误态</option>
            </select>
          </label>

          <button
            type="button"
            onClick={toggle}
            className={`rounded px-2.5 py-1 font-medium transition ${
              enabled
                ? 'bg-blue-600 text-white'
                : 'border border-slate-700 bg-slate-800 text-slate-300 hover:bg-slate-700'
            }`}
          >
            {enabled ? '✅ 验收卡: 开' : 'PRD 验收模式'}
          </button>

          <button
            type="button"
            onClick={onResetDemo}
            className="rounded border border-amber-500/40 bg-amber-500/10 px-2.5 py-1 font-medium text-amber-300 hover:bg-amber-500/20"
          >
            重置演示数据
          </button>
        </div>
      </div>
    </header>
  );
};
