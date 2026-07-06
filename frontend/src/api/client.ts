import type {
  AdminSession,
  AppSettings,
  Bangumi,
  BangumiProvider,
  DashboardSummary,
  EpisodeRow,
  LogEvent,
  ParserProfile,
  ParserResult,
  ParserTestRequest,
  ProviderPreview,
  Release,
  ServiceHealth,
  SettingsValidation,
  Subscription,
} from './types';

const API_BASE = import.meta.env.VITE_API_BASE_URL ?? import.meta.env.VITE_API_BASE ?? '';
const DEMO_SESSION_KEY = 'anime-rss-jellyfin.demo-session';

// Module-level in-memory cache for the bangumi catalog so re-entering the
// catalog page reuses the last scrape instead of hitting Mikan again. Lives for
// the life of the JS bundle (cleared on full reload). The refresh button passes
// force=true to bypass the TTL and overwrite the cache.
const CATALOG_CACHE_TTL_MS = 5 * 60_000;
let catalogCache: { data: Bangumi[]; fetchedAt: number } | null = null;

function readCatalogCache(): Bangumi[] | null {
  if (catalogCache && Date.now() - catalogCache.fetchedAt < CATALOG_CACHE_TTL_MS) {
    return catalogCache.data;
  }
  return null;
}

function writeCatalogCache(data: Bangumi[]) {
  catalogCache = { data, fetchedAt: Date.now() };
}

export function clearCatalogCache() {
  catalogCache = null;
}

interface BackendAuthStatus {
  authenticated: boolean;
}

interface BackendReleaseItem {
  title: string;
  torrent_url?: string | null;
  guid?: string | null;
  published_at?: string | null;
  bangumi_id?: string | null;
  provider_id?: string | null;
  raw?: Record<string, unknown>;
}

interface BackendBangumiCatalogItem {
  id: string;
  title: string;
  cover_url?: string | null;
  home_url?: string | null;
  rss_url?: string | null;
  weekday?: string | null;
  update_text?: string | null;
  episode?: number | null;
}

interface BackendBangumiProviderItem {
  id: string;
  name: string;
  rss_url: string;
  home_url?: string | null;
  release_count?: number | null;
}

interface BackendBangumiPreview {
  classic_rss_url?: string | null;
  classic_home_url?: string | null;
  bangumi_rss_url?: string | null;
  provider_rss_url?: string | null;
  bangumi_home_url?: string | null;
  releases?: BackendReleaseItem[] | null;
}

interface BackendParsedTitle {
  title: string;
  episode?: number | null;
  season?: number | null;
  subgroup?: string | null;
  quality?: string | null;
  source_title?: string | null;
}

interface BackendParserProfile {
  id: string;
  name: string;
  type: string;
  description: string;
}

interface BackendParserTestResponse {
  success: boolean;
  parsed?: BackendParsedTitle | null;
  error?: string | null;
}

interface BackendSubscription {
  id: number;
  name: string;
  bangumi_id?: string | null;
  provider_id?: string | null;
  rss_url?: string | null;
  enabled: boolean;
  auto_download?: boolean;
  include_keywords: string[];
  exclude_keywords: string[];
  quality?: string | null;
  download_path?: string | null;
  jellyfin_series_name?: string | null;
  parser_profile_id: string;
  seen_keys: string[];
  created_at: string;
  updated_at: string;
}

interface BackendScanNow {
  dry_run: boolean;
  subscription_id: number;
}

interface BackendConfigValidation {
  valid: boolean;
  issues: string[];
  settings: Record<string, unknown>;
}

interface BackendEventLog {
  id: number;
  level: string;
  event_type: string;
  message: string;
  data: Record<string, unknown>;
  created_at: string;
}

interface BackendEpisodeRow {
  season: number;
  episode: number;
  status: string;
  torrent_hash?: string | null;
  progress?: number | null;
  title?: string | null;
}

interface BackendEpisodePushResponse {
  result: string;
  destination?: string | null;
  title?: string | null;
}

export class ApiError extends Error {
  status?: number;

