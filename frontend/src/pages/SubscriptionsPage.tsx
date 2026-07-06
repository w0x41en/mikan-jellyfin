import { List, Play, Plus, RefreshCw, Trash2 } from 'lucide-react';
import { FormEvent, useCallback, useEffect, useMemo, useState } from 'react';
import React from 'react';
import { api } from '../api/client';
import type { EpisodeRow, Subscription } from '../api/types';
import { DataState } from '../components/DataState';
import { PageHeader } from '../components/PageHeader';
import { StatusPill } from '../components/StatusPill';
import { useAsyncData } from '../hooks/useAsyncData';
import { formatRelative } from '../utils/format';
import { subscriptionHealthLabel } from '../utils/labels';

const emptyDraft = {
  bangumiTitle: '',
  keyword: '',
  resolution: '1080p',
  subgroup: '',
  destinationPath: '/downloads/anime',
  autoDownload: true,
};

const filterLabels: Record<'all' | 'enabled' | 'attention', string> = {
  all: '全部',
  enabled: '已启用',
  attention: '需处理',
};

function healthTone(health: Subscription['health']) {
  if (health === 'ok') {
    return 'good';
  }
  if (health === 'warning') {
    return 'warn';
  }
  return 'bad';
}

function EpisodePanelContent({
  subscriptionId,
  onPushImport,
  onPushDownload,
  pushPendingEp,
  refreshKey,
}: {
  subscriptionId: string;
  onPushImport: (season: number, episode: number) => void;
  onPushDownload: (season: number, episode: number) => void;
  pushPendingEp?: string;
  refreshKey?: number;
}) {
  const loadEpisodes = useCallback(() => api.getSubscriptionEpisodes(subscriptionId), [subscriptionId, refreshKey]);
  const episodes = useAsyncData<EpisodeRow[]>({
    load: loadEpisodes,
    initial: [],
  });

  const statusLabels: Record<string, string> = {
    imported: '已入库',
    downloaded_not_imported: '已下载·未入库',
    downloading: '下载中',
    not_downloaded: '未下载',
  };

  const statusTones: Record<string, 'good' | 'neutral' | 'warn' | 'bad'> = {
    imported: 'neutral',
    downloaded_not_imported: 'warn',
    downloading: 'good',
    not_downloaded: 'bad',
  };

  return (
    <DataState loading={episodes.loading} error={episodes.error} onRetry={() => void episodes.refresh()}>
      {episodes.data.length === 0 ? (
        <div className="state-box">
          <strong>暂无剧集信息</strong>
        </div>
      ) : (
        <div className="episode-list">
          {episodes.data.map((ep) => {
            const pendKey = `${subscriptionId}:${ep.season}:${ep.episode}`;
            const isPending = pushPendingEp === pendKey;
            return (
              <div className="episode-row" key={`${ep.season}-${ep.episode}`}>
                <span className="episode-label">
                  S{String(ep.season).padStart(2, '0')}E{String(ep.episode).padStart(2, '0')}
                </span>
                <StatusPill tone={statusTones[ep.status] ?? 'neutral'}>{statusLabels[ep.status] ?? ep.status}</StatusPill>
                {ep.status === 'downloading' && ep.progress !== undefined ? (
                  <span className="episode-progress">{ep.progress}%</span>
                ) : null}
                <span className="episode-title">{ep.title ?? ''}</span>
                <span className="episode-actions">
                  {ep.status === 'downloaded_not_imported' ? (
                    <button
                      className="icon-button"
                      type="button"
                      disabled={isPending}
                      onClick={() => onPushImport(ep.season, ep.episode)}
                      aria-label={`入库 S${ep.season}E${ep.episode}`}
                      title="推送入库"
                    >
                      <Play size={14} />
                    </button>
                  ) : null}
                  {ep.status === 'not_downloaded' ? (
                    <button
                      className="icon-button"
                      type="button"
                      disabled={isPending}
                      onClick={() => onPushDownload(ep.season, ep.episode)}
                      aria-label={`下载 S${ep.season}E${ep.episode}`}
                      title="推送下载"
                    >
                      <Plus size={14} />
                    </button>
                  ) : null}
                </span>
              </div>
            );
          })}
        </div>
      )}
    </DataState>
  );
}

