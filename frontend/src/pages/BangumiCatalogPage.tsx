import {
  AlertTriangle,
  BellPlus,
  CheckCircle2,
  Eye,
  FileText,
  FolderTree,
  RefreshCw,
  Rss,
  Search,
  SlidersHorizontal,
  X,
} from 'lucide-react';
import { useCallback, useEffect, useMemo, useState } from 'react';
import { api, clearCatalogCache } from '../api/client';
import type { Bangumi, BangumiProvider, ProviderPreview } from '../api/types';
import { DataState } from '../components/DataState';
import { PageHeader } from '../components/PageHeader';
import { StatusPill } from '../components/StatusPill';
import { useAsyncData } from '../hooks/useAsyncData';
import { formatRelative, percent } from '../utils/format';
import { providerLabel } from '../utils/labels';

const groupOrder = ['星期日', '星期一', '星期二', '星期三', '星期四', '星期五', '星期六', 'Mikan 首页'];

interface SubscribeMessage {
  tone: 'good' | 'bad';
  text: string;
}

function emptyPreviewFor(bangumi: Bangumi | null, provider: BangumiProvider | undefined): ProviderPreview {
  return {
    bangumiId: bangumi?.id ?? '',
    providerId: provider?.id,
    provider: 'Mikan',
    providerName: provider?.name ?? '',
    providerKeyword: provider?.name ?? '',
    feedUrl: provider?.rssUrl ?? bangumi?.rssUrl ?? '',
    releases: [],
    jellyfinPath: '',
    parserProfileId: '',
    warnings: [],
  };
}

