import { useEffect, useState } from 'react';
import { api, hasDemoSession, setDemoSession } from './api/client';
import type { AdminSession } from './api/types';
import { AppShell, type PageId } from './components/AppShell';
import { LoginScreen } from './components/LoginScreen';
import { BangumiCatalogPage } from './pages/BangumiCatalogPage';
import { DashboardPage } from './pages/DashboardPage';
import { LogsPage } from './pages/LogsPage';
import { ParserProfilesPage } from './pages/ParserProfilesPage';
import { SettingsPage } from './pages/SettingsPage';
import { SubscriptionsPage } from './pages/SubscriptionsPage';

const emptySession: AdminSession = { authenticated: false };

function renderPage(page: PageId) {
  switch (page) {
    case 'dashboard':
      return <DashboardPage />;
    case 'catalog':
      return <BangumiCatalogPage />;
    case 'subscriptions':
      return <SubscriptionsPage />;
    case 'parser':
      return <ParserProfilesPage />;
    case 'settings':
      return <SettingsPage />;
    case 'logs':
      return <LogsPage />;
    default:
      return <DashboardPage />;
  }
}

export default function App() {
  const [session, setSession] = useState<AdminSession>(emptySession);
  const [checkingSession, setCheckingSession] = useState(true);
  const [activePage, setActivePage] = useState<PageId>('dashboard');

  useEffect(() => {
    let mounted = true;

    async function loadSession() {
      try {
        const response = await api.me();
        if (mounted && response.authenticated) {
          setDemoSession(false);
          setSession(response);
        }
      } catch {
        if (mounted && hasDemoSession()) {
          setSession({
            authenticated: true,
            demo: true,
            user: {
              name: '演示管理员',
              role: 'admin',
            },
          });
        }
      } finally {
        if (mounted) {
          setCheckingSession(false);
        }
      }
    }

    void loadSession();
    return () => {
      mounted = false;
    };
  }, []);

  async function logout() {
    try {
      await api.logout();
    } catch {
      // The local session should still be cleared when the API is unavailable.
    } finally {
      setDemoSession(false);
      setSession(emptySession);
      setActivePage('dashboard');
    }
  }

  if (checkingSession) {
    return (
      <main className="boot-screen" role="status">
        <span className="spinner" />
        <strong>正在检查管理员会话</strong>
      </main>
    );
  }

  if (!session.authenticated) {
    return <LoginScreen onLogin={setSession} />;
  }

  return (
    <AppShell activePage={activePage} session={session} onNavigate={setActivePage} onLogout={() => void logout()}>
      {renderPage(activePage)}
    </AppShell>
  );
}
