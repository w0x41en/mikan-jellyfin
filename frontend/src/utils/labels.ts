import type { BangumiStatus, LogLevel, ProviderName, QueueStatus, ServiceStatus, SubscriptionHealth, ValidationStatus } from '../api/types';

const serviceStatusLabels: Record<ServiceStatus, string> = {
  online: '在线',
  degraded: '异常',
  offline: '离线',
};

const queueStatusLabels: Record<QueueStatus, string> = {
  downloading: '下载中',
  importing: '入库中',
  seeding: '做种中',
  failed: '失败',
  queued: '排队中',
};

const logLevelLabels: Record<LogLevel, string> = {
  info: '信息',
  warning: '警告',
  error: '错误',
};

const subscriptionHealthLabels: Record<SubscriptionHealth, string> = {
  ok: '正常',
  warning: '需注意',
  error: '异常',
};

const bangumiStatusLabels: Record<BangumiStatus, string> = {
  watching: '追番中',
  planned: '计划中',
  archived: '已归档',
};

const validationStatusLabels: Record<ValidationStatus, string> = {
  pass: '通过',
  warn: '注意',
  fail: '失败',
};

const providerLabels: Record<ProviderName, string> = {
  Mikan: 'Mikan',
  Bangumi: 'Bangumi',
  'Custom RSS': '自定义 RSS',
};

const sourceLabels: Record<string, string> = {
  scheduler: '调度器',
  parser: '解析器',
  qbittorrent: 'qBittorrent',
  importer: '入库器',
  source: 'RSS 源',
  backend: '后端',
  config: '配置',
};

export function serviceStatusLabel(status: ServiceStatus) {
  return serviceStatusLabels[status];
}

export function queueStatusLabel(status: QueueStatus) {
  return queueStatusLabels[status];
}

export function logLevelLabel(level: LogLevel) {
  return logLevelLabels[level];
}

export function subscriptionHealthLabel(health: SubscriptionHealth) {
  return subscriptionHealthLabels[health];
}

export function bangumiStatusLabel(status: BangumiStatus) {
  return bangumiStatusLabels[status];
}

export function validationStatusLabel(status: ValidationStatus) {
  return validationStatusLabels[status];
}

export function providerLabel(provider: ProviderName) {
  return providerLabels[provider];
}

export function sourceLabel(source: string) {
  return sourceLabels[source] ?? source;
}
