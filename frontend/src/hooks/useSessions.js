import { useCallback, useEffect, useRef, useState } from 'react';
import { getErrorMessage } from '../lib/errors';
import * as chatService from '../services/chatService';

export function useSessions(knowledgeBaseId) {
  const [sessions, setSessions] = useState([]);
  const [status, setStatus] = useState('idle'); // idle | loading | ready | error
  const [error, setError] = useState(null);
  const requestIdRef = useRef(0);
  const loadedForRef = useRef(null);

  const fetchSessions = useCallback(
    async ({ silent = false } = {}) => {
      if (!knowledgeBaseId) {
        setSessions([]);
        setStatus('idle');
        setError(null);
        loadedForRef.current = null;
        return [];
      }
      const requestId = ++requestIdRef.current;
      if (!silent) setStatus('loading');
      try {
        const response = await chatService.listSessions(knowledgeBaseId, {
          limit: 50,
          offset: 0,
        });
        if (requestId !== requestIdRef.current) return [];
        const items = response.items ?? [];
        setSessions(items);
        setStatus('ready');
        setError(null);
        loadedForRef.current = knowledgeBaseId;
        return items;
      } catch (err) {
        if (requestId !== requestIdRef.current) return [];
        setError(getErrorMessage(err, 'Unable to load conversations.'));
        setStatus('error');
        loadedForRef.current = knowledgeBaseId;
        return [];
      }
    },
    [knowledgeBaseId],
  );

  // Auto-load on mount / knowledge base change without calling setState synchronously in effect.
  useEffect(() => {
    if (!knowledgeBaseId) {
      loadedForRef.current = null;
      return;
    }
    if (loadedForRef.current === knowledgeBaseId) return;
    let cancelled = false;
    (async () => {
      const requestId = ++requestIdRef.current;
      setStatus('loading');
      try {
        const response = await chatService.listSessions(knowledgeBaseId, { limit: 50, offset: 0 });
        if (cancelled || requestId !== requestIdRef.current) return;
        setSessions(response.items ?? []);
        setStatus('ready');
        setError(null);
        loadedForRef.current = knowledgeBaseId;
      } catch (err) {
        if (cancelled || requestId !== requestIdRef.current) return;
        setError(getErrorMessage(err, 'Unable to load conversations.'));
        setStatus('error');
        loadedForRef.current = knowledgeBaseId;
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [knowledgeBaseId]);

  const refresh = useCallback(() => fetchSessions({ silent: true }), [fetchSessions]);

  const createSession = useCallback(
    async (title) => {
      if (!knowledgeBaseId) throw new Error('No workspace selected.');
      const session = await chatService.createSession(knowledgeBaseId, title ? { title } : {});
      setSessions((prev) => [session, ...prev.filter((item) => item.id !== session.id)]);
      return session;
    },
    [knowledgeBaseId],
  );

  const removeSession = useCallback(async (sessionId) => {
    await chatService.deleteSession(sessionId);
    setSessions((prev) => prev.filter((item) => item.id !== sessionId));
  }, []);

  const upsertSession = useCallback((session) => {
    setSessions((prev) => {
      const existing = prev.find((item) => item.id === session.id);
      if (!existing) return [session, ...prev];
      return [session, ...prev.filter((item) => item.id !== session.id)];
    });
  }, []);

  const effectiveStatus = !knowledgeBaseId ? 'idle' : status;
  const effectiveSessions = !knowledgeBaseId ? [] : sessions;

  return {
    sessions: effectiveSessions,
    status: effectiveStatus,
    error: !knowledgeBaseId ? null : error,
    refresh,
    createSession,
    removeSession,
    upsertSession,
    setSessions,
  };
}