function safePathSegment(value: string) {
  return value.replace(/[\\/:*?"<>|]+/g, ' ').replace(/\s+/g, ' ').trim() || 'anime';
}

function releaseTone(confidence: number) {
  if (confidence >= 0.9) {
    return 'good';
  }
  if (confidence >= 0.75) {
    return 'info';
  }
  return 'warn';
}

export function BangumiCatalogPage() {
  const [query, setQuery] = useState('');
  const [searchTerm, setSearchTerm] = useState('');
  const [selectedId, setSelectedId] = useState<string>();
  const [providerPanelBangumi, setProviderPanelBangumi] = useState<Bangumi | null>(null);
  const [selectedProviderId, setSelectedProviderId] = useState<string>();
  const [subscribeMessage, setSubscribeMessage] = useState<SubscribeMessage>();
  const [subscribing, setSubscribing] = useState(false);

  const catalog = useAsyncData<Bangumi[]>({
    load: () => api.getBangumiCatalog(),
    initial: [],
  });

  async function forceRefreshCatalog() {
    clearCatalogCache();
    await catalog.refresh();
  }

  const searchLoader = useCallback(() => {
    if (!searchTerm) {
      return Promise.resolve([]);
    }
    return api.searchBangumiCatalog(searchTerm);
  }, [searchTerm]);
  const searchResults = useAsyncData<Bangumi[]>({
    load: searchLoader,
    initial: [],
    immediate: Boolean(searchTerm),
  });

  const searching = Boolean(searchTerm);
  const activeData = searching ? searchResults : catalog;

  const providerLoader = useCallback(() => {
    if (!providerPanelBangumi) {
      return Promise.resolve([]);
    }
    return api.getBangumiProviders(providerPanelBangumi.id);
  }, [providerPanelBangumi?.id]);
  const providers = useAsyncData<BangumiProvider[]>({
    load: providerLoader,
    initial: [],
    immediate: Boolean(providerPanelBangumi),
  });

  const selectedProvider = providers.data.find((provider) => provider.id === selectedProviderId) ?? providers.data[0];
  const emptyPreview = useMemo(
    () => emptyPreviewFor(providerPanelBangumi, selectedProvider),
    [providerPanelBangumi?.id, providerPanelBangumi?.rssUrl, selectedProvider?.id, selectedProvider?.rssUrl],
  );
  const previewLoader = useCallback(() => {
    if (!providerPanelBangumi || !selectedProvider) {
      return Promise.resolve(emptyPreview);
    }
    return api.previewBangumiProvider(providerPanelBangumi.id, selectedProvider.id, selectedProvider.name);
  }, [providerPanelBangumi?.id, selectedProvider?.id, selectedProvider?.name, emptyPreview]);
  const preview = useAsyncData<ProviderPreview>({
    load: previewLoader,
    initial: emptyPreview,
    immediate: Boolean(providerPanelBangumi && selectedProvider),
  });
  const visiblePreview = preview.data.providerId === selectedProvider?.id ? preview.data : emptyPreview;
  const previewTone = visiblePreview.warnings.length ? 'warn' : 'good';
  const firstRelease = visiblePreview.releases[0];

  useEffect(() => {
    if (!providerPanelBangumi) {
      return;
    }

    setSelectedProviderId((current) => {
      if (current && providers.data.some((provider) => provider.id === current)) {
        return current;
      }
      return providers.data[0]?.id;
    });
  }, [providerPanelBangumi?.id, providers.data]);

  useEffect(() => {
    if (!providerPanelBangumi) {
      return undefined;
    }

    function closeOnEscape(event: KeyboardEvent) {
      if (event.key === 'Escape') {
        closeProviderPanel();
      }
    }

    window.addEventListener('keydown', closeOnEscape);
    return () => window.removeEventListener('keydown', closeOnEscape);
  }, [providerPanelBangumi]);

  const filtered = searching ? searchResults.data : catalog.data;

  const groupedCatalog = useMemo(() => {
    const groups = new Map<string, Bangumi[]>();
    for (const item of filtered) {
      const key = searching ? '搜索结果' : item.weekday ?? item.season ?? 'Mikan 首页';
      groups.set(key, [...(groups.get(key) ?? []), item]);
    }

    return [...groups.entries()].sort(([left], [right]) => {
      const leftIndex = groupOrder.indexOf(left);
      const rightIndex = groupOrder.indexOf(right);
      return (leftIndex === -1 ? groupOrder.length : leftIndex) - (rightIndex === -1 ? groupOrder.length : rightIndex);
    });
  }, [filtered, searching]);

  function submitSearch() {
    setSearchTerm(query.trim());
  }

  function clearSearch() {
    setQuery('');
    setSearchTerm('');
  }

  function openProviderPanel(item: Bangumi) {
    setSelectedId(item.id);
    setProviderPanelBangumi(item);
    setSelectedProviderId(undefined);
    setSubscribeMessage(undefined);
  }

  function closeProviderPanel() {
    setProviderPanelBangumi(null);
    setSubscribeMessage(undefined);
    setSubscribing(false);
  }

  async function subscribeSelectedProvider() {
    if (!providerPanelBangumi || !selectedProvider) {
      return;
    }

    setSubscribing(true);
    setSubscribeMessage(undefined);
    try {
      await api.createSubscription({
        bangumiTitle: providerPanelBangumi.title,
        bangumiId: providerPanelBangumi.id,
        provider: 'Mikan',
        subgroup: selectedProvider.id,
        rssUrl: selectedProvider.rssUrl,
        parserProfileId: visiblePreview.parserProfileId,
        destinationPath: `/downloads/anime/${safePathSegment(providerPanelBangumi.title)}`,
        enabled: true,
        autoDownload: true,
      });
      setSubscribeMessage({ tone: 'good', text: `已创建 ${selectedProvider.name} 的订阅` });
    } catch (caught) {
      setSubscribeMessage({ tone: 'bad', text: caught instanceof Error ? caught.message : '保存订阅失败' });
    } finally {
      setSubscribing(false);
    }
  }

  return (
    <section className="page-stack">
      <PageHeader
        eyebrow="目录"
        title="番剧目录"
        actions={
          <button className="secondary-button" type="button" onClick={() => void forceRefreshCatalog()}>
            <RefreshCw size={16} />
            刷新
          </button>
        }
      />

      <div className="toolbar">
        <form
          className="search-field"
          onSubmit={(event) => {
            event.preventDefault();
            submitSearch();
          }}
        >
          <Search size={17} />
          <input
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            placeholder="搜索番剧"
            aria-label="搜索番剧"
          />
          {searching ? (
            <button className="icon-button" type="button" aria-label="清除搜索" onClick={clearSearch}>
              <X size={16} />
            </button>
          ) : null}
        </form>
      </div>

      <DataState loading={activeData.loading} error={activeData.error} onRetry={() => void activeData.refresh()}>
        <div className="catalog-page">
          <section className="panel catalog-browser">
            <div className="panel-heading catalog-heading">
              <div>
                <h2>{searching ? `搜索 “${searchTerm}”` : '番剧列表'}</h2>
              </div>
              <StatusPill tone="neutral">{filtered.length} 部</StatusPill>
            </div>

            {filtered.length ? (
              groupedCatalog.map(([group, items]) => (
                <div className="catalog-day-group" key={group}>
                  <div className="catalog-day-heading">
                    <h3>{group}</h3>
                    <span>{items.length} 部</span>
                  </div>
                  <div className="catalog-card-grid">
                    {items.map((item) => (
                      <button
                        aria-haspopup="dialog"
                        aria-pressed={item.id === selectedId}
                        className={item.id === selectedId ? 'catalog-card catalog-card--active' : 'catalog-card'}
                        key={item.id}
                        type="button"
                        onClick={() => openProviderPanel(item)}
                      >
                        <span className="catalog-cover-frame">
                          {item.coverUrl ? (
                            <img alt={`${item.title} 封面`} src={item.coverUrl} />
                          ) : (
                            <span className="catalog-cover-fallback">{item.title.slice(0, 1)}</span>
                          )}
                          {item.nextEpisode ? <span className="catalog-episode-badge">{item.nextEpisode}</span> : null}
                        </span>
                        <span className="catalog-card-body">
                          <strong title={item.title}>{item.title}</strong>
                          <span>{item.updateText ?? (item.lastReleaseAt ? `${formatRelative(item.lastReleaseAt)}更新` : item.weekday ?? '暂无更新')}</span>
                        </span>
                      </button>
                    ))}
                  </div>
                </div>
              ))
            ) : (
              <div className="state-box">
                <strong>{searching ? '没有搜索到番剧' : '暂无番剧'}</strong>
              </div>
            )}
          </section>
        </div>
      </DataState>

      {providerPanelBangumi ? (
        <div
          className="provider-dialog-backdrop"
          onMouseDown={(event) => {
            if (event.target === event.currentTarget) {
              closeProviderPanel();
            }
          }}
        >
          <section className="provider-dialog" role="dialog" aria-modal="true" aria-labelledby="provider-dialog-title">
            <header className="provider-dialog-header">
              <div className="provider-dialog-title">
                {providerPanelBangumi.coverUrl ? (
                  <img className="provider-dialog-cover" alt={`${providerPanelBangumi.title} 封面`} src={providerPanelBangumi.coverUrl} />
                ) : (
                  <span className="provider-dialog-cover provider-dialog-cover--fallback">{providerPanelBangumi.title.slice(0, 1)}</span>
                )}
                <div>
                  <p className="eyebrow">提供商列表</p>
                  <h2 id="provider-dialog-title">{providerPanelBangumi.title}</h2>
                  <p>{providerPanelBangumi.updateText ?? providerPanelBangumi.weekday ?? 'Mikan 番剧页'}</p>
                </div>
              </div>
              <button className="icon-button" type="button" aria-label="关闭提供商列表" onClick={closeProviderPanel}>
                <X size={18} />
              </button>
            </header>

            <div className="provider-dialog-body">
              <aside className="provider-list-panel">
                <div className="provider-list-heading">
                  <div>
                    <h3>字幕组</h3>
                  </div>
                  <StatusPill tone="neutral">{providers.data.length} 个</StatusPill>
                </div>

                <DataState
                  loading={providers.loading}
                  error={providers.error}
                  empty={!providers.data.length}
                  emptyTitle="没有可选字幕组"
                  onRetry={() => void providers.refresh()}
                >
                  <div className="provider-list">
                    {providers.data.map((provider) => (
                      <button
                        className={provider.id === selectedProvider?.id ? 'provider-option provider-option--active' : 'provider-option'}
                        key={provider.id}
                        type="button"
                        onClick={() => {
                          setSelectedProviderId(provider.id);
                          setSubscribeMessage(undefined);
                        }}
                      >
                        <span>
                          <strong>{provider.name}</strong>
                          <small>{provider.releaseCount ? `${provider.releaseCount} 条发布` : 'RSS provider'}</small>
                        </span>
                        <small className="path-cell">{provider.rssUrl}</small>
                      </button>
                    ))}
                  </div>
                </DataState>
              </aside>

              <section className="provider-preview-panel">
                <div className="preview-hero provider-preview-hero">
                  <div>
                    <p className="eyebrow">Parser 预览</p>
                    <h2>{selectedProvider?.name ?? '未选择字幕组'}</h2>
                  </div>
                  <div className="preview-actions">
                    <StatusPill tone={previewTone}>{visiblePreview.warnings.length ? '需要确认' : '可订阅'}</StatusPill>
                    <button className="secondary-button" type="button" onClick={() => void preview.refresh()} disabled={!selectedProvider}>
                      <Eye size={16} />
                      重新预览
                    </button>
                    <button className="primary-button" type="button" onClick={() => void subscribeSelectedProvider()} disabled={!selectedProvider || subscribing}>
                      <BellPlus size={16} />
                      {subscribing ? '保存中' : '订阅此提供商'}
                    </button>
                  </div>
                </div>

                {subscribeMessage ? (
                  <div className={subscribeMessage.tone === 'good' ? 'preview-alert preview-alert--good' : 'preview-alert preview-alert--bad'}>
                    {subscribeMessage.tone === 'good' ? <CheckCircle2 size={18} /> : <AlertTriangle size={18} />}
                    <div>
                      <strong>{subscribeMessage.tone === 'good' ? '订阅已保存' : '订阅保存失败'}</strong>
                      <p>{subscribeMessage.text}</p>
                    </div>
                  </div>
                ) : null}

                <DataState loading={preview.loading} error={preview.error} onRetry={() => void preview.refresh()}>
                  <div className="preview-summary-grid provider-preview-summary">
                    <div className="preview-summary-card">
                      <Rss size={18} />
                      <span className="label">RSS 源</span>
                      <strong>{providerLabel(visiblePreview.provider)}</strong>
                      <small className="path-cell">{visiblePreview.feedUrl}</small>
                    </div>
                    <div className="preview-summary-card">
                      <FileText size={18} />
                      <span className="label">Provider</span>
                      <strong>{visiblePreview.providerName}</strong>
                      <small>{visiblePreview.providerKeyword}</small>
                    </div>
                    <div className="preview-summary-card">
                      <SlidersHorizontal size={18} />
                      <span className="label">解析规则</span>
                      <strong>{visiblePreview.parserProfileId}</strong>
                      <small>标题、季度、集数、字幕组和分辨率</small>
                    </div>
                    <div className="preview-summary-card">
                      <FolderTree size={18} />
                      <span className="label">Jellyfin 目标</span>
                      <strong className="path-cell">{visiblePreview.jellyfinPath}</strong>
                      <small>发布入库后的媒体库目录</small>
                    </div>
                  </div>

                  <div className="parser-format-box">
                    <span className="label">Parser 后格式</span>
                    <strong>
                      {firstRelease
                        ? `${firstRelease.parser.normalizedTitle} - S${firstRelease.parser.season.toString().padStart(2, '0')}E${firstRelease.parser.episode
                            .toString()
                            .padStart(2, '0')}`
                        : '等待可解析的发布样本'}
                    </strong>
                    <small className="path-cell">{firstRelease?.parser.jellyfinPath ?? visiblePreview.jellyfinPath}</small>
                  </div>

                  {visiblePreview.warnings.length ? (
                    <div className="preview-alert preview-alert--warn">
                      <AlertTriangle size={18} />
                      <div>
                        <strong>订阅前需要确认</strong>
                        <p>以下问题不会阻止保存，但可能影响自动下载或入库结果。</p>
                      </div>
                    </div>
                  ) : (
                    <div className="preview-alert preview-alert--good">
                      <CheckCircle2 size={18} />
                      <div>
                        <strong>预览结果正常</strong>
                        <p>该 provider RSS 已返回发布样本，Parser 输出可以检查。</p>
                      </div>
                    </div>
                  )}

                  {visiblePreview.warnings.length ? (
                    <div className="warning-list">
                      {visiblePreview.warnings.map((warning) => (
                        <span key={warning}>{warning}</span>
                      ))}
                    </div>
                  ) : null}

                  <div className="preview-release-heading">
                    <div>
                      <h3>发布解析</h3>
                    </div>
                  </div>

                  <div className="release-preview-list">
                    {visiblePreview.releases.map((release) => (
                      <div className="release-preview-row provider-release-row" key={release.id}>
                        <div>
                          <strong>
                            S{release.parser.season.toString().padStart(2, '0')}E{release.parser.episode.toString().padStart(2, '0')} ·{' '}
                            {release.parser.normalizedTitle}
                          </strong>
                          <span>{release.title}</span>
                          <small className="path-cell">{release.parser.jellyfinPath}</small>
                        </div>
                        <div>
                          <StatusPill tone={releaseTone(release.parser.confidence)}>置信度 {percent(release.parser.confidence)}</StatusPill>
                          <small>{release.subgroup} · {release.resolution}</small>
                          <small>发布于 {formatRelative(release.publishedAt)}</small>
                        </div>
                      </div>
                    ))}
                  </div>
                </DataState>
              </section>
            </div>
          </section>
        </div>
      ) : null}
    </section>
  );
}
