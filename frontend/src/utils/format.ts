export function formatDateTime(value?: string) {
  if (!value) {
    return '从未';
  }

  const date = new Date(value);
  if (Number.isNaN(date.getTime())) {
    return value;
  }

  return new Intl.DateTimeFormat('zh-CN', {
    month: 'short',
    day: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  }).format(date);
}

export function formatRelative(value?: string) {
  if (!value) {
    return '从未';
  }

  const date = new Date(value);
  const diffMs = Date.now() - date.getTime();

  if (Number.isNaN(diffMs)) {
    return value;
  }

  const absoluteMinutes = Math.round(Math.abs(diffMs) / 60_000);
  const suffix = diffMs >= 0 ? '前' : '后';

  if (absoluteMinutes < 1) {
    return '刚刚';
  }

  if (absoluteMinutes < 60) {
    return `${absoluteMinutes} 分钟${suffix}`;
  }

  const hours = Math.round(absoluteMinutes / 60);
  if (hours < 24) {
    return `${hours} 小时${suffix}`;
  }

  return `${Math.round(hours / 24)} 天${suffix}`;
}

export function percent(value: number) {
  return `${Math.round(value * 100)}%`;
}
