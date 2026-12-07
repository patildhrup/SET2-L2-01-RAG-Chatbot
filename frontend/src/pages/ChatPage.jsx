import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { useNavigate, useParams } from 'react-router-dom';
import { MessageSquareText, PanelLeft } from 'lucide-react';
import PageHeader from '../components/layout/PageHeader';
import ConversationSidebar from '../components/chat/ConversationSidebar';
import MessageBubble from '../components/chat/MessageBubble';
import ChatComposer from '../components/chat/ChatComposer';
import EmptyState from '../components/ui/EmptyState';
import Spinner from '../components/ui/Spinner';
import Alert from '../components/ui/Alert';
import Button from '../components/ui/Button';
import Modal from '../components/ui/Modal';
import { useWorkspaceStore } from '../store/workspaceStore';
import { useSessions } from '../hooks/useSessions';
import * as chatService from '../services/chatService';
import { getErrorMessage } from '../lib/errors';
import { cn } from '../lib/cn';

function makeId() {
  return `local-${Date.now()}-${Math.random().toString(16).slice(2)}`;
}

export default function ChatPage() {
  const { sessionId: routeSessionId } = useParams();
  const navigate = useNavigate();
  const activeKnowledgeBaseId = useWorkspaceStore((state) => state.activeKnowledgeBaseId);
  const workspaceStatus = useWorkspaceStore((state) => state.status);

  const {
    sessions,
    status: sessionsStatus,
    error: sessionsError,
    refresh: refreshSessions,
    createSession,
    removeSession,
  } = useSessions(activeKnowledgeBaseId);

  const [messages, setMessages] = useState([]);
  const [messagesStatus, setMessagesStatus] = useState('idle'); // idle | loading | ready | error
  const [messagesError, setMessagesError] = useState(null);
  const [composerValue, setComposerValue] = useState('');
  const [isStreaming, setIsStreaming] = useState(false);
  const [isCreatingSession, setIsCreatingSession] = useState(false);
  const [chatError, setChatError] = useState(null);
  const [mobileSidebarOpen, setMobileSidebarOpen] = useState(false);
  const [sidebarCollapsed, setSidebarCollapsed] = useState(false);
  const [pendingDeleteSessionId, setPendingDeleteSessionId] = useState(null);

  const messagesEndRef = useRef(null);
  const streamAbortRef = useRef(null);
  const streamBufferRef = useRef('');
  const activeSessionRef = useRef(routeSessionId || null);

  const activeSessionId = routeSessionId || null;

  useEffect(() => {
    activeSessionRef.current = activeSessionId;
  }, [activeSessionId]);

  // When sessions load and no route session, pick the most recent.
  useEffect(() => {
    if (routeSessionId) return;
    if (sessions.length > 0) {
      navigate(`/app/chat/${sessions[0].id}`, { replace: true });
    }
  }, [routeSessionId, sessions, navigate]);

  const scrollToBottom = useCallback((behavior = 'smooth') => {
    messagesEndRef.current?.scrollIntoView({ behavior, block: 'end' });
  }, []);

  useEffect(() => {
    scrollToBottom('smooth');
  }, [messages, isStreaming, scrollToBottom]);

  const loadMessages = useCallback(async (sessionId) => {
    if (!sessionId) {
      setMessages([]);
      setMessagesStatus('idle');
      setMessagesError(null);
      return;
    }
    setMessagesStatus('loading');
    setMessagesError(null);
    try {
      const response = await chatService.getSessionMessages(sessionId);
      setMessages(response.items ?? []);
      setMessagesStatus('ready');
    } catch (error) {
      setMessages([]);
      setMessagesError(getErrorMessage(error, 'Unable to load this conversation.'));
      setMessagesStatus('error');
    }
  }, []);

  useEffect(() => {
    // Abort any active stream when switching conversations.
    if (streamAbortRef.current) {
      streamAbortRef.current();
      streamAbortRef.current = null;
    }
    let cancelled = false;
    const run = async () => {
      setIsStreaming(false);
      setChatError(null);
      if (!activeSessionId) {
        setMessages([]);
        setMessagesStatus('idle');
        setMessagesError(null);
        return;
      }
      setMessagesStatus('loading');
      setMessagesError(null);
      try {
        const response = await chatService.getSessionMessages(activeSessionId);
        if (cancelled) return;
        setMessages(response.items ?? []);
        setMessagesStatus('ready');
      } catch (error) {
        if (cancelled) return;
        setMessages([]);
        setMessagesError(getErrorMessage(error, 'Unable to load this conversation.'));
        setMessagesStatus('error');
      }
    };
    run();
    return () => {
      cancelled = true;
    };
  }, [activeSessionId]);

  const handleSelectSession = (sessionId) => {
    setMobileSidebarOpen(false);
    navigate(`/app/chat/${sessionId}`);
  };

  const handleNewConversation = async () => {
    if (!activeKnowledgeBaseId || isCreatingSession) return;
    setIsCreatingSession(true);
    setChatError(null);
    try {
      const session = await createSession();
      setMessages([]);
      setMessagesStatus('ready');
      navigate(`/app/chat/${session.id}`);
      setMobileSidebarOpen(false);
    } catch (error) {
      setChatError(getErrorMessage(error, 'Could not create a new conversation.'));
    } finally {
      setIsCreatingSession(false);
    }
  };

  const handleDeleteSession = async () => {
    const sessionId = pendingDeleteSessionId;
    if (!sessionId) return;
    try {
      await removeSession(sessionId);
      setPendingDeleteSessionId(null);
      if (activeSessionId === sessionId) {
        const remaining = sessions.filter((s) => s.id !== sessionId);
        const next = remaining[0] ?? null;
        setMessages([]);
        setMessagesStatus(next ? 'loading' : 'idle');
        navigate(next ? `/app/chat/${next.id}` : '/app/chat', { replace: true });
      }
    } catch (error) {
      setChatError(getErrorMessage(error, 'Could not delete the conversation.'));
      setPendingDeleteSessionId(null);
    }
  };

  const handleSend = async () => {
    const text = composerValue.trim();
    if (!text || isStreaming) return;
    if (!activeKnowledgeBaseId) {
      setChatError('No workspace is available.');
      return;
    }

    let sessionId = activeSessionId;
    setChatError(null);

    // Create a session automatically if needed.
    if (!sessionId) {
      setIsCreatingSession(true);
      try {
        const session = await createSession();
        sessionId = session.id;
        navigate(`/app/chat/${sessionId}`, { replace: true });
      } catch (error) {
        setChatError(getErrorMessage(error, 'Could not start a conversation.'));
        setIsCreatingSession(false);
        return;
      } finally {
        setIsCreatingSession(false);
      }
    }

    const userMessage = {
      id: makeId(),
      role: 'user',
      content: text,
      created_at: new Date().toISOString(),
    };
    const assistantMessageId = makeId();
    const assistantMessage = {
      id: assistantMessageId,
      role: 'assistant',
      content: '',
      citations: null,
      created_at: new Date().toISOString(),
      streaming: true,
    };

    setMessages((prev) => [...prev, userMessage, assistantMessage]);
    setComposerValue('');
    setIsStreaming(true);
    streamBufferRef.current = '';

    const abort = chatService.streamMessage({
      sessionId,
      message: text,
      onEvent: ({ event, data }) => {
        if (activeSessionRef.current !== sessionId) return;

        if (event === 'citations') {
          setMessages((prev) =>
            prev.map((msg) =>
              msg.id === assistantMessageId
                ? { ...msg, citations: data.citations ?? [] }
                : msg,
            ),
          );
        }

        if (event === 'token') {
          streamBufferRef.current += data.content ?? '';
          const content = streamBufferRef.current;
          setMessages((prev) =>
            prev.map((msg) =>
              msg.id === assistantMessageId ? { ...msg, content } : msg,
            ),
          );
        }

        if (event === 'done') {
          setMessages((prev) =>
            prev.map((msg) =>
              msg.id === assistantMessageId
                ? {
                    ...msg,
                    content: data.content ?? streamBufferRef.current,
                    citations: data.citations ?? msg.citations ?? [],
                    streaming: false,
                  }
                : msg,
            ),
          );
          setIsStreaming(false);
          streamAbortRef.current = null;
          refreshSessions();
        }

        if (event === 'error') {
          setMessages((prev) =>
            prev.map((msg) =>
              msg.id === assistantMessageId
                ? {
                    ...msg,
                    content:
                      msg.content ||
                      (data.message || 'The assistant could not complete the response.'),
                    streaming: false,
                    error: true,
                  }
                : msg,
            ),
          );
          setChatError(data.message || 'The assistant could not complete the response.');
          setIsStreaming(false);
          streamAbortRef.current = null;
        }
      },
      onError: (error) => {
        if (activeSessionRef.current !== sessionId) return;
        const message = getErrorMessage(error, 'The assistant could not respond.');
        setMessages((prev) => {
          // Remove empty assistant placeholder, keep user message.
          const withoutEmpty = prev.filter(
            (msg) => !(msg.id === assistantMessageId && !msg.content),
          );
          return [
            ...withoutEmpty,
            {
              id: makeId(),
              role: 'error',
              content: message,
              created_at: new Date().toISOString(),
            },
          ];
        });
        setChatError(message);
        setIsStreaming(false);
        streamAbortRef.current = null;
      },
      onComplete: () => {
        if (activeSessionRef.current !== sessionId) return;
        setIsStreaming(false);
        streamAbortRef.current = null;
        setMessages((prev) =>
          prev.map((msg) =>
            msg.id === assistantMessageId ? { ...msg, streaming: false } : msg,
          ),
        );
      },
    });

    streamAbortRef.current = abort;
  };

  const handleStop = () => {
    if (streamAbortRef.current) {
      streamAbortRef.current();
      streamAbortRef.current = null;
    }
    setIsStreaming(false);
    setMessages((prev) =>
      prev.map((msg) => (msg.streaming ? { ...msg, streaming: false } : msg)),
    );
  };

  const activeSession = useMemo(
    () => sessions.find((session) => session.id === activeSessionId) || null,
    [sessions, activeSessionId],
  );

  const showEmptyChat = messagesStatus !== 'loading' && messages.length === 0 && !messagesError;

  return (
    <div className="flex h-[calc(100vh-7rem)] min-h-[560px] flex-col">
      <PageHeader
        eyebrow="Assistant"
        title="Chat"
        description="Ask questions and get answers grounded in your documents."
        actions={
          <div className="flex items-center gap-2 lg:hidden">
            <Button
              variant="secondary"
              onClick={() => setMobileSidebarOpen(true)}
              aria-label="Open conversations"
            >
              <PanelLeft className="h-4 w-4" aria-hidden="true" />
              Conversations
            </Button>
          </div>
        }
      />

      <div className="flex min-h-0 flex-1 overflow-hidden rounded-xl border border-slate-200 bg-white shadow-[0_1px_2px_rgba(15,23,42,0.04)]">
        {/* Mobile conversations drawer */}
        <div className={cn('fixed inset-0 z-40 lg:hidden', mobileSidebarOpen ? '' : 'pointer-events-none')}>
          <div
            className={cn(
              'absolute inset-0 bg-slate-900/40 transition-opacity',
              mobileSidebarOpen ? 'opacity-100' : 'opacity-0',
            )}
            onClick={() => setMobileSidebarOpen(false)}
            aria-hidden="true"
          />
          <div
            className={cn(
              'relative h-full w-80 max-w-[calc(100%-3rem)] bg-white transition-transform duration-200',
              mobileSidebarOpen ? 'translate-x-0' : '-translate-x-full',
            )}
          >
            <ConversationSidebar
              sessions={sessions}
              activeSessionId={activeSessionId}
              onSelect={handleSelectSession}
              onNew={handleNewConversation}
              onDelete={(id) => setPendingDeleteSessionId(id)}
              isLoading={sessionsStatus === 'loading'}
              isCreating={isCreatingSession}
            />
          </div>
        </div>

        {/* Desktop sidebar */}
        <div className={cn('hidden lg:block', sidebarCollapsed ? 'w-16' : 'w-80')}>
          <ConversationSidebar
            sessions={sessions}
            activeSessionId={activeSessionId}
            onSelect={handleSelectSession}
            onNew={handleNewConversation}
            onDelete={(id) => setPendingDeleteSessionId(id)}
            isLoading={sessionsStatus === 'loading'}
            isCreating={isCreatingSession}
            collapsed={sidebarCollapsed}
            onToggleCollapse={() => setSidebarCollapsed((v) => !v)}
          />
        </div>

        {/* Chat area */}
        <div className="flex min-w-0 flex-1 flex-col">
          <div className="flex items-center justify-between gap-4 border-b border-slate-200 px-4 py-3 sm:px-6">
            <div className="min-w-0">
              <h2 className="truncate text-sm font-semibold text-slate-900">
                {activeSession?.title || 'New conversation'}
              </h2>
              <p className="text-xs text-slate-500">
                {activeSession ? 'Ask follow-up questions in this thread.' : 'Start by asking a question about your documents.'}
              </p>
            </div>
            <Button
              variant="secondary"
              size="sm"
              onClick={handleNewConversation}
              disabled={isCreatingSession || workspaceStatus === 'loading'}
              className="hidden sm:inline-flex"
            >
              New conversation
            </Button>
          </div>

          {chatError && (
            <div className="border-b border-slate-100 px-4 py-3 sm:px-6">
              <Alert variant="error">{chatError}</Alert>
            </div>
          )}

          <div className="scrollbar-thin flex-1 overflow-y-auto px-4 py-6 sm:px-6">
            {messagesStatus === 'loading' ? (
              <div className="flex h-full items-center justify-center">
                <div className="flex flex-col items-center gap-3">
                  <Spinner size="lg" label="Loading messages" />
                  <p className="text-sm text-slate-500">Loading conversation…</p>
                </div>
              </div>
            ) : messagesError ? (
              <div className="mx-auto max-w-lg py-10">
                <Alert variant="error" title="Could not load conversation">
                  {messagesError}
                </Alert>
                <div className="mt-4">
                  <Button variant="secondary" onClick={() => loadMessages(activeSessionId)}>
                    Try again
                  </Button>
                </div>
              </div>
            ) : showEmptyChat ? (
              <div className="flex h-full items-center justify-center">
                <EmptyState
                  icon={MessageSquareText}
                  title="Ask your documents anything"
                  description="Your answers will be grounded in the documents you’ve uploaded. Try asking for a summary, a specific fact, or a comparison."
                  className="max-w-lg border-0 bg-transparent py-8"
                />
              </div>
            ) : (
              <div className="mx-auto flex max-w-4xl flex-col gap-6">
                {messages.map((message) => (
                  <MessageBubble
                    key={message.id}
                    message={message}
                    isStreaming={Boolean(message.streaming)}
                  />
                ))}
                <div ref={messagesEndRef} />
              </div>
            )}
          </div>

          <ChatComposer
            value={composerValue}
            onChange={setComposerValue}
            onSend={handleSend}
            disabled={workspaceStatus === 'loading' || messagesStatus === 'loading'}
            isStreaming={isStreaming}
            onStop={handleStop}
          />
        </div>
      </div>

      <Modal
        open={Boolean(pendingDeleteSessionId)}
        onClose={() => setPendingDeleteSessionId(null)}
        title="Delete conversation"
        description="This will permanently delete this conversation and its messages."
        footer={
          <>
            <Button variant="secondary" onClick={() => setPendingDeleteSessionId(null)}>
              Cancel
            </Button>
            <Button variant="danger" onClick={handleDeleteSession}>
              Delete conversation
            </Button>
          </>
        }
      >
        <p className="text-sm text-slate-700">
          Are you sure you want to delete this conversation?
        </p>
      </Modal>

      {sessionsStatus === 'error' && sessionsError && (
        <p className="mt-3 text-xs text-rose-600">Conversation list: {sessionsError}</p>
      )}
    </div>
  );
}


