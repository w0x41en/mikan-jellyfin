import { RefreshCw, Search } from 'lucide-react';
import { useMemo, useState } from 'react';
import { api } from '../api/client';
import type { LogEvent, LogLevel } from '../api/types';
import { DataState } from '../components/DataState';
import { PageHeader } from '../components/PageHeader';
import { StatusPill } from '../components/StatusPill';
import { useAsyncData } from '../hooks/useAsyncData';
import { formatDateTime, formatRelative } from '../utils/format';
import { logLevelLabel, sourceLabel } from '../utils/labels';

const levels: Array<'all' | LogLevel> = ['all', 'info', 'warning', 'error'];

function levelLabel(level: (typeof levels)[number]) {
  return level === 'all' ? '全部' : logLevelLabel(level);
}

function levelTone(level: LogLevel) {
  if (level === 'error') {
    return 'bad';
  }
  if (level === 'warning') {
    return 'warn';
  }
  return 'info';
}

export function LogsPage() {
  const [query, setQuery] = useState('');
  const [level, setLevel] = useState<(typeof levels)[number]>('all');
  const logs = useAsyncData<LogEvent[]>({
    load: api.getLogEvents,
    initial: [],
  });

  const visible = useMemo(() => {
    const normalizedQuery = query.trim().toLowerCase();
    return logs.data.filter((event) => {
      const levelMatches = level === 'all' || event.level === level;
      const queryMatches = `${event.source} ${event.message} ${event.context ?? ''}`.toLowerCase().includes(normalizedQuery);
      return levelMatches && queryMatches;
    });
  }, [level, logs.data, query]);

  return (
    <section className="page-stack">
      <PageHeader
        eyebrow="审计"
        title="日志"
        actions={
          <button className="secondary-button" type="button" onClick={() => void logs.refresh()}>
            <RefreshCw size={16} />
            刷新
          </button>
        }
      />

      <div className="toolbar">
        <label className="search-field">
          <Search size={17} />
          <input value={query} onChange={(event) => setQuery(event.target.value)} placeholder="筛选事件" />
        </label>
        <div className="segmented" aria-label="日志级别筛选">
          {levels.map((item) => (
            <button className={level === item ? 'is-active' : ''} type="button" key={item} onClick={() => setLevel(item)}>
              {levelLabel(item)}
            </button>
          ))}
        </div>
      </div>

      <DataState
        loading={logs.loading}
        error={logs.error}
        empty={visible.length === 0}
        emptyTitle="没有匹配事件"
        emptyMessage="调整日志级别或搜索关键词。"
        onRetry={() => void logs.refresh()}
      >
        <section className="panel">
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>级别</th>
                  <th>来源</th>
                  <th>消息</th>
                  <th>上下文</th>
                  <th>时间</th>
                </tr>
              </thead>
              <tbody>
                {visible.map((event) => (
                  <tr key={event.id}>
                    <td>
                      <StatusPill tone={levelTone(event.level)}>{logLevelLabel(event.level)}</StatusPill>
                    </td>
                    <td>
                      <strong>{sourceLabel(event.source)}</strong>
                    </td>
                    <td className="wide-cell">{event.message}</td>
                    <td className="path-cell">{event.context ?? '-'}</td>
                    <td>
                      <strong>{formatRelative(event.occurredAt)}</strong>
                      <small>{formatDateTime(event.occurredAt)}</small>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      </DataState>
    </section>
  );
}
