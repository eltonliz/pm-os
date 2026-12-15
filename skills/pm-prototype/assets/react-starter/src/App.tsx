import React, { useState } from 'react';
import { DemoControlBar, type SimUiState } from './components/DemoControlBar';
import { UseCaseBadge } from './components/UseCaseBadge';

const ROLES = [
  { id: 'admin', label: '管理员' },
  { id: 'operator', label: '操作员' },
];

export default function App() {
  const [role, setRole] = useState(ROLES[0].id);
  const [simState, setSimState] = useState<SimUiState>('normal');

  return (
    <div className="min-h-screen bg-slate-50">
      <DemoControlBar
        title="PM-OS 3.0 交互原型骨架"
        roles={ROLES}
        currentRole={role}
        onRoleChange={setRole}
        simState={simState}
        onSimStateChange={setSimState}
        onResetDemo={() => setSimState('normal')}
      />
      <main className="mx-auto max-w-5xl p-6">
        <div className="rounded-xl border border-slate-200 bg-white p-6 shadow-sm">
          <div className="flex items-center justify-between">
            <h1 className="text-lg font-semibold text-slate-900">原型工作区（按 SPEC 替换为业务页面）</h1>
            <UseCaseBadge
              ucId="UC-01"
              title="示例核心用例"
              summary="管理员执行核心业务操作并由 spec-guard 校验状态机合法性"
              rules={['在此绑定 spec-guard 状态机与业务规则']}
            />
          </div>
          {simState === 'loading' && <p className="mt-4 text-sm text-slate-500">加载中（Skeleton 模拟态）...</p>}
          {simState === 'empty' && <p className="mt-4 text-sm text-slate-500">暂无数据（Empty 空态）</p>}
          {simState === 'error' && <p className="mt-4 text-sm text-rose-600">接口请求失败（Error 异常态），请稍后重试</p>}
          {simState === 'normal' && (
            <div className="mt-4 flex items-center gap-3">
              <button
                type="button"
                data-uc-action="UC-01"
                className="rounded-lg bg-blue-600 px-4 py-2 text-sm font-medium text-white hover:bg-blue-700"
              >
                执行示例操作
              </button>
              <span className="text-xs text-slate-500">当前角色：{role}</span>
            </div>
          )}
        </div>
      </main>
    </div>
  );
}
