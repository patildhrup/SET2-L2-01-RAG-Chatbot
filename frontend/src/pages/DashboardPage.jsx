import { Link } from 'react-router-dom';
import {
  Files,
  FileCheck2,
  AlertTriangle,
  MessageSquareText,
  ArrowRight,
  Upload,
  Clock,
} from 'lucide-react';
import PageHeader from '../components/layout/PageHeader';
import StatCard from '../components/ui/StatCard';
import Button from '../components/ui/Button';
import Alert from '../components/ui/Alert';
import Spinner from '../components/ui/Spinner';
import EmptyState from '../components/ui/EmptyState';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '../components/ui/Card';
import DocumentStatusBadge from '../components/documents/DocumentStatusBadge';
import { useWorkspaceStore } from '../store/workspaceStore';
import { useDocuments } from '../hooks/useDocuments';
import { useSessions } from '../hooks/useSessions';
import { formatDateTime, formatRelativeTime, truncate } from '../lib/format';

export default function DashboardPage() {
  const activeId = useWorkspaceStore((state) => state.activeKnowledgeBaseId);
  const workspaceStatus = useWorkspaceStore((state) => state.status);

  const {
    documents,
    stats,
    status: docsStatus,
    error: docsError,
    refresh: refreshDocs,
  } = useDocuments(activeId);

  const {
    sessions,
    status: sessionsStatus,
    error: sessionsError,
    refresh: refreshSessions,
  } = useSessions(activeId);

  const isLoading =
    workspaceStatus === 'loading' ||
    ((docsStatus === 'idle' || docsStatus === 'loading') && documents.length === 0 && !stats) ||
    ((sessionsStatus === 'idle' || sessionsStatus === 'loading') && sessions.length === 0);

  const recentDocuments = documents.slice(0, 5);
  const recentSessions = sessions.slice(0, 5);

  const statCards = [
    {
      label: 'Total documents',
      value: stats?.total ?? 0,
      icon: Files,
      tone: 'slate',
      description: 'Documents in this workspace',
    },
    {
      label: 'Processed',
      value: stats?.completed ?? 0,
      icon: FileCheck2,
      tone: 'green',
      description: 'Ready for chat',
    },
    {
      label: 'Failed',
      value: stats?.failed ?? 0,
      icon: AlertTriangle,
      tone: stats?.failed ? 'rose' : 'slate',
      description: stats?.failed ? 'Needs attention' : 'No processing errors',
    },
    {
      label: 'Conversations',
      value: sessions.length,
      icon: MessageSquareText,
      tone: 'blue',
      description: 'Recent chat sessions',
    },
  ];

  return (
    <div>
      <PageHeader
        eyebrow="Overview"
        title="Dashboard"
        description="Monitor your knowledge base and jump back into recent work."
        actions={
          <div className="flex items-center gap-3">
            <Button as={Link} to="/app/documents" variant="secondary">
              <Upload className="h-4 w-4" aria-hidden="true" />
              Upload document
            </Button>
            <Button as={Link} to="/app/chat">
              <MessageSquareText className="h-4 w-4" aria-hidden="true" />
              New chat
            </Button>
          </div>
        }
      />

      {(docsError || sessionsError) && (
        <div className="mb-6 space-y-3">
          {docsError && (
            <Alert variant="error" title="Documents could not be loaded">
              <div className="flex items-center justify-between gap-4">
                <span>{docsError}</span>
                <button type="button" onClick={refreshDocs} className="font-medium underline underline-offset-4">
                  Retry
                </button>
              </div>
            </Alert>
          )}
          {sessionsError && (
            <Alert variant="error" title="Conversations could not be loaded">
              <div className="flex items-center justify-between gap-4">
                <span>{sessionsError}</span>
                <button type="button" onClick={refreshSessions} className="font-medium underline underline-offset-4">
                  Retry
                </button>
              </div>
            </Alert>
          )}
        </div>
      )}

      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        {statCards.map((card) => (
          <StatCard key={card.label} {...card} />
        ))}
      </div>

      <div className="mt-6 grid gap-6 xl:grid-cols-2">
        <Card className="min-w-0">
          <CardHeader className="flex flex-row items-start justify-between gap-4">
            <div>
              <CardTitle>Recent uploads</CardTitle>
              <CardDescription>Latest documents added to your workspace.</CardDescription>
            </div>
            <Link
              to="/app/documents"
              className="inline-flex items-center gap-1 text-sm font-medium text-slate-700 hover:text-slate-900"
            >
              View all <ArrowRight className="h-4 w-4" aria-hidden="true" />
            </Link>
          </CardHeader>
          <CardContent>
            {docsStatus === 'loading' && documents.length === 0 ? (
              <div className="flex items-center justify-center py-10">
                <Spinner label="Loading documents" />
              </div>
            ) : recentDocuments.length === 0 ? (
              <EmptyState
                icon={Files}
                title="No documents yet"
                description="Upload your first document to start building a knowledge base."
                action={
                  <Button as={Link} to="/app/documents" variant="secondary" size="sm">
                    Go to documents
                  </Button>
                }
                className="py-10"
              />
            ) : (
              <ul className="divide-y divide-slate-100">
                {recentDocuments.map((doc) => (
                  <li key={doc.id} className="flex items-center justify-between gap-4 py-3 first:pt-0 last:pb-0">
                    <div className="min-w-0">
                      <p className="truncate text-sm font-medium text-slate-900">{doc.filename}</p>
                      <p className="mt-0.5 flex items-center gap-1.5 text-xs text-slate-500">
                        <Clock className="h-3.5 w-3.5" aria-hidden="true" />
                        {formatRelativeTime(doc.created_at)}
                      </p>
                    </div>
                    <DocumentStatusBadge status={doc.status} />
                  </li>
                ))}
              </ul>
            )}
          </CardContent>
        </Card>

        <Card className="min-w-0">
          <CardHeader className="flex flex-row items-start justify-between gap-4">
            <div>
              <CardTitle>Recent conversations</CardTitle>
              <CardDescription>Pick up where you left off.</CardDescription>
            </div>
            <Link
              to="/app/conversations"
              className="inline-flex items-center gap-1 text-sm font-medium text-slate-700 hover:text-slate-900"
            >
              View all <ArrowRight className="h-4 w-4" aria-hidden="true" />
            </Link>
          </CardHeader>
          <CardContent>
            {sessionsStatus === 'loading' && sessions.length === 0 ? (
              <div className="flex items-center justify-center py-10">
                <Spinner label="Loading conversations" />
              </div>
            ) : recentSessions.length === 0 ? (
              <EmptyState
                icon={MessageSquareText}
                title="No conversations yet"
                description="Start a conversation to ask questions about your documents."
                action={
                  <Button as={Link} to="/app/chat" variant="secondary" size="sm">
                    Start chatting
                  </Button>
                }
                className="py-10"
              />
            ) : (
              <ul className="divide-y divide-slate-100">
                {recentSessions.map((session) => (
                  <li key={session.id} className="py-3 first:pt-0 last:pb-0">
                    <Link
                      to={`/app/chat/${session.id}`}
                      className="group flex items-start justify-between gap-4 rounded-md focus-visible:outline focus-visible:outline-2 focus-visible:outline-slate-400"
                    >
                      <div className="min-w-0">
                        <p className="truncate text-sm font-medium text-slate-900 group-hover:text-slate-700">
                          {truncate(session.title || 'New conversation', 60)}
                        </p>
                        <p className="mt-0.5 text-xs text-slate-500">
                          Updated {formatDateTime(session.updated_at || session.created_at)}
                        </p>
                      </div>
                      <span className="mt-0.5 text-xs text-slate-400 whitespace-nowrap">
                        {formatRelativeTime(session.updated_at || session.created_at)}
                      </span>
                    </Link>
                  </li>
                ))}
              </ul>
            )}
          </CardContent>
        </Card>
      </div>

      {isLoading && !stats && documents.length === 0 && sessions.length === 0 && (
        <p className="mt-6 text-sm text-slate-500">Loading workspace dataâ€¦</p>
      )}
    </div>
  );
}

