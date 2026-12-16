import React from 'react';

export interface PaginationBarProps {
  total: number;
  page: number;
  pageSize: number;
  onPageChange: (nextPage: number) => void;
  onPageSizeChange?: (nextSize: number) => void;
  pageSizeOptions?: number[];
}

/**
 * 企业级标准数据表格分页栏：总条数 + 每页条数切换 + 上一页/页码/下一页。
 */
export const PaginationBar: React.FC<PaginationBarProps> = ({
  total,
  page,
  pageSize,
  onPageChange,
  onPageSizeChange,
  pageSizeOptions = [10, 20, 50],
}) => {
  const totalPages = Math.max(1, Math.ceil(total / Math.max(1, pageSize)));
  const safePage = Math.min(Math.max(1, page), totalPages);

  return (
    <div className="px-4 py-3 border-t border-slate-100 bg-white flex flex-wrap items-center justify-between gap-3 text-xs text-slate-600 rounded-b-xl">
      <div className="flex items-center gap-3">
        <span>
          共 <strong className="text-slate-900">{total}</strong> 条记录
        </span>
        {onPageSizeChange && (
          <select
            aria-label="每页条数"
            value={pageSize}
            onChange={(e) => onPageSizeChange(Number(e.target.value))}
            className="h-7 px-2 rounded-md border border-slate-200 bg-white text-xs text-slate-700 focus:border-blue-500 focus:outline-none"
          >
            {pageSizeOptions.map((sz) => (
              <option key={sz} value={sz}>
                {sz} 条 / 页
              </option>
            ))}
          </select>
        )}
      </div>

      <div className="flex items-center gap-1.5">
        <button
          type="button"
          disabled={safePage <= 1}
          onClick={() => onPageChange(safePage - 1)}
          className="h-7 px-2.5 rounded-md border border-slate-200 bg-white hover:bg-slate-50 disabled:opacity-40 disabled:cursor-not-allowed text-slate-700"
        >
          上一页
        </button>
        <span className="px-2.5 text-slate-700 font-medium">
          第 {safePage} / {totalPages} 页
        </span>
        <button
          type="button"
          disabled={safePage >= totalPages}
          onClick={() => onPageChange(safePage + 1)}
          className="h-7 px-2.5 rounded-md border border-slate-200 bg-white hover:bg-slate-50 disabled:opacity-40 disabled:cursor-not-allowed text-slate-700"
        >
          下一页
        </button>
      </div>
    </div>
  );
};
