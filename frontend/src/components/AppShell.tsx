import {
  Activity,
  Bell,
  BookOpen,
  FileText,
  Gauge,
  ListChecks,
  LogOut,
  Menu,
  RefreshCw,
  Search,
  Settings,
  SlidersHorizontal,
  User,
  X,
} from 'lucide-react';
import type { ComponentType, ReactNode } from 'react';
import { useState } from 'react';
import { api } from '../api/client';
import type { AdminSession, ServiceHealth } from '../api/types';
import { useAsyncData } from '../hooks/useAsyncData';
import { SystemHealth } from './SystemHealth';

export type PageId =
  | 'dashboard'
  | 'catalog'
  | 'subscriptions'
  | 'parser'
  | 'settings'
  | 'logs';

interface NavItem {
  id: PageId;
  label: string;
  icon: ComponentType<{ size?: number; strokeWidth?: number }>;
}

interface NavGroup {
  label: string;
  items: NavItem[];
}

export const navGroups: NavGroup[] = [
  {
    label: '概览',
    items: [
      { id: 'dashboard', label: '总览', icon: Gauge },
      { id: 'catalog', label: '番剧目录', icon: BookOpen },
    ],
  },
  {
    label: '自动化',
    items: [
      { id: 'subscriptions', label: '订阅管理', icon: ListChecks },
      { id: 'parser', label: '解析规则', icon: SlidersHorizontal },
    ],
  },
  {
    label: '系统',
    items: [
      { id: 'settings', label: '设置', icon: Settings },
      { id: 'logs', label: '日志', icon: FileText },
    ],
  },
];

export const navItems: NavItem[] = navGroups.flatMap((group) => group.items);

interface AppShellProps {
  activePage: PageId;
  session: AdminSession;
  onNavigate: (page: PageId) => void;
  onLogout: () => void;
  children: ReactNode;
}

export function AppShell({ activePage, session, onNavigate, onLogout, children }: AppShellProps) {
  const [navOpen, setNavOpen] = useState(false);
  const activeLabel = navItems.find((item) => item.id === activePage)?.label ?? '总览';
  const health = useAsyncData<ServiceHealth[]>({
    load: api.getHealth,
    initial: [],
  });

  function selectPage(page: PageId) {
    onNavigate(page);
    setNavOpen(false);
  }

  return (
    <div className="app-shell">
      <aside className={`sidebar ${navOpen ? 'sidebar--open' : ''}`} aria-label="主导航">
        <div className="brand-block">
          <div className="brand-mark">
            <Activity size={22} />
          </div>
          <div>
            <strong>Anime RSS</strong>
            <span>Jellyfin 运维</span>
          </div>
          <button className="icon-button mobile-only" type="button" onClick={() => setNavOpen(false)} aria-label="关闭菜单">
            <X size={18} />
          </button>
        </div>

        <nav className="nav-list">
          {navGroups.map((group) => (
            <div key={group.label}>
              <p className="nav-group-label">{group.label}</p>
              {group.items.map((item) => {
                const Icon = item.icon;
                return (
                  <button
                    className={item.id === activePage ? 'nav-item nav-item--active' : 'nav-item'}
                    key={item.id}
                    type="button"
                    onClick={() => selectPage(item.id)}
                  >
                    <Icon size={18} />
                    <span>{item.label}</span>
                  </button>
                );
              })}
            </div>
          ))}
        </nav>

        <div className="sidebar-footer">
          <span className="sidebar-user-avatar">
            <User size={17} />
          </span>
          <div className="sidebar-user-meta">
            <strong>{session.demo ? '演示管理员' : session.user?.name ?? '管理员'}</strong>
            <span>{session.demo ? '演示会话' : '管理员'}</span>
          </div>
        </div>
      </aside>

      <div className="workspace">
        <header className="topbar">
          <div className="topbar-title">
            <button className="icon-button mobile-only" type="button" onClick={() => setNavOpen(true)} aria-label="打开菜单">
              <Menu size={20} />
            </button>
            <div>
              <strong>{activeLabel}</strong>
            </div>
          </div>

          <div className="topbar-actions">
            <SystemHealth services={health.data} />
            <button className="icon-button" type="button" onClick={() => void health.refresh()} aria-label="刷新健康状态">
              <RefreshCw size={18} />
            </button>
            <button className="icon-button" type="button" aria-label="搜索发布">
              <Search size={18} />
            </button>
            <button className="icon-button" type="button" aria-label="通知">
              <Bell size={18} />
            </button>
            <button className="logout-button" type="button" onClick={onLogout}>
              <LogOut size={17} />
              <span>退出</span>
            </button>
          </div>
        </header>

        <main className="content">
          {children}
        </main>
      </div>
    </div>
  );
}
