import { Activity, AlertTriangle, DatabaseZap, Download, HardDrive, Library, RefreshCw } from 'lucide-react';
import { api } from '../api/client';
import type { DashboardSummary, QueueItem, ServiceHealth } from '../api/types';
import { DataState } from '../components/DataState';
import { PageHeader } from '../components/PageHeader';
import { StatusPill } from '../components/StatusPill';
import { useAsyncData } from '../hooks/useAsyncData';
import { formatDateTime, formatRelative } from '../utils/format';
import { logLevelLabel, queueStatusLabel, serviceStatusLabel, sourceLabel } from '../utils/labels';

function serviceTone(status: ServiceHealth['status']) {
  if (status === 'online') {
    return 'good';
  }
  if (status === 'degraded') {
    return 'warn';
  }
  return 'bad';
}

function queueTone(status: QueueItem['status']) {
  if (status === 'failed') {
    return 'bad';
  }
  if (status === 'importing') {
    return 'info';
  }
  if (status === 'queued') {
    return 'neutral';
  }
  return 'good';
}

const emptySummary: DashboardSummary = {
  totalSubscriptions: 0,
  activeSubscriptions: 0,
  trackedBangumi: 0,
  pendingDownloads: 0,
  importing: 0,
  failedImports: 0,
  diskFreeGb: 0,
  health: [],
  queue: [],
  recentEvents: [],
};

export function DashboardPage() {
  const summary = useAsyncData<DashboardSummary>({
    load: api.getDashboardSummary,
    initial: emptySummary,
  });

  return (
    <section className="page-stack">
      <PageHeader
        eyebrow="运行概览"
        title="总览"
        actions={
          <button className="secondary-button" type="button" onClick={() => void summary.refresh()}>
            <RefreshCw size={16} />
            刷新
          </button>
        }
      />

      <DataState loading={summary.loading} error={summary.error} onRetry={() => void summary.refresh()}>
        <div className="metric-grid">
          <div className="metric">
            <Library size={19} />
            <span>追踪番剧</span>
            <strong>{summary.data.trackedBangumi}</strong>
          </div>
          <div className="metric">
            <Activity size={19} />
            <span>启用订阅</span>
            <strong>
              {summary.data.activeSubscriptions}/{summary.data.totalSubscriptions}
            </strong>
          </div>
          <div className="metric">
            <Download size={19} />
            <span>待下载</span>
            <strong>{summary.data.pendingDownloads}</strong>
          </div>
          <div className="metric">
            <DatabaseZap size={19} />
            <span>入库中</span>
            <strong>{summary.data.importing}</strong>
          </div>
          <div className="metric">
            <AlertTriangle size={19} />
            <span>入库失败</span>
            <strong>{summary.data.failedImports}</strong>
          </div>
          <div className="metric">
            <HardDrive size={19} />
            <span>剩余磁盘</span>
            <strong>{summary.data.diskFreeGb} GB</strong>
          </div>
        </div>

        <div className="layout-grid layout-grid--two">
          <section className="panel">
            <div className="panel-heading">
              <div>
                <h2>下载与入库队列</h2>
                <p>最新发布：{formatRelative(summary.data.latestReleaseAt)}</p>
              </div>
            </div>
            <div className="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>标题</th>
                    <th>集数</th>
                    <th>状态</th>
                    <th>进度</th>
                    <th>目标路径</th>
                  </tr>
                </thead>
                <tbody>
                  {summary.data.queue.map((item) => (
                    <tr key={item.id}>
                      <td>
                        <strong>{item.title}</strong>
                        {item.speed ? <small>{item.speed}</small> : null}
                      </td>
                      <td>{item.episode}</td>
                      <td>
                        <StatusPill tone={queueTone(item.status)}>{queueStatusLabel(item.status)}</StatusPill>
                      </td>
                      <td>
                        <div className="progress-cell">
                          <span>{item.progress}%</span>
                          <div className="progress-track">
                            <span style={{ width: `${item.progress}%` }} />
                          </div>
                        </div>
                      </td>
                      <td className="path-cell">{item.destinationPath}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>

          <section className="panel">
            <div className="panel-heading">
              <div>
                <h2>服务健康</h2>
              </div>
            </div>
            <div className="health-list">
              {summary.data.health.map((item) => (
                <div className="health-row" key={item.id}>
                  <div>
                    <strong>{item.name}</strong>
                    <span>{item.detail}</span>
                  </div>
                  <div className="health-meta">
                    <StatusPill tone={serviceTone(item.status)}>{serviceStatusLabel(item.status)}</StatusPill>
                    <small>{item.latencyMs ? `${item.latencyMs} ms` : formatDateTime(item.checkedAt)}</small>
                  </div>
                </div>
              ))}
            </div>
          </section>
        </div>

        <section className="panel">
          <div className="panel-heading">
            <div>
              <h2>最近事件</h2>
            </div>
          </div>
          <div className="event-list">
            {summary.data.recentEvents.map((event) => (
              <div className="event-row" key={event.id}>
                <StatusPill tone={event.level === 'error' ? 'bad' : event.level === 'warning' ? 'warn' : 'info'}>{logLevelLabel(event.level)}</StatusPill>
                <strong>{sourceLabel(event.source)}</strong>
                <span>{event.message}</span>
                <small>{formatRelative(event.occurredAt)}</small>
              </div>
            ))}
          </div>
        </section>
      </DataState>
    </section>
  );
}
