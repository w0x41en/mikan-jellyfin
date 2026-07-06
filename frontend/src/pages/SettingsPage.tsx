import { RefreshCw, Save, ShieldCheck } from 'lucide-react';
import { useEffect, useState } from 'react';
import { api } from '../api/client';
import type { AppSettings, SettingsValidation } from '../api/types';
import { DataState } from '../components/DataState';
import { PageHeader } from '../components/PageHeader';
import { StatusPill } from '../components/StatusPill';
import { useAsyncData } from '../hooks/useAsyncData';
import { validationStatusLabel } from '../utils/labels';

function validationTone(status: SettingsValidation['checks'][number]['status']) {
  if (status === 'pass') {
    return 'good';
  }
  if (status === 'warn') {
    return 'warn';
  }
  return 'bad';
}

const emptySettings: AppSettings = {
  source: { providerBaseUrl: '', refreshMinutes: 15, allowAdult: false, userAgent: '' },
  qbittorrent: { url: '', username: '', category: '', paused: false, savePath: '' },
  jellyfin: { libraryPath: '', collectionName: '', metadataLanguage: '', scanAfterImport: false },
  parser: { defaultProfileId: '', strictSeason: false, destinationTemplate: '' },
};

const emptyValidation: SettingsValidation = { valid: false, checks: [] };