  constructor(message: string, status?: number) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
  }
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const headers = new Headers(init.headers);
  const hasBody = init.body !== undefined;

  if (hasBody && !headers.has('Content-Type')) {
    headers.set('Content-Type', 'application/json');
  }

  const response = await fetch(`${API_BASE}${path}`, {
    credentials: 'include',
    ...init,
    headers,
  });

  if (!response.ok) {
    let message = `请求失败，状态码 ${response.status}`;
    try {
      const body = (await response.json()) as { detail?: string; message?: string };
      message = body.detail ?? body.message ?? message;
    } catch {
      message = response.statusText || message;
    }
    throw new ApiError(message, response.status);
  }

  if (response.status === 204) {
    return undefined as T;
  }

  return (await response.json()) as T;
}

function jsonBody(body: unknown): BodyInit {
  return JSON.stringify(body);
}

export function setDemoSession(enabled: boolean) {
  if (enabled) {
    localStorage.setItem(DEMO_SESSION_KEY, '1');
  } else {
    localStorage.removeItem(DEMO_SESSION_KEY);
  }
}

export function hasDemoSession() {
  return localStorage.getItem(DEMO_SESSION_KEY) === '1';
}

function authSession(response: BackendAuthStatus): AdminSession {
  return {
    authenticated: response.authenticated,
    user: response.authenticated ? { name: '管理员', role: 'admin' } : undefined,
  };
}

function safeText(value: unknown, fallback: string) {
  return typeof value === 'string' && value.trim() ? value : fallback;
}

function extractGroup(title: string) {
  return /^\[([^\]]+)]/.exec(title)?.[1] ?? 'Mikan';
}

function extractResolution(title: string) {
  return /(2160p|1080p|720p|480p|2160P|1080P|720P|480P)/.exec(title)?.[1].toLowerCase() ?? '未知';
}

function yearFromUpdateText(value?: string | null) {
  const year = Number(/^(\d{4})\//.exec(value ?? '')?.[1]);
  return Number.isFinite(year) && year > 0 ? year : new Date().getFullYear();
}

function sanitizeSeriesName(value: string): string {
  // Keep CJK / non-ASCII; strip only characters illegal on common filesystems
  // (mirrors backend normalize_filename), then collapse whitespace and hyphen
  // separators. The old ASCII-only \w filter collapsed CJK titles to an empty
  // string -> "Unknown Show".
  const cleaned = value
    .replace(/[<>:"/\\|?* -]/g, ' ')
    .replace(/\s+/g, ' ')
    .replace(/^[\s.]+|[\s.]+$/g, '');
  return cleaned || '未知番剧';
}

function parseReleaseTitle(title: string): ParserResult {
  const withoutGroup = title.replace(/^\[[^\]]+]\s*/, '');
  const sxeMatch = /\bS(\d{1,2})E(\d{1,3})\b/i.exec(withoutGroup);
  const dashEpisodeMatch = /\s-\s(\d{1,3})(?:\D|$)/.exec(withoutGroup);
  const seasonMatch = /\bS(?:eason)?\s*(\d{1,2})\b/i.exec(withoutGroup);
  const episode = Number(sxeMatch?.[2] ?? dashEpisodeMatch?.[1] ?? 1);
  const season = Number(sxeMatch?.[1] ?? seasonMatch?.[1] ?? 1);
  const normalizedTitle = withoutGroup
    .replace(/\bS(?:eason)?\s*\d{1,2}\b/gi, '')
    .replace(/\s-\s\d{1,3}.*$/, '')
    .replace(/\[[^\]]+]/g, '')
    .replace(/\([^)]*\)/g, '')
    .replace(/\s+/g, ' ')
    .trim() || '未知番剧';
  const safeTitle = sanitizeSeriesName(normalizedTitle);

  return {
    title: normalizedTitle,
    season,
    episode,
    normalizedTitle: safeTitle,
    confidence: dashEpisodeMatch || sxeMatch ? 0.76 : 0.42,
    jellyfinPath: `/media/anime/${safeTitle}/Season ${season.toString().padStart(2, '0')}/${safeTitle} - S${season
      .toString()
      .padStart(2, '0')}E${episode.toString().padStart(2, '0')}.mkv`,
    warnings: dashEpisodeMatch || sxeMatch ? [] : ['未能可靠识别集数'],
  };
}

