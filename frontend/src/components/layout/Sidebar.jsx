import { NavLink } from 'react-router-dom';
import {
  LayoutDashboard,
  Files,
  MessageSquareText,
  History,
  Settings,
  LogOut,
  BookOpen,
} from 'lucide-react';
import { cn } from '../../lib/cn';
import { APP_NAME } from '../../lib/config';
import { useAuthStore } from '../../store/authStore';

const navItems = [
  { to: '/app', label: 'Dashboard', icon: LayoutDashboard, end: true },
  { to: '/app/documents', label: 'Documents', icon: Files },
  { to: '/app/chat', label: 'Chat', icon: MessageSquareText },
  { to: '/app/conversations', label: 'History', icon: History },
  { to: '/app/settings', label: 'Settings', icon: Settings },
];

export default function Sidebar({ knowledgeBaseName, onNavigate }) {
  const user = useAuthStore((state) => state.user);
  const logout = useAuthStore((state) => state.logout);

  const initials = (user?.full_name || user?.email || 'U')
    .split(/[\s@._-]+/)
    .filter(Boolean)
    .slice(0, 2)
    .map((part) => part[0].toUpperCase())
    .join('');

  return (
    <aside className="flex h-full w-full flex-col border-r border-slate-200 bg-white">
      <div className="flex h-16 items-center gap-3 border-b border-slate-100 px-5">
        <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-slate-900 text-white">
          <MessageSquareText className="h-5 w-5" aria-hidden="true" />
        </div>
        <div className="min-w-0">
          <p className="truncate text-sm font-semibold text-slate-900">{APP_NAME}</p>
          <p className="truncate text-xs text-slate-500">Knowledge workspace</p>
        </div>
      </div>

      <div className="px-4 py-4">
        <div className="rounded-lg border border-slate-200 bg-slate-50 px-3 py-2.5">
          <p className="flex items-center gap-2 text-[11px] font-medium uppercase tracking-[0.14em] text-slate-500">
            <BookOpen className="h-3.5 w-3.5" aria-hidden="true" />
            Workspace
          </p>
          <p className="mt-1 truncate text-sm font-medium text-slate-900">
            {knowledgeBaseName || 'Loading workspace…'}
          </p>
        </div>
      </div>

      <nav className="flex-1 space-y-1 px-3" aria-label="Main navigation">
        {navItems.map((item) => {
          const Icon = item.icon;
          return (
            <NavLink
              key={item.to}
              to={item.to}
              end={item.end}
              onClick={onNavigate}
              className={({ isActive }) =>
                cn(
                  'flex items-center gap-3 rounded-lg px-3 py-2.5 text-sm font-medium transition-colors',
                  isActive
                    ? 'bg-slate-100 text-slate-900'
                    : 'text-slate-600 hover:bg-slate-50 hover:text-slate-900',
                )
              }
            >
              <Icon className="h-4.5 w-4.5 flex-none" aria-hidden="true" />
              <span>{item.label}</span>
            </NavLink>
          );
        })}
      </nav>

      <div className="border-t border-slate-100 p-4">
        <div className="flex items-center gap-3 rounded-lg px-2 py-2">
          <div className="flex h-9 w-9 flex-none items-center justify-center rounded-full bg-slate-100 text-sm font-semibold text-slate-700 ring-1 ring-slate-200">
            {initials || 'U'}
          </div>
          <div className="min-w-0 flex-1">
            <p className="truncate text-sm font-medium text-slate-900">
              {user?.full_name || 'Account'}
            </p>
            <p className="truncate text-xs text-slate-500">{user?.email}</p>
          </div>
        </div>
        <button
          type="button"
          onClick={logout}
          className="mt-2 flex w-full items-center gap-3 rounded-lg px-3 py-2.5 text-sm font-medium text-slate-600 transition-colors hover:bg-slate-50 hover:text-slate-900"
        >
          <LogOut className="h-4.5 w-4.5" aria-hidden="true" />
          Sign out
        </button>
      </div>
    </aside>
  );
}
