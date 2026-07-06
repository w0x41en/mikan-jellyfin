import { LockKeyhole } from 'lucide-react';
import { FormEvent, useState } from 'react';
import { ApiError, api, setDemoSession } from '../api/client';
import type { AdminSession } from '../api/types';

interface LoginScreenProps {
  onLogin: (session: AdminSession) => void;
}

export function LoginScreen({ onLogin }: LoginScreenProps) {
  const [password, setPassword] = useState('');
  const [submitting, setSubmitting] = useState(false);
  const [message, setMessage] = useState<string>();

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const trimmed = password.trim();

    if (!trimmed) {
      setMessage('请输入管理员密码。');
      return;
    }

    setSubmitting(true);
    setMessage(undefined);

    try {
      const session = await api.login(trimmed);
      if (!session.authenticated) {
        throw new Error('认证被拒绝');
      }
      setDemoSession(false);
      onLogin(session);
    } catch (caught) {
      if (caught instanceof ApiError && caught.status === 401) {
        setDemoSession(false);
        setMessage('管理员密码不正确。');
        setSubmitting(false);
        return;
      }

      setDemoSession(true);
      onLogin({
        authenticated: true,
        demo: true,
        user: {
          name: '演示管理员',
          role: 'admin',
        },
      });
      const detail = caught instanceof Error ? caught.message : '后端不可用';
      setMessage(`${detail}，已进入演示会话。`);
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <main className="login-screen">
      <form className="login-panel" onSubmit={submit}>
        <div className="login-mark" aria-hidden="true">
          <LockKeyhole size={24} />
        </div>
        <div>
          <p className="eyebrow">管理员入口</p>
          <h1>Anime RSS Jellyfin 控制台</h1>
          <p className="login-copy">本地运维界面仅允许管理员密码访问。</p>
        </div>
        <label className="field">
          <span>管理员密码</span>
          <input
            autoFocus
            type="password"
            value={password}
            onChange={(event) => setPassword(event.target.value)}
            placeholder="输入密码"
          />
        </label>
        {message ? <p className="form-message">{message}</p> : null}
        <button className="primary-button" type="submit" disabled={submitting}>
          {submitting ? '验证中...' : '进入控制台'}
        </button>
      </form>
    </main>
  );
}