function previewJellyfinPath(releases: Release[], fallback: string) {
  const parser = releases[0]?.parser;
  if (!parser) {
    return `/media/anime/${fallback}/Season 01`;
  }
  return `/media/anime/${parser.normalizedTitle}/Season ${parser.season.toString().padStart(2, '0')}`;
}

function mapBangumiCatalogItem(item: BackendBangumiCatalogItem): Bangumi {
  const weekday = safeText(item.weekday, 'Mikan 首页');
  const updateText = safeText(item.update_text, '');

  return {
    id: item.id,
    title: item.title,
    coverUrl: item.cover_url ?? undefined,
    homeUrl: item.home_url ?? undefined,
    rssUrl: item.rss_url ?? undefined,
    weekday,
    updateText: updateText || undefined,
    season: weekday,
    year: yearFromUpdateText(item.update_text),
    providerIds: [`mikan:${item.id}`],
    status: 'planned',
    tags: [weekday, 'Mikan', updateText].filter(Boolean),
    nextEpisode: item.episode ?? undefined,
  };
}

function mapBangumiProviderItem(item: BackendBangumiProviderItem, bangumiId: string): BangumiProvider {
  return {
    id: item.id,
    bangumiId,
    name: item.name,
    rssUrl: item.rss_url,
    homeUrl: item.home_url ?? undefined,
    releaseCount: item.release_count ?? undefined,
  };
}

function mapRelease(item: BackendReleaseItem, index = 0): Release {
  const parser = parseReleaseTitle(item.title);
  const sizeBytes = Number(item.raw?.contentLength ?? item.raw?.sizeBytes ?? 0);
  const size = Number.isFinite(sizeBytes) && sizeBytes > 0 ? `${Math.round(sizeBytes / 1024 / 1024)} MB` : '未知';

  return {
    id: item.guid ?? item.torrent_url ?? `release-${index}`,
    title: item.title,
    provider: 'Mikan',
    providerEpisode: parser.episode.toString().padStart(2, '0'),
    episode: parser.episode,
    subgroup: item.provider_id ?? extractGroup(item.title),
    resolution: extractResolution(item.title),
    publishedAt: item.published_at ?? new Date().toISOString(),
    size,
    torrentUrl: item.torrent_url ?? undefined,
    parser,
    subscriptionMatch: item.bangumi_id ? `Bangumi ${item.bangumi_id}` : undefined,
  };
}

function mapSubscription(item: BackendSubscription): Subscription {
  const keyword = item.include_keywords[0] ?? item.rss_url ?? item.name;
  const updatedAt = new Date(item.updated_at);
  const nextScanAt = Number.isNaN(updatedAt.getTime()) ? undefined : new Date(updatedAt.getTime() + 15 * 60_000).toISOString();
  const latestEpisode = item.seen_keys
    .map((key) => /e(\d+)/i.exec(key)?.[1])
    .filter(Boolean)
    .map(Number)
    .sort((a, b) => b - a)[0];

  return {
    id: String(item.id),
    bangumiTitle: item.jellyfin_series_name ?? item.name,
    bangumiId: item.bangumi_id ?? String(item.id),
    provider: 'Mikan',
    keyword,
    resolution: item.quality ?? '任意',
    subgroup: item.provider_id ?? undefined,
    rssUrl: item.rss_url ?? undefined,
    parserProfileId: item.parser_profile_id,
    destinationPath: item.download_path ?? '/downloads',
    enabled: item.enabled,
    autoDownload: item.auto_download ?? false,
    lastScanAt: item.updated_at,
    nextScanAt,
    latestEpisode,
    health: item.enabled ? 'ok' : 'warning',
    notes: item.exclude_keywords.length ? `排除关键词：${item.exclude_keywords.join(', ')}` : undefined,
  };
}

