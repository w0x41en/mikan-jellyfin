import { Play, RefreshCw } from 'lucide-react';
import { useState } from 'react';
import { api } from '../api/client';
import type { ParserProfile, ParserResult } from '../api/types';
import { DataState } from '../components/DataState';
import { PageHeader } from '../components/PageHeader';
import { StatusPill } from '../components/StatusPill';
import { useAsyncData } from '../hooks/useAsyncData';
import { percent } from '../utils/format';

export function ParserProfilesPage() {
  const profiles = useAsyncData<ParserProfile[]>({
    load: api.getParserProfiles,
    initial: [],
  });
  const [selectedId, setSelectedId] = useState<string>();
  const selected = profiles.data.find((profile) => profile.id === selectedId) ?? profiles.data[0];
  const [sampleTitle, setSampleTitle] = useState(selected?.sampleTitle ?? '');
  const [result, setResult] = useState<ParserResult | undefined>(selected?.lastTest);
  const [testing, setTesting] = useState(false);
  const [testError, setTestError] = useState<string>();

  async function testProfile() {
    if (!selected) {
      return;
    }

    setTesting(true);
    setTestError(undefined);
    try {
      const response = await api.testParserProfile({
        profileId: selected.id,
        sampleTitle: sampleTitle || selected.sampleTitle,
      });
      setResult(response);
    } catch (caught) {
      setTestError(caught instanceof Error ? caught.message : '解析测试失败');
    } finally {
      setTesting(false);
    }
  }

  function select(profile: ParserProfile) {
    setSelectedId(profile.id);
    setSampleTitle(profile.sampleTitle);
    setResult(profile.lastTest);
    setTestError(undefined);
  }

  return (
    <section className="page-stack">
      <PageHeader
        eyebrow="解析"
        title="解析规则"
        actions={
          <button className="secondary-button" type="button" onClick={() => void profiles.refresh()}>
            <RefreshCw size={16} />
            刷新
          </button>
        }
      />

      <DataState
        loading={profiles.loading}
        error={profiles.error}
        empty={profiles.data.length === 0}
        emptyTitle="暂无解析规则"
        emptyMessage="后端还没有返回任何解析规则。"
        onRetry={() => void profiles.refresh()}
      >
        <div className="layout-grid layout-grid--parser">
          <section className="panel profile-list">
            {profiles.data.map((profile) => (
              <button
                className={selected?.id === profile.id ? 'profile-row profile-row--active' : 'profile-row'}
                key={profile.id}
                type="button"
                onClick={() => select(profile)}
              >
                <div>
                  <strong>{profile.name}</strong>
                  <span>{profile.namingTemplate}</span>
                </div>
                <StatusPill tone={profile.enabled ? 'good' : 'neutral'}>{profile.enabled ? '已启用' : '已停用'}</StatusPill>
              </button>
            ))}
          </section>

          <section className="panel">
            <div className="panel-heading">
              <div>
                <h2>{selected?.name ?? '解析规则'}</h2>
                <p>{selected?.seasonFormat ?? '季度格式'}</p>
              </div>
            </div>

            {selected ? (
              <div className="parser-workbench">
                <label className="field">
                  <span>匹配规则</span>
                  <textarea readOnly rows={4} value={selected.pattern} />
                </label>
                <label className="field">
                  <span>示例标题</span>
                  <textarea rows={4} value={sampleTitle} onChange={(event) => setSampleTitle(event.target.value)} />
                </label>
                <button className="primary-button" type="button" onClick={() => void testProfile()}>
                  <Play size={16} className={testing ? 'spin-slow' : ''} />
                  测试解析
                </button>

                {result ? (
                  <div className="result-grid">
                    <div>
                      <span className="label">规范标题</span>
                      <strong>{result.normalizedTitle}</strong>
                    </div>
                    <div>
                      <span className="label">集数</span>
                      <strong>
                        S{result.season.toString().padStart(2, '0')}E{result.episode.toString().padStart(2, '0')}
                      </strong>
                    </div>
                    <div>
                      <span className="label">置信度</span>
                      <strong>{percent(result.confidence)}</strong>
                    </div>
                    <div>
                      <span className="label">Jellyfin 路径</span>
                      <strong className="path-cell">{result.jellyfinPath}</strong>
                    </div>
                  </div>
                ) : null}

                {testError ? (
                  <div className="state-box state-box--error" role="alert">
                    <strong>解析测试失败</strong>
                    <p>{testError}</p>
                  </div>
                ) : null}
              </div>
            ) : null}
          </section>
        </div>
      </DataState>
    </section>
  );
}
