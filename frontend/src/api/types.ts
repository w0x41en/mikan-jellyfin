export interface AdminUser {
  name: string;
  role: 'admin';
}

export interface AdminSession {
  authenticated: boolean;
  user?: AdminUser;
  demo?: boolean;
}

export type ServiceStatus = 'online' | 'degraded' | 'offline';

export interface ServiceHealth {
  id: string;
  name: string;
  status: ServiceStatus;
  latencyMs?: number;
  detail: string;
  checkedAt: string;
}

export type QueueStatus = 'downloading' | 'importing' | 'seeding' | 'failed' | 'queued';

export interface QueueItem {
  id: string;
  title: string;
  episode: number;
  status: QueueStatus;
  progress: number;
  speed?: string;
  eta?: string;
  destinationPath: string;
}

export interface DashboardSummary {
  totalSubscriptions: number;
  activeSubscriptions: number;
  trackedBangumi: number;
  pendingDownloads: number;
  importing: number;
  failedImports: number;
  diskFreeGb: number;
  latestReleaseAt?: string;
  health: ServiceHealth[];
  queue: QueueItem[];
  recentEvents: LogEvent[];
}

export type ProviderName = 'Mikan' | 'Bangumi' | 'Custom RSS';

export interface ParserResult {
  title: string;
  season: number;
  episode: number;
  normalizedTitle: string;
  confidence: number;
  jellyfinPath: string;
  warnings: string[];
}

export interface Release {
  id: string;
  title: string;
  provider: ProviderName;
  providerEpisode?: string;
  episode?: number;
  subgroup: string;
  resolution: string;
  publishedAt: string;
  size: string;
  magnetUrl?: string;
  torrentUrl?: string;
  parser: ParserResult;
  subscriptionMatch?: string;
}

export type BangumiStatus = 'watching' | 'planned' | 'archived';

export interface Bangumi {
  id: string;
  title: string;
  coverUrl?: string;
  homeUrl?: string;
  rssUrl?: string;
  weekday?: string;
  updateText?: string;
  season: string;
  year: number;
  providerIds: string[];
  status: BangumiStatus;
  tags: string[];
  nextEpisode?: number;
  lastReleaseAt?: string;
}

export interface BangumiProvider {
  id: string;
  bangumiId: string;
  name: string;
  rssUrl: string;
  homeUrl?: string;
  releaseCount?: number;
}

export interface ProviderPreview {
  bangumiId: string;
  providerId?: string;
  provider: ProviderName;
  providerName: string;
  providerKeyword: string;
  feedUrl: string;
  releases: Release[];
  jellyfinPath: string;
  parserProfileId: string;
  warnings: string[];
}

export type SubscriptionHealth = 'ok' | 'warning' | 'error';

export interface Subscription {
  id: string;
  bangumiTitle: string;
  bangumiId: string;
  provider: ProviderName;
  keyword: string;
  resolution: string;
  subgroup?: string;
  rssUrl?: string;
  parserProfileId: string;
  destinationPath: string;
  enabled: boolean;
  autoDownload: boolean;
  lastScanAt?: string;
  nextScanAt?: string;
  latestEpisode?: number;
  health: SubscriptionHealth;
  notes?: string;
}

export interface ParserProfile {
  id: string;
  name: string;
  pattern: string;
  namingTemplate: string;
  seasonFormat: string;
  episodePadding: number;
  sampleTitle: string;
  enabled: boolean;
  lastTest?: ParserResult;
}

export interface ParserTestRequest {
  profileId: string;
  sampleTitle: string;
}

export interface SourceSettings {
  providerBaseUrl: string;
  refreshMinutes: number;
  allowAdult: boolean;
  userAgent: string;
}

export interface QBittorrentSettings {
  url: string;
  username: string;
  category: string;
  paused: boolean;
  savePath: string;
}

export interface JellyfinSettings {
  libraryPath: string;
  collectionName: string;
  metadataLanguage: string;
  scanAfterImport: boolean;
}

export interface ParserSettings {
  defaultProfileId: string;
  strictSeason: boolean;
  destinationTemplate: string;
}

export interface AppSettings {
  source: SourceSettings;
  qbittorrent: QBittorrentSettings;
  jellyfin: JellyfinSettings;
  parser: ParserSettings;
}

export type ValidationStatus = 'pass' | 'warn' | 'fail';

export interface ValidationCheck {
  id: string;
  label: string;
  status: ValidationStatus;
  message: string;
}

export interface SettingsValidation {
  valid: boolean;
  checks: ValidationCheck[];
}

export type LogLevel = 'info' | 'warning' | 'error';

export interface LogEvent {
  id: string;
  level: LogLevel;
  source: string;
  message: string;
  occurredAt: string;
  context?: string;
}

export type EpisodeStatus = 'imported' | 'downloaded_not_imported' | 'downloading' | 'not_downloaded';

export interface EpisodeRow {
  season: number;
  episode: number;
  status: EpisodeStatus;
  torrentHash?: string;
  progress?: number;
  title?: string;
}