function toBackendSubscription(payload: Partial<Subscription>, mode: 'create' | 'update') {
  const name = payload.bangumiTitle ?? payload.keyword;

  return {
    ...(mode === 'create' || name !== undefined ? { name: name ?? '新订阅' } : {}),
    ...(payload.bangumiId !== undefined ? { bangumi_id: payload.bangumiId } : {}),
    ...(payload.subgroup !== undefined ? { provider_id: payload.subgroup } : {}),
    ...(payload.rssUrl !== undefined ? { rss_url: payload.rssUrl } : {}),
    ...(payload.enabled !== undefined || mode === 'create' ? { enabled: payload.enabled ?? true } : {}),
    ...(payload.autoDownload !== undefined || mode === 'create' ? { auto_download: payload.autoDownload ?? false } : {}),
    ...(payload.keyword !== undefined ? { include_keywords: payload.keyword ? [payload.keyword] : [] } : {}),
    ...(mode === 'create' ? { exclude_keywords: [] } : {}),
    ...(payload.resolution !== undefined ? { quality: payload.resolution } : {}),
    ...(payload.destinationPath !== undefined ? { download_path: payload.destinationPath } : {}),
    ...(payload.bangumiTitle !== undefined ? { jellyfin_series_name: payload.bangumiTitle } : {}),
    ...(payload.parserProfileId !== undefined || mode === 'create'
      ? { parser_profile_id: payload.parserProfileId ?? 'builtin:mikan-basic' }
      : {}),
  };
}

function mapParserProfile(profile: BackendParserProfile): ParserProfile {
  return {
    id: profile.id,
    name: profile.name,
    pattern: profile.description,
    namingTemplate: '{title} - S{season:00}E{episode:00}',
    seasonFormat: profile.id.includes('sxe') ? 'sxe' : 'absolute-episode',
    episodePadding: 2,
    sampleTitle: profile.id.includes('sxe')
      ? '[SubsPlease] 示例番剧 S02E03 [1080p]'
      : '[ANi] 示例番剧 - 10 [1080P][CHT][MP4]',
    enabled: true,
  };
}

function mapParserResult(response: BackendParserTestResponse): ParserResult {
  if (!response.success || !response.parsed) {
    throw new ApiError(response.error ?? '解析失败');
  }

  const parsed = response.parsed;
  const season = parsed.season ?? 1;
  const episode = parsed.episode ?? 1;
  const normalizedTitle = parsed.title;

  return {
    title: parsed.title,
    season,
    episode,
    normalizedTitle,
    confidence: parsed.episode ? 0.84 : 0.48,
    jellyfinPath: `/media/anime/${normalizedTitle}/Season ${season.toString().padStart(2, '0')}/${normalizedTitle} - S${season
      .toString()
      .padStart(2, '0')}E${episode.toString().padStart(2, '0')}.mkv`,
    warnings: parsed.episode ? [] : ['解析器未返回集数'],
  };
}

function mapEvent(event: BackendEventLog): LogEvent {
  const level = event.level === 'error' ? 'error' : event.level === 'warning' || event.level === 'warn' ? 'warning' : 'info';
  return {
    id: String(event.id),
    level,
    source: event.event_type,
    message: event.message,
    occurredAt: event.created_at,
    context: Object.keys(event.data).length ? JSON.stringify(event.data) : undefined,
  };
}

function mapSettings(validation: BackendConfigValidation): AppSettings {
  const settings = validation.settings;
  const pollingSeconds = Number(settings.polling_interval_seconds ?? 900);

  return {
    source: {
      providerBaseUrl: safeText(settings.source_base_url, 'https://mikanani.me'),
      refreshMinutes: Math.max(1, Math.round(pollingSeconds / 60)),
      allowAdult: false,
      userAgent: 'anime-rss-jellyfin/0.1',
    },
    qbittorrent: {
      url: safeText(settings.qbittorrent_base_url, 'http://localhost:8080'),
      username: 'admin',
      category: 'anime-rss',
      paused: false,
      savePath: safeText(settings.downloads_path, '/downloads'),
    },
    jellyfin: {
      libraryPath: safeText(settings.jellyfin_library_path, '/media/anime'),
      collectionName: 'Anime',
      metadataLanguage: 'zh-CN',
      scanAfterImport: false,
    },
    parser: {
      defaultProfileId: 'builtin:mikan-basic',
      strictSeason: true,
      destinationTemplate: '{library}/{title}/Season {season:00}',
    },
  };
}

function mapValidation(validation: BackendConfigValidation): SettingsValidation {
  const issueChecks = validation.issues.map((issue, index) => ({
    id: `issue-${index}`,
    label: 'Configuration',
    status: 'warn' as const,
    message: issue,
  }));

  return {
    valid: validation.valid,
    checks: [
      {
        id: 'backend',
        label: '后端 API',
        status: 'pass',
        message: 'FastAPI 后端已通过认证配置校验。',
      },
      ...issueChecks,
    ],
  };
}

