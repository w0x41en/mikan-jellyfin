import type { ReactNode } from 'react';

interface DataStateProps {
  loading?: boolean;
  error?: string;
  empty?: boolean;
  emptyTitle?: string;
  emptyMessage?: string;
  onRetry?: () => void;
  children: ReactNode;
}

export function DataState({
  loading,
  error,
  empty,
  emptyTitle = '暂无记录',
  emptyMessage = '当前还没有可显示的数据。',
  onRetry,
  children,
}: DataStateProps) {
  if (loading) {
    return (
      <div className="state-box" role="status">
        <span className="spinner" />
        <div>
          <strong>加载中</strong>
          <p>正在获取最新数据。</p>
        </div>
      </div>
    );
  }

  if (error) {
    return (
      <div className="state-box state-box--error" role="alert">
        <strong>加载失败</strong>
        <p>{error}</p>
        {onRetry ? (
          <button className="secondary-button" type="button" onClick={onRetry}>
            重试
          </button>
        ) : null}
      </div>
    );
  }

  if (empty) {
    return (
      <div className="state-box">
        <strong>{emptyTitle}</strong>
        <p>{emptyMessage}</p>
      </div>
    );
  }

  return <>{children}</>;
}
