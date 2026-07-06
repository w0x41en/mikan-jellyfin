import { afterEach, beforeEach, expect, test, vi } from 'vitest';
import { api, clearCatalogCache } from './client';

function jsonResponse(body: unknown) {
  return {
    ok: true,
    status: 200,
    json: async () => body,
  } as Response;
}

beforeEach(() => {
  clearCatalogCache();
  localStorage.clear();
});

afterEach(() => {
  vi.restoreAllMocks();
});

test('preview keeps CJK series title instead of falling back to Unknown Show', async () => {
  const title = '[ANi]  女神「异世界转生想成为什么」我「勇者的肋骨」 - 09 [1080P][Baha][WEB-DL][AAC AVC][CHT][MP4]';
  vi.spyOn(globalThis, 'fetch').mockResolvedValue(
    jsonResponse({
      provider_rss_url: 'https://mikan.example/RSS/Bangumi?bangumiId=3940&subgroupid=583',
      releases: [
        {
          title,
          torrent_url: 'https://mikan.example/Download/abc.torrent',
          guid: 'abc',
          published_at: '2026-06-03T02:11:41.887852',
          bangumi_id: '3940',
          provider_id: '583',
          raw: { contentLength: 774268544 },
        },
      ],
    }),
  );

  const preview = await api.previewBangumiProvider('3940', '583', 'ANi');
  const release = preview.releases[0];

  expect(release.episode).toBe(9);
  expect(release.parser.normalizedTitle).toContain('女神');
  expect(release.parser.normalizedTitle).not.toBe('Unknown Show');
  expect(release.parser.jellyfinPath).toContain('女神');
  // real feed pubDate is preserved, not "now"
  expect(release.publishedAt).toBe('2026-06-03T02:11:41.887852');
});

test('catalog cache reuses the last fetch on re-entry and force bypasses it', async () => {
  const fetchMock = vi.spyOn(globalThis, 'fetch').mockResolvedValue(
    jsonResponse([{ id: '1', title: '测试番剧', weekday: '星期一' }]),
  );

  await api.getBangumiCatalog();
  await api.getBangumiCatalog(); // re-entry within TTL: served from cache
  expect(fetchMock).toHaveBeenCalledTimes(1);

  await api.getBangumiCatalog(true); // force: live fetch
  expect(fetchMock).toHaveBeenCalledTimes(2);
});