function emptyDashboard(health: ServiceHealth[], subscriptions: Subscription[], events: LogEvent[]): DashboardSummary {
  return {
    totalSubscriptions: subscriptions.length,
    activeSubscriptions: subscriptions.filter((subscription) => subscription.enabled).length,
    trackedBangumi: new Set(subscriptions.map((subscription) => subscription.bangumiId)).size,
    pendingDownloads: 0,
    importing: 0,
    failedImports: events.filter((event) => event.level === 'error').length,
    diskFreeGb: 0,
    latestReleaseAt: events[0]?.occurredAt,
    health,
    queue: [],
    recentEvents: events.slice(0, 5),
  };
}

function mapEpisodeRow(item: BackendEpisodeRow): EpisodeRow {
  return {
    season: item.season,
    episode: item.episode,
    status: item.status as EpisodeRow['status'],
    torrentHash: item.torrent_hash ?? undefined,
    progress: item.progress ?? undefined,
    title: item.title ?? undefined,
  };
}

export const api = {
  async login(password: string): Promise<AdminSession> {
    const response = await request<BackendAuthStatus>('/api/auth/login', {
      method: 'POST',
      body: jsonBody({ password }),
    });
    return authSession(response);
  },

  async logout(): Promise<void> {
    await request<void>('/api/auth/logout', { method: 'POST' });
  },

  async me(): Promise<AdminSession> {
    return authSession(await request<BackendAuthStatus>('/api/auth/me'));
  },

  async getDashboardSummary(): Promise<DashboardSummary> {
    const [healthResult, subscriptionsResult, eventsResult] = await Promise.allSettled([
      api.getHealth(),
      api.getSubscriptions(),
      api.getLogEvents(),
    ]);

    if (healthResult.status === 'rejected' && subscriptionsResult.status === 'rejected' && eventsResult.status === 'rejected') {
      throw healthResult.reason;
    }

    return emptyDashboard(
      healthResult.status === 'fulfilled' ? healthResult.value : [],
      subscriptionsResult.status === 'fulfilled' ? subscriptionsResult.value : [],
      eventsResult.status === 'fulfilled' ? eventsResult.value : [],
    );
  },

  async getHealth(): Promise<ServiceHealth[]> {
    const checkedAt = new Date().toISOString();
    await request<{ status: string }>('/api/health');
    const validation = await request<BackendConfigValidation>('/api/config/validate');

    return [
      {
        id: 'backend',
        name: '后端 API',
        status: 'online',
        detail: 'FastAPI 健康检查通过',
        checkedAt,
      },
      {
        id: 'config',
        name: '配置',
        status: validation.valid ? 'online' : 'degraded',
        detail: validation.valid ? '必需配置已填写' : validation.issues.join('; '),
        checkedAt,
      },
    ];
  },

  async getBangumiCatalog(force = false): Promise<Bangumi[]> {
    const cached = readCatalogCache();
    if (!force && cached) {
      return cached;
    }
    const catalog = (await request<BackendBangumiCatalogItem[]>('/api/source/catalog')).map(mapBangumiCatalogItem);
    writeCatalogCache(catalog);
    return catalog;
  },

  async searchBangumiCatalog(keyword: string): Promise<Bangumi[]> {
    const params = new URLSearchParams({ q: keyword });
    return (await request<BackendBangumiCatalogItem[]>(`/api/source/search?${params.toString()}`)).map(mapBangumiCatalogItem);
  },

  async getBangumiProviders(bangumiId: string): Promise<BangumiProvider[]> {
    const providers = await request<BackendBangumiProviderItem[]>(`/api/source/bangumi/${encodeURIComponent(bangumiId)}/providers`);
    return providers.map((provider) => mapBangumiProviderItem(provider, bangumiId));
  },

  async previewBangumiProvider(bangumiId: string, providerId?: string, providerName?: string): Promise<ProviderPreview> {
    const params = new URLSearchParams({ limit: '8' });
    if (providerId) {
      params.set('provider_id', providerId);
    }
    const preview = await request<BackendBangumiPreview>(
      `/api/source/bangumi/${encodeURIComponent(bangumiId)}/preview?${params.toString()}`,
    );
    const releases = (preview.releases ?? []).map(mapRelease);
    const providerKeyword = providerName ?? providerId ?? bangumiId;

    return {
      bangumiId,
      providerId,
      provider: 'Mikan',
      providerName: providerName ?? '全部字幕组',
      providerKeyword,
      feedUrl: safeText(preview.provider_rss_url, safeText(preview.bangumi_rss_url, safeText(preview.classic_rss_url, 'RSS/Classic'))),
      releases,
      jellyfinPath: previewJellyfinPath(releases, bangumiId),
      parserProfileId: 'builtin:mikan-basic',
      warnings: releases.length ? [] : ['当前提供商最近没有可预览发布'],
    };
  },

  async getSubscriptions(): Promise<Subscription[]> {
    return (await request<BackendSubscription[]>('/api/subscriptions')).map(mapSubscription);
  },

  async createSubscription(payload: Partial<Subscription>): Promise<Subscription> {
    return mapSubscription(
      await request<BackendSubscription>('/api/subscriptions', {
        method: 'POST',
        body: jsonBody(toBackendSubscription(payload, 'create')),
      }),
    );
  },

  async updateSubscription(id: string, payload: Partial<Subscription>): Promise<Subscription> {
    return mapSubscription(
      await request<BackendSubscription>(`/api/subscriptions/${encodeURIComponent(id)}`, {
        method: 'PUT',
        body: jsonBody(toBackendSubscription(payload, 'update')),
      }),
    );
  },

  async deleteSubscription(id: string, deleteEpisodes?: boolean): Promise<void> {
    const params = deleteEpisodes ? `?delete_episodes=true` : '';
    await request<void>(`/api/subscriptions/${encodeURIComponent(id)}${params}`, {
      method: 'DELETE',
    });
  },

  async scanSubscriptionNow(id: string): Promise<Subscription> {
    await request<BackendScanNow>(`/api/subscriptions/${encodeURIComponent(id)}/scan-now`, {
      method: 'POST',
    });
    const subscription = mapSubscription(await request<BackendSubscription>(`/api/subscriptions/${encodeURIComponent(id)}`));
    return {
      ...subscription,
      lastScanAt: new Date().toISOString(),
    };
  },

  async getSubscriptionEpisodes(id: string): Promise<EpisodeRow[]> {
    return (await request<BackendEpisodeRow[]>(`/api/subscriptions/${encodeURIComponent(id)}/episodes`)).map(mapEpisodeRow);
  },

  async pushEpisodeImport(id: string, season: number, episode: number): Promise<BackendEpisodePushResponse> {
    return await request<BackendEpisodePushResponse>(
      `/api/subscriptions/${encodeURIComponent(id)}/episodes/${season}/${episode}/import`,
      { method: 'POST' },
    );
  },

  async pushEpisodeDownload(id: string, season: number, episode: number): Promise<BackendEpisodePushResponse> {
    return await request<BackendEpisodePushResponse>(
      `/api/subscriptions/${encodeURIComponent(id)}/episodes/${season}/${episode}/download`,
      { method: 'POST' },
    );
  },

  async getParserProfiles(): Promise<ParserProfile[]> {
    return (await request<BackendParserProfile[]>('/api/parser-profiles')).map(mapParserProfile);
  },

  async testParserProfile(payload: ParserTestRequest): Promise<ParserResult> {
    return mapParserResult(
      await request<BackendParserTestResponse>('/api/parser-profiles/test', {
        method: 'POST',
        body: jsonBody({ profile_id: payload.profileId, title: payload.sampleTitle }),
      }),
    );
  },

  async getSettings(): Promise<AppSettings> {
    return mapSettings(await request<BackendConfigValidation>('/api/config/validate'));
  },

  async saveSettings(payload: AppSettings): Promise<AppSettings> {
    return payload;
  },

  async validateSettings(_payload: AppSettings): Promise<SettingsValidation> {
    return mapValidation(await request<BackendConfigValidation>('/api/config/validate'));
  },

  async getLogEvents(): Promise<LogEvent[]> {
    return (await request<BackendEventLog[]>('/api/events')).map(mapEvent);
  },
};
