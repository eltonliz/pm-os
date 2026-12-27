import React, { useState } from 'react';

export interface BlueprintDiagramItem {
  id: string;
  label: string;
  desc: string;
  svg: string;
  relatedPageId?: string;
  relatedPageLabel?: string;
}

export interface BlueprintGalleryPageProps {
  title?: string;
  subtitle?: string;
  diagrams: BlueprintDiagramItem[];
  onNavigate?: (pageId: string) => void;
}

/**
 * 原型内置「全链路业务视图中心」：
 * 动态渲染业务闭环、功能树、泳道流程图、交互时序图、系统架构图、实体关系图与状态机流转图，
 * 支持缩放与跳转对应业务页。
 */
function decodeHtmlEntities(val: string): string {
  return val
    .replace(/&#x([0-9a-f]+);?/gi, (_, hex) => String.fromCharCode(parseInt(hex, 16)))
    .replace(/&#([0-9]+);?/g, (_, dec) => String.fromCharCode(parseInt(dec, 10)))
    .replace(/&colon;/gi, ':');
}

function sanitizeSvg(raw: string): string {
  return String(raw || '')
    .replace(/<script\b[\s\S]*?<\/script>/gi, '')
    .replace(/<foreignObject\b[\s\S]*?<\/foreignObject>/gi, '')
    .replace(/<(?:iframe|object|embed)\b[\s\S]*?(?:<\/(?:iframe|object|embed)>|\/?>)/gi, '')
    .replace(/<\/?(?:animate|set)\b[^>]*>/gi, '')
    .replace(/<style\b[^>]*>([\s\S]*?)<\/style>/gi, (_m, css) =>
      `<style>${String(css || '').replace(/@import[^;]*;?/gi, '').replace(/url\s*\([^)]*\)/gi, 'none')}</style>`,
    )
    .replace(/\s+on[a-z]+\s*=\s*(?:"[^"]*"|'[^']*'|[^\s>]+)/gi, '')
    .replace(/\b(href|xlink:href)\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s>]+))/gi, (match, attr, dq, sq, uq) => {
      const val = decodeHtmlEntities(String(dq ?? sq ?? uq ?? '')).replace(/[\u0000-\u0020]+/g, '').toLowerCase();
      if (/^(?:javascript:|vbscript:|data:text\/html|data:image\/svg\+xml)/.test(val)) {
        return `${attr}=""`;
      }
      return match;
    });
}

export const BlueprintGalleryPage: React.FC<BlueprintGalleryPageProps> = ({
  title = '全链路业务视图中心',
  subtitle,
  diagrams,
  onNavigate,
}) => {
  const [activeIdx, setActiveIdx] = useState(0);
  const [zoom, setZoom] = useState(100);

  const cur = diagrams[activeIdx] || diagrams[0];
  const resolvedSubtitle = subtitle || `可视化浏览共 ${diagrams.length} 张核心业务与架构图，支持缩放与联动跳转`;

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h1 className="text-lg font-bold text-slate-900">{title}</h1>
          <p className="text-xs text-slate-500 mt-0.5">{resolvedSubtitle}</p>
        </div>
        <div className="flex items-center gap-1.5 bg-white border border-slate-200 rounded-lg px-2 py-1 text-xs">
          <button
            type="button"
            onClick={() => setZoom((z) => Math.max(60, z - 15))}
            className="px-2 py-0.5 rounded hover:bg-slate-100 text-slate-700"
          >
            缩小
          </button>
          <span className="text-slate-600 font-medium w-11 text-center">{zoom}%</span>
          <button
            type="button"
            onClick={() => setZoom((z) => Math.min(180, z + 15))}
            className="px-2 py-0.5 rounded hover:bg-slate-100 text-slate-700"
          >
            放大
          </button>
          <button
            type="button"
            onClick={() => setZoom(100)}
            className="px-2 py-0.5 rounded hover:bg-slate-100 text-blue-700"
          >
            重置
          </button>
        </div>
      </div>

      <div className="bg-white border border-slate-200/90 rounded-xl shadow-[0_1px_2px_rgba(15,23,42,0.03)] overflow-hidden">
        <div className="px-4 pt-3 border-b border-slate-200 flex flex-wrap items-center gap-1.5 bg-slate-50/70">
          {diagrams.map((d, idx) => (
            <button
              key={d.id}
              type="button"
              onClick={() => setActiveIdx(idx)}
              className={`px-3 py-2 text-xs rounded-t-lg border-b-2 transition whitespace-nowrap ${
                idx === activeIdx
                  ? 'border-blue-600 text-blue-700 font-semibold bg-white'
                  : 'border-transparent text-slate-600 hover:text-slate-900'
              }`}
            >
              {d.label}
            </button>
          ))}
        </div>

        {cur ? (
          <div className="p-4 space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-slate-600">
              <span>{cur.desc}</span>
              {cur.relatedPageId && onNavigate && (
                <button
                  type="button"
                  onClick={() => onNavigate(cur.relatedPageId!)}
                  className="px-3 py-1 rounded-lg bg-blue-50 text-blue-700 hover:bg-blue-100 font-medium"
                >
                  前往「{cur.relatedPageLabel || '对应业务页'}」→
                </button>
              )}
            </div>
            <div className="overflow-auto rounded-xl border border-slate-200 bg-slate-50/50 p-4 min-h-[360px]">
              <div
                style={{ width: `${zoom}%`, minWidth: '100%' }}
                className="transition-all duration-150"
                dangerouslySetInnerHTML={{ __html: sanitizeSvg(cur.svg) }}
              />
            </div>
          </div>
        ) : (
          <div className="p-10 text-center text-xs text-slate-400">暂无可视化视图</div>
        )}
      </div>
    </div>
  );
};