export function SubscriptionsPage() {
  const loaded = useAsyncData<Subscription[]>({
    load: api.getSubscriptions,
    initial: [],
  });
  const [subscriptions, setSubscriptions] = useState<Subscription[]>([]);
  const [draft, setDraft] = useState(emptyDraft);
  const [filter, setFilter] = useState<'all' | 'enabled' | 'attention'>('all');
  const [pendingId, setPendingId] = useState<string>();
  const [episodeOpenIds, setEpisodeOpenIds] = useState<Set<string>>(new Set());
  const [pushPendingEp, setPushPendingEp] = useState<string>(); // "subId:season:episode"
  const [refreshKeys, setRefreshKeys] = useState<Record<string, number>>({});
  const [deleteTarget, setDeleteTarget] = useState<Subscription | null>(null);
  const [deleteEpisodesChecked, setDeleteEpisodesChecked] = useState(true);

  useEffect(() => {
    setSubscriptions(loaded.data);
  }, [loaded.data]);

  const visible = useMemo(() => {
    if (filter === 'enabled') {
      return subscriptions.filter((subscription) => subscription.enabled);
    }
    if (filter === 'attention') {
      return subscriptions.filter((subscription) => subscription.health !== 'ok' || !subscription.enabled);
    }
    return subscriptions;
  }, [filter, subscriptions]);

  async function toggle(subscription: Subscription) {
    const updated = { ...subscription, enabled: !subscription.enabled };
    setSubscriptions((items) => items.map((item) => (item.id === subscription.id ? updated : item)));
    try {
      await api.updateSubscription(subscription.id, { enabled: updated.enabled });
    } catch {
      // The optimistic update keeps the early frontend flow inspectable.
    }
  }

  async function toggleAutoDownload(subscription: Subscription) {
    const updated = { ...subscription, autoDownload: !subscription.autoDownload };
    setSubscriptions((items) => items.map((item) => (item.id === subscription.id ? updated : item)));
    try {
      await api.updateSubscription(subscription.id, { autoDownload: updated.autoDownload });
    } catch {
      // The optimistic update keeps the early frontend flow inspectable.
    }
  }

  async function scanNow(subscription: Subscription) {
    setPendingId(subscription.id);
    try {
      const response = await api.scanSubscriptionNow(subscription.id);
      setSubscriptions((items) => items.map((item) => (item.id === subscription.id ? response : item)));
    } catch {
      setSubscriptions((items) =>
        items.map((item) =>
          item.id === subscription.id
            ? {
                ...item,
                lastScanAt: new Date().toISOString(),
                nextScanAt: new Date(Date.now() + 20 * 60_000).toISOString(),
              }
            : item,
        ),
      );
    } finally {
      setPendingId(undefined);
    }
  }

  async function executeDelete() {
    const subscription = deleteTarget;
    if (!subscription) return;
    setDeleteTarget(null);
    setSubscriptions((items) => items.filter((item) => item.id !== subscription.id));
    try {
      await api.deleteSubscription(subscription.id, deleteEpisodesChecked);
    } catch {
      // Keep local removal in demo mode.
    }
  }

  function cancelDelete() {
    setDeleteTarget(null);
  }

  function toggleEpisodePanel(subscriptionId: string) {
    setEpisodeOpenIds((prev) => {
      const next = new Set(prev);
      if (next.has(subscriptionId)) {
        next.delete(subscriptionId);
      } else {
        next.add(subscriptionId);
      }
      return next;
    });
  }

  async function handlePushImport(subscriptionId: string, season: number, episode: number) {
    setPushPendingEp(`${subscriptionId}:${season}:${episode}`);
    try {
      await api.pushEpisodeImport(subscriptionId, season, episode);
    } catch {
      // ignore
    } finally {
      setPushPendingEp(undefined);
      setRefreshKeys((prev) => ({ ...prev, [subscriptionId]: (prev[subscriptionId] ?? 0) + 1 }));
    }
  }

  async function handlePushDownload(subscriptionId: string, season: number, episode: number) {
    setPushPendingEp(`${subscriptionId}:${season}:${episode}`);
    try {
      await api.pushEpisodeDownload(subscriptionId, season, episode);
    } catch {
      // ignore
    } finally {
      setPushPendingEp(undefined);
      setRefreshKeys((prev) => ({ ...prev, [subscriptionId]: (prev[subscriptionId] ?? 0) + 1 }));
    }
  }

  async function addSubscription(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!draft.bangumiTitle.trim() || !draft.keyword.trim()) {
      return;
    }

    const optimistic: Subscription = {
      id: `local-${Date.now()}`,
      bangumiTitle: draft.bangumiTitle.trim(),
      bangumiId: `local-${Date.now()}`,
      provider: 'Mikan',
      keyword: draft.keyword.trim(),
      resolution: draft.resolution,
      subgroup: draft.subgroup.trim() || undefined,
      parserProfileId: 'profile-web',
      destinationPath: draft.destinationPath,
      enabled: true,
      autoDownload: draft.autoDownload,
      nextScanAt: new Date(Date.now() + 20 * 60_000).toISOString(),
      health: 'warning',
      notes: '后端确认保存前仅保留在本地',
    };

    setSubscriptions((items) => [optimistic, ...items]);
    setDraft(emptyDraft);

    try {
      const response = await api.createSubscription(optimistic);
      setSubscriptions((items) => items.map((item) => (item.id === optimistic.id ? response : item)));
    } catch {
      // Local fallback remains visible.
    }
  }

  return (
    <section className="page-stack">
      <PageHeader
        eyebrow="自动化"
        title="订阅管理"
        actions={
          <button className="secondary-button" type="button" onClick={() => void loaded.refresh()}>
            <RefreshCw size={16} />
            刷新
          </button>
        }
      />

      <DataState loading={loaded.loading} error={loaded.error} onRetry={() => void loaded.refresh()}>
        <div className="layout-grid layout-grid--subscriptions">
          <section className="panel">
            <div className="panel-heading">
              <div>
                <h2>已追踪订阅</h2>
                <p>{subscriptions.filter((item) => item.enabled).length} 个已启用</p>
              </div>
              <div className="segmented">
                {(['all', 'enabled', 'attention'] as const).map((item) => (
                  <button className={filter === item ? 'is-active' : ''} type="button" key={item} onClick={() => setFilter(item)}>
                    {filterLabels[item]}
                  </button>
                ))}
              </div>
            </div>

            <div className="subscription-list">
              {visible.length === 0 ? (
                <div className="state-box">
                  <strong>暂无订阅</strong>
                </div>
              ) : null}
              {visible.map((subscription) => (
                <React.Fragment key={subscription.id}>
                <article className="subscription-row">
                  <div className="subscription-main">
                    <div>
                      <strong>{subscription.bangumiTitle}</strong>
                      <span>
                        {subscription.keyword} · {subscription.subgroup ?? '任意字幕组'} · {subscription.resolution}
                      </span>
                    </div>
                    <div className="subscription-path">{subscription.destinationPath}</div>
                  </div>
                  <div className="subscription-meta">
                    <StatusPill tone={healthTone(subscription.health)}>{subscriptionHealthLabel(subscription.health)}</StatusPill>
                    <button
                      className="auto-download-toggle"
                      type="button"
                      aria-pressed={subscription.autoDownload}
                      onClick={() => void toggleAutoDownload(subscription)}
                      title={subscription.autoDownload ? '自动下载已开启，点击关闭' : '自动下载已关闭，点击开启'}
                    >
                      <StatusPill tone={subscription.autoDownload ? 'good' : 'neutral'}>
                        {subscription.autoDownload ? '自动下载' : '手动'}
                      </StatusPill>
                    </button>
                    <span>E{subscription.latestEpisode ?? '-'}</span>
                    <small>上次 {formatRelative(subscription.lastScanAt)}</small>
                    <small>下次 {formatRelative(subscription.nextScanAt)}</small>
                  </div>
                  <div className="row-actions">
                    <label className="switch">
                      <input checked={subscription.enabled} type="checkbox" onChange={() => void toggle(subscription)} />
                      <span />
                    </label>
                    <button className="icon-button" type="button" onClick={() => void scanNow(subscription)} aria-label="立即扫描订阅">
                      <Play size={16} className={pendingId === subscription.id ? 'spin-slow' : ''} />
                    </button>
                    <button
                      className="icon-button"
                      type="button"
                      onClick={() => toggleEpisodePanel(subscription.id)}
                      aria-label="查看剧集"
                      title="剧集"
                    >
                      <List size={16} />
                    </button>
                    <button className="icon-button danger" type="button" onClick={() => setDeleteTarget(subscription)} aria-label="删除订阅">
                      <Trash2 size={16} />
                    </button>
                  </div>
                </article>
                {episodeOpenIds.has(subscription.id) ? (
                  <div className="episode-panel" key={`ep-${subscription.id}`}>
                    <EpisodePanelContent
                      subscriptionId={subscription.id}
                      pushPendingEp={pushPendingEp}
                      refreshKey={refreshKeys[subscription.id] ?? 0}
                      onPushImport={(season, episode) => void handlePushImport(subscription.id, season, episode)}
                      onPushDownload={(season, episode) => void handlePushDownload(subscription.id, season, episode)}
                    />
                  </div>
                ) : null}
                </React.Fragment>
              ))}
            </div>
          </section>

          <section className="panel">
            <div className="panel-heading">
              <div>
                <h2>添加订阅</h2>
              </div>
            </div>
            <form className="form-grid" onSubmit={addSubscription}>
              <label className="field">
                <span>番剧标题</span>
                <input value={draft.bangumiTitle} onChange={(event) => setDraft({ ...draft, bangumiTitle: event.target.value })} />
              </label>
              <label className="field">
                <span>源关键词</span>
                <input value={draft.keyword} onChange={(event) => setDraft({ ...draft, keyword: event.target.value })} />
              </label>
              <div className="form-row">
                <label className="field">
                  <span>分辨率</span>
                  <select value={draft.resolution} onChange={(event) => setDraft({ ...draft, resolution: event.target.value })}>
                    <option>1080p</option>
                    <option>2160p</option>
                    <option>720p</option>
                  </select>
                </label>
                <label className="field">
                  <span>字幕组</span>
                  <input value={draft.subgroup} onChange={(event) => setDraft({ ...draft, subgroup: event.target.value })} />
                </label>
              </div>
              <label className="field">
                <span>目标路径</span>
                <input value={draft.destinationPath} onChange={(event) => setDraft({ ...draft, destinationPath: event.target.value })} />
              </label>
              <label className="check-row">
                <input
                  checked={draft.autoDownload}
                  type="checkbox"
                  onChange={(event) => setDraft({ ...draft, autoDownload: event.target.checked })}
                />
                <span>自动下载新发布</span>
              </label>
              <button className="primary-button" type="submit">
                <Plus size={16} />
                添加
              </button>
            </form>
          </section>
        </div>
      </DataState>

      {deleteTarget ? (
        <div className="delete-dialog-backdrop" onClick={cancelDelete}>
          <section className="delete-dialog" role="dialog" aria-modal="true" onClick={(e) => e.stopPropagation()}>
            <header className="delete-dialog-header">
              <h2>确认删除订阅</h2>
            </header>
            <div className="delete-dialog-body">
              <p>确定要删除订阅「{deleteTarget.bangumiTitle}」吗？</p>
              <label className="check-row">
                <input
                  checked={deleteEpisodesChecked}
                  type="checkbox"
                  onChange={(e) => setDeleteEpisodesChecked(e.target.checked)}
                />
                <span>同时删除已下载的剧集文件</span>
              </label>
            </div>
            <footer className="delete-dialog-footer">
              <button className="secondary-button" onClick={cancelDelete}>取消</button>
              <button className="danger-button" onClick={executeDelete}>确认删除</button>
            </footer>
          </section>
        </div>
      ) : null}
    </section>
  );
}
