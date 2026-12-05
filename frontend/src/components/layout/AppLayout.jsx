import { useEffect, useState } from 'react';
import { Outlet, useLocation } from 'react-router-dom';
import { Menu, X } from 'lucide-react';
import Sidebar from './Sidebar';
import { useWorkspaceStore } from '../../store/workspaceStore';
import Alert from '../ui/Alert';

export default function AppLayout() {
  const [mobileOpenPath, setMobileOpenPath] = useState(null);
  const location = useLocation();
  const mobileOpen = mobileOpenPath === location.pathname;
  const knowledgeBases = useWorkspaceStore((state) => state.knowledgeBases);
  const activeId = useWorkspaceStore((state) => state.activeKnowledgeBaseId);
  const status = useWorkspaceStore((state) => state.status);
  const error = useWorkspaceStore((state) => state.error);
  const fetchKnowledgeBases = useWorkspaceStore((state) => state.fetchKnowledgeBases);

  useEffect(() => {
    fetchKnowledgeBases();
  }, [fetchKnowledgeBases]);

  const activeKb = knowledgeBases.find((kb) => kb.id === activeId) ?? knowledgeBases[0];

  return (
    <div className="min-h-screen bg-[#f6f7f9]">
      {/* Mobile sidebar */}
      <div className={`fixed inset-0 z-40 lg:hidden ${mobileOpen ? '' : 'pointer-events-none'}`}>
        <div
          className={`absolute inset-0 bg-slate-900/40 transition-opacity ${mobileOpen ? 'opacity-100' : 'opacity-0'}`}
          onClick={() => setMobileOpenPath(null)}
          aria-hidden="true"
        />
        <div
          className={`relative flex h-full w-72 max-w-[calc(100%-3rem)] transition-transform duration-200 ${mobileOpen ? 'translate-x-0' : '-translate-x-full'}`}
        >
          <Sidebar knowledgeBaseName={activeKb?.name} onNavigate={() => setMobileOpenPath(null)} />
          <button
            type="button"
            className="absolute right-[-3rem] top-3 rounded-lg bg-white p-2 text-slate-600 shadow"
            onClick={() => setMobileOpenPath(null)}
            aria-label="Close menu"
          >
            <X className="h-5 w-5" />
          </button>
        </div>
      </div>

      <div className="lg:pl-72">
        {/* Desktop sidebar */}
        <div className="hidden lg:fixed lg:inset-y-0 lg:left-0 lg:z-30 lg:flex lg:w-72">
          <Sidebar knowledgeBaseName={activeKb?.name} />
        </div>

        {/* Mobile top bar */}
        <div className="sticky top-0 z-20 flex h-14 items-center gap-3 border-b border-slate-200 bg-white/95 px-4 backdrop-blur lg:hidden">
          <button
            type="button"
            onClick={() => setMobileOpenPath(location.pathname)}
            className="rounded-lg p-2 -ml-2 text-slate-600 hover:bg-slate-100 hover:text-slate-900"
            aria-label="Open menu"
          >
            <Menu className="h-5 w-5" />
          </button>
          <span className="text-sm font-semibold text-slate-900">
            {activeKb?.name || 'DocChat'}
          </span>
        </div>

        <main className="min-h-screen">
          <div className="mx-auto max-w-7xl px-4 py-6 sm:px-6 lg:px-8 lg:py-8">
            {status === 'error' && error && (
              <div className="mb-6">
                <Alert variant="error" title="Workspace unavailable">
                  {error}
                </Alert>
              </div>
            )}
            <Outlet />
          </div>
        </main>
      </div>
    </div>
  );
}


