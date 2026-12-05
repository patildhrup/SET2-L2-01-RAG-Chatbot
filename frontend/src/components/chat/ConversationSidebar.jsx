import { Plus, MessageSquare, Trash2, PanelLeftClose, PanelLeftOpen } from 'lucide-react';
import { cn } from '../../lib/cn';
import { formatRelativeTime, truncate } from '../../lib/format';
import Button from '../ui/Button';
import Spinner from '../ui/Spinner';

export default function ConversationSidebar({
  sessions,
  activeSessionId,
  onSelect,
  onNew,
  onDelete,
  isLoading,
  isCreating,
  collapsed = false,
  onToggleCollapse,
}) {
  return (
    <div className="flex h-full flex-col border-r border-slate-200 bg-slate-50/70">
      <div className="flex items-center justify-between gap-2 border-b border-slate-200 px-4 py-3">
        {!collapsed && (
          <h2 className="text-sm font-semibold text-slate-900">Conversations</h2>
        )}
        <div className={cn('flex items-center gap-1', collapsed && 'w-full justify-center')}>
          <button
            type="button"
            onClick={onToggleCollapse}
            className="hidden rounded-lg p-2 text-slate-500 hover:bg-slate-200/70 hover:text-slate-900 lg:inline-flex"
            aria-label={collapsed ? 'Expand conversation list' : 'Collapse conversation list'}
            title={collapsed ? 'Expand' : 'Collapse'}
          >
            {collapsed ? <PanelLeftOpen className="h-4 w-4" /> : <PanelLeftClose className="h-4 w-4" />}
          </button>
          {!collapsed && (
            <Button
              type="button"
              size="sm"
              variant="secondary"
              onClick={onNew}
              disabled={isCreating}
              aria-label="New conversation"
            >
              <Plus className="h-4 w-4" aria-hidden="true" />
              New
            </Button>
          )}
        </div>
      </div>

      {collapsed ? (
        <div className="flex flex-1 flex-col items-center py-4">
          <button
            type="button"
            onClick={onNew}
            className="rounded-lg p-2 text-slate-600 hover:bg-slate-200/70 hover:text-slate-900"
            aria-label="New conversation"
            title="New conversation"
            disabled={isCreating}
          >
            <Plus className="h-5 w-5" />
          </button>
        </div>
      ) : (
        <div className="scrollbar-thin flex-1 overflow-y-auto px-2 py-2">
          {isLoading ? (
            <div className="flex items-center justify-center py-10">
              <Spinner label="Loading conversations" />
            </div>
          ) : sessions.length === 0 ? (
            <div className="px-3 py-10 text-center">
              <MessageSquare className="mx-auto h-8 w-8 text-slate-300" aria-hidden="true" />
              <p className="mt-3 text-sm font-medium text-slate-700">No conversations</p>
              <p className="mt-1 text-xs text-slate-500">Start a new conversation to ask questions.</p>
            </div>
          ) : (
            <ul className="space-y-1">
              {sessions.map((session) => {
                const active = session.id === activeSessionId;
                return (
                  <li key={session.id} className="group relative">
                    <button
                      type="button"
                      onClick={() => onSelect(session.id)}
                      className={cn(
                        'flex w-full flex-col items-start rounded-lg px-3 py-2.5 pr-9 text-left transition-colors',
                        active
                          ? 'bg-white text-slate-900 shadow-sm ring-1 ring-slate-200'
                          : 'text-slate-700 hover:bg-white/80 hover:text-slate-900',
                      )}
                    >
                      <span className="w-full truncate text-sm font-medium">
                        {truncate(session.title || 'New conversation', 40)}
                      </span>
                      <span className="mt-0.5 text-xs text-slate-500">
                        {formatRelativeTime(session.updated_at || session.created_at)}
                      </span>
                    </button>
                    <button
                      type="button"
                      onClick={(event) => {
                        event.stopPropagation();
                        onDelete(session.id);
                      }}
                      className={cn(
                        'absolute right-2 top-1/2 -translate-y-1/2 rounded-md p-1.5 text-slate-400 opacity-0 transition hover:bg-rose-50 hover:text-rose-600 focus:opacity-100 group-hover:opacity-100',
                        active && 'opacity-100',
                      )}
                      aria-label="Delete conversation"
                      title="Delete conversation"
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </button>
                  </li>
                );
              })}
            </ul>
          )}
        </div>
      )}
    </div>
  );
}