export function SettingsPage() {
  const loaded = useAsyncData<AppSettings>({
    load: api.getSettings,
    initial: emptySettings,
  });
  const [settings, setSettings] = useState<AppSettings>(emptySettings);
  const [validation, setValidation] = useState<SettingsValidation>(emptyValidation);
  const [saving, setSaving] = useState(false);
  const [message, setMessage] = useState<string>();

  useEffect(() => {
    setSettings(loaded.data);
  }, [loaded.data]);

  function updateSection<K extends keyof AppSettings>(section: K, patch: Partial<AppSettings[K]>) {
    setSettings((current) => ({
      ...current,
      [section]: {
        ...current[section],
        ...patch,
      },
    }));
  }

  async function validate() {
    setMessage(undefined);
    try {
      const response = await api.validateSettings(settings);
      setValidation(response);
      setMessage(response.valid ? '校验通过。' : '校验完成，有需要处理的项目。');
    } catch {
      setMessage('校验请求失败，请检查后端连接。');
    }
  }

  async function save() {
    setSaving(true);
    setMessage(undefined);
    try {
      const response = await api.saveSettings(settings);
      setSettings(response);
      setMessage('设置已保存。');
    } catch {
      setMessage('后端可用前，设置暂存于本地。');
    } finally {
      setSaving(false);
    }
  }

  return (
    <section className="page-stack">
      <PageHeader
        eyebrow="配置"
        title="设置"
        actions={
          <>
            <button className="secondary-button" type="button" onClick={() => void loaded.refresh()}>
              <RefreshCw size={16} />
              重新加载
            </button>
            <button className="primary-button" type="button" onClick={() => void save()}>
              <Save size={16} />
              {saving ? '保存中' : '保存'}
            </button>
          </>
        }
      />

      <DataState loading={loaded.loading} error={loaded.error} onRetry={() => void loaded.refresh()}>
        <div className="settings-layout">
          <section className="panel">
            <div className="panel-heading">
              <div>
                <h2>RSS 源</h2>
              </div>
            </div>
            <div className="form-grid form-grid--two">
              <label className="field">
                <span>源基础 URL</span>
                <input value={settings.source.providerBaseUrl} onChange={(event) => updateSection('source', { providerBaseUrl: event.target.value })} />
              </label>
              <label className="field">
                <span>刷新间隔（分钟）</span>
                <input
                  min={5}
                  type="number"
                  value={settings.source.refreshMinutes}
                  onChange={(event) => updateSection('source', { refreshMinutes: Number(event.target.value) })}
                />
              </label>
              <label className="field">
                <span>User agent</span>
                <input value={settings.source.userAgent} onChange={(event) => updateSection('source', { userAgent: event.target.value })} />
              </label>
              <label className="check-row">
                <input
                  checked={settings.source.allowAdult}
                  type="checkbox"
                  onChange={(event) => updateSection('source', { allowAdult: event.target.checked })}
                />
                <span>允许成人向条目</span>
              </label>
            </div>
          </section>

          <section className="panel">
            <div className="panel-heading">
              <div>
                <h2>qBittorrent</h2>
              </div>
            </div>
            <div className="form-grid form-grid--two">
              <label className="field">
                <span>URL</span>
                <input value={settings.qbittorrent.url} onChange={(event) => updateSection('qbittorrent', { url: event.target.value })} />
              </label>
              <label className="field">
                <span>用户名</span>
                <input value={settings.qbittorrent.username} onChange={(event) => updateSection('qbittorrent', { username: event.target.value })} />
              </label>
              <label className="field">
                <span>分类</span>
                <input value={settings.qbittorrent.category} onChange={(event) => updateSection('qbittorrent', { category: event.target.value })} />
              </label>
              <label className="field">
                <span>保存路径</span>
                <input value={settings.qbittorrent.savePath} onChange={(event) => updateSection('qbittorrent', { savePath: event.target.value })} />
              </label>
              <label className="check-row">
                <input
                  checked={settings.qbittorrent.paused}
                  type="checkbox"
                  onChange={(event) => updateSection('qbittorrent', { paused: event.target.checked })}
                />
                <span>添加种子后暂停</span>
              </label>
            </div>
          </section>

          <section className="panel">
            <div className="panel-heading">
              <div>
                <h2>Jellyfin 与解析器</h2>
              </div>
            </div>
            <div className="form-grid form-grid--two">
              <label className="field">
                <span>媒体库路径</span>
                <input value={settings.jellyfin.libraryPath} onChange={(event) => updateSection('jellyfin', { libraryPath: event.target.value })} />
              </label>
              <label className="field">
                <span>合集名称</span>
                <input value={settings.jellyfin.collectionName} onChange={(event) => updateSection('jellyfin', { collectionName: event.target.value })} />
              </label>
              <label className="field">
                <span>元数据语言</span>
                <input
                  value={settings.jellyfin.metadataLanguage}
                  onChange={(event) => updateSection('jellyfin', { metadataLanguage: event.target.value })}
                />
              </label>
              <label className="field">
                <span>默认解析器</span>
                <input value={settings.parser.defaultProfileId} onChange={(event) => updateSection('parser', { defaultProfileId: event.target.value })} />
              </label>
              <label className="field full-width">
                <span>目标路径模板</span>
                <input
                  value={settings.parser.destinationTemplate}
                  onChange={(event) => updateSection('parser', { destinationTemplate: event.target.value })}
                />
              </label>
              <label className="check-row">
                <input
                  checked={settings.jellyfin.scanAfterImport}
                  type="checkbox"
                  onChange={(event) => updateSection('jellyfin', { scanAfterImport: event.target.checked })}
                />
                <span>入库后扫描媒体库</span>
              </label>
              <label className="check-row">
                <input
                  checked={settings.parser.strictSeason}
                  type="checkbox"
                  onChange={(event) => updateSection('parser', { strictSeason: event.target.checked })}
                />
                <span>要求季度映射</span>
              </label>
            </div>
          </section>

          <section className="panel validation-panel">
            <div className="panel-heading">
              <div>
                <h2>配置校验</h2>
                <p>{message ?? '启用自动化前先运行检查。'}</p>
              </div>
              <button className="secondary-button" type="button" onClick={() => void validate()}>
                <ShieldCheck size={16} />
                校验
              </button>
            </div>
            <div className="validation-list">
              {validation.checks.map((check) => (
                <div className="validation-row" key={check.id}>
                  <StatusPill tone={validationTone(check.status)}>{validationStatusLabel(check.status)}</StatusPill>
                  <div>
                    <strong>{check.label}</strong>
                    <span>{check.message}</span>
                  </div>
                </div>
              ))}
            </div>
          </section>
        </div>
      </DataState>
    </section>
  );
}
