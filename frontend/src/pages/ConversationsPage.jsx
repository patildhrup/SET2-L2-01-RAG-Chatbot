import { useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { MessageSquareText, Plus, Trash2, Search } from 'lucide-react';
import PageHeader from '../components/layout/PageHeader';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '../components/ui/Card';
import Button from '../components/ui/Button';
import Input from '../components/ui/Input';
import Spinner from '../components/ui/Spinner';
import EmptyState from '../components/ui/EmptyState';
import Alert from '../components/ui/Alert';
import Modal from '../components/ui/Modal';
import { useWorkspaceStore } from '../store/workspaceStore';
import { useSessions } from '../hooks/useSessions';
import { formatDateTime, formatRelativeTime, truncate } from '../lib/format';
import { getErrorMessage } from '../lib/errors';

export default function ConversationsPage() {
  const navigate = useNavigate();
  const activeKnowledgeBaseId = useWorkspaceStore((state) => state.activeKnowledgeBaseId);
  const { sessions, status, error, refresh, createSession, removeSession } =
    useSessions(activeKnowledgeBaseId);

  const [query, setQuery] = useState('');
  const [isCreating, setIsCreating] = useState(false);
  const [actionError, setActionError] = useState(null);
  const [pendingDelete, setPendingDelete] = useState(null);
  const [isDeleting, setIsDeleting] = useState(false);

  const filtered = sessions.filter((session) => {
    if (!query.trim()) return true;
    return (session.title || 'New conversation')
      .toLowerCase()
      .includes(query.trim().toLowerCase());
  });

  const handleNew = async () => {
    if (!activeKnowledgeBaseId) return;
    setIsCreating(true);
    setActionError(null);
    try {
      const session = await createSession();
      navigate(`/app/chat/${session.id}`);
    } catch (err) {
      setActionError(getErrorMessage(err, 'Could not create a new conversation.'));
    } finally {
      setIsCreating(false);
    }
  };

  const handleDelete = async () => {
    if (!pendingDelete) return;
    setIsDeleting(true);
    setActionError(null);
    try {
      await removeSession(pendingDelete.id);
      setPendingDelete(null);
    } catch (err) {
      setActionError(getErrorMessage(err, 'Could not delete the conversation.'));
    } finally {
      setIsDeleting(false);
    }
  };

  return (
    <div>
      <PageHeader
        eyebrow="Workspace"
        title="Conversation history"
        description="Review and continue your previous conversations."
        actions={
          <Button onClick={handleNew} loading={isCreating} disabled={!activeKnowledgeBaseId}>
            <Plus className="h-4 w-4" aria-hidden="true" />
            New conversation
          </Button>
        }
      />

      {actionError && (
        <div className="mb-6">
          <Alert variant="error">{actionError}</Alert>
        </div>
      )}

      <Card>
        <CardHeader className="flex flex-col gap-4 sm:flex-row sm:items-end sm:justify-between">
          <div>
            <CardTitle>All conversations</CardTitle>
            <CardDescription>
              {sessions.length} conversation{sessions.length === 1 ? '' : 's'} in this workspace.
            </CardDescription>
          </div>
          <div className="w-full sm:w-72">
            <div className="relative">
              <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" aria-hidden="true" />
              <Input
                type="search"
                name="conversation-search"
                aria-label="Search conversations"
                placeholder="Search conversationsâ€¦"
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                className="pl-9"
              />
            </div>
          </div>
        </CardHeader>
        <CardContent className="p-0 sm:p-0">
          {status === 'loading' && sessions.length === 0 ? (
            <div className="flex items-center justify-center py-16">
              <Spinner size="lg" label="Loading conversations" />
            </div>
          ) : error ? (
            <div className="space-y-4 px-6 py-6">
              <Alert variant="error" title="Could not load conversations">{error}</Alert>
              <Button variant="secondary" onClick={refresh}>Try again</Button>
            </div>
          ) : sessions.length === 0 ? (
            <div className="px-6 py-6">
              <EmptyState
                icon={MessageSquareText}
                title="No conversations yet"
                description="Start a conversation to ask questions about your uploaded documents."
                action={
                  <Button onClick={handleNew} loading={isCreating}>
                    <Plus className="h-4 w-4" aria-hidden="true" />
                    Start a conversation
                  </Button>
                }
              />
            </div>
          ) : filtered.length === 0 ? (
            <div className="px-6 py-12 text-center">
              <p className="text-sm font-medium text-slate-900">No matching conversations</p>
              <p className="mt-1 text-sm text-slate-500">Try a different search term.</p>
            </div>
          ) : (
            <div className="overflow-x-auto">
              <table className="min-w-full divide-y divide-slate-200">
                <thead>
                  <tr className="text-left text-xs font-semibold uppercase tracking-[0.12em] text-slate-500">
                    <th className="px-5 py-3 sm:px-6">Conversation</th>
                    <th className="px-5 py-3">Created</th>
                    <th className="px-5 py-3">Last updated</th>
                    <th className="px-5 py-3 sm:px-6"><span className="sr-only">Actions</span></th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100 bg-white">
                  {filtered.map((session) => (
                    <tr key={session.id} className="hover:bg-slate-50/60">
                      <td className="px-5 py-4 sm:px-6">
                        <Link
                          to={`/app/chat/${session.id}`}
                          className="group flex items-center gap-3"
                        >
                          <div className="flex h-9 w-9 flex-none items-center justify-center rounded-lg bg-slate-100 text-slate-500 group-hover:bg-slate-200 group-hover:text-slate-700">
                            <MessageSquareText className="h-4 w-4" aria-hidden="true" />
                          </div>
                          <div className="min-w-0">
                            <p className="truncate text-sm font-medium text-slate-900 group-hover:text-slate-700">
                              {truncate(session.title || 'New conversation', 70)}
                            </p>
                            <p className="mt-0.5 text-xs text-slate-500">Open conversation</p>
                          </div>
                        </Link>
                      </td>
                      <td className="whitespace-nowrap px-5 py-4 text-sm text-slate-600">
                        {formatDateTime(session.created_at)}
                      </td>
                      <td className="whitespace-nowrap px-5 py-4 text-sm text-slate-600">
                        <span title={formatDateTime(session.updated_at || session.created_at)}>
                          {formatRelativeTime(session.updated_at || session.created_at)}
                        </span>
                      </td>
                      <td className="whitespace-nowrap px-5 py-4 text-right sm:px-6">
                        <button
                          type="button"
                          onClick={() => setPendingDelete(session)}
                          className="inline-flex items-center rounded-lg p-2 text-slate-400 transition hover:bg-rose-50 hover:text-rose-600 focus-visible:outline focus-visible:outline-2 focus-visible:outline-rose-500"
                          aria-label="Delete conversation"
                          title="Delete conversation"
                        >
                          <Trash2 className="h-4 w-4" />
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </CardContent>
      </Card>

      <Modal
        open={Boolean(pendingDelete)}
        onClose={() => {
          if (!isDeleting) setPendingDelete(null);
        }}
        title="Delete conversation"
        description="This will permanently delete this conversation and its messages."
        footer={
          <>
            <Button variant="secondary" onClick={() => setPendingDelete(null)} disabled={isDeleting}>
              Cancel
            </Button>
            <Button variant="danger" onClick={handleDelete} loading={isDeleting}>
              {isDeleting ? 'Deletingâ€¦' : 'Delete conversation'}
            </Button>
          </>
        }
      >
        {pendingDelete && (
          <p className="text-sm text-slate-700">
            Are you sure you want to delete{' '}
            <span className="font-medium text-slate-900">
              {pendingDelete.title || 'this conversation'}
            </span>
            ?
          </p>
        )}
      </Modal>
    </div>
  );
}

