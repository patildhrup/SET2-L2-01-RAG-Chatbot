import { useCallback, useEffect, useRef, useState } from 'react';
import { getErrorMessage } from '../lib/errors';
import { POLL_INTERVAL_MS } from '../lib/config';
import * as documentService from '../services/documentService';

const TERMINAL_STATUSES = new Set(['completed', 'failed']);

export function useDocuments(knowledgeBaseId) {
  const [documents, setDocuments] = useState([]);
  const [stats, setStats] = useState(null);
  const [status, setStatus] = useState('idle'); // idle | loading | ready | error
  const [error, setError] = useState(null);
  const [isRefreshing, setIsRefreshing] = useState(false);
  const requestIdRef = useRef(0);

  const fetchAll = useCallback(
    async ({ silent = false } = {}) => {
      if (!knowledgeBaseId) {
        setDocuments([]);
        setStats(null);
        setStatus('idle');
        return;
      }

      const requestId = ++requestIdRef.current;
      if (silent) setIsRefreshing(true);
      else setStatus((prev) => (prev === 'ready' ? 'loading' : 'loading'));

      try {
        const [listResponse, statsResponse] = await Promise.all([
          documentService.listDocuments(knowledgeBaseId, { limit: 100, offset: 0 }),
          documentService.getDocumentStats(knowledgeBaseId),
        ]);
        if (requestId !== requestIdRef.current) return;
        setDocuments(listResponse.items ?? []);
        setStats(statsResponse);
        setStatus('ready');
        setError(null);
      } catch (err) {
        if (requestId !== requestIdRef.current) return;
        setError(getErrorMessage(err, 'Unable to load documents.'));
        setStatus('error');
      } finally {
        if (requestId === requestIdRef.current) setIsRefreshing(false);
      }
    },
    [knowledgeBaseId],
  );

  useEffect(() => {
    let cancelled = false;
    const run = async () => {
      if (!knowledgeBaseId) {
        setDocuments([]);
        setStats(null);
        setStatus('idle');
        return;
      }
      setStatus('loading');
      try {
        const [listResponse, statsResponse] = await Promise.all([
          documentService.listDocuments(knowledgeBaseId, { limit: 100, offset: 0 }),
          documentService.getDocumentStats(knowledgeBaseId),
        ]);
        if (cancelled) return;
        setDocuments(listResponse.items ?? []);
        setStats(statsResponse);
        setStatus('ready');
        setError(null);
      } catch (err) {
        if (cancelled) return;
        setError(getErrorMessage(err, 'Unable to load documents.'));
        setStatus('error');
      }
    };
    run();
    return () => { cancelled = true; };
  }, [knowledgeBaseId]);

  const hasPending = documents.some((doc) => !TERMINAL_STATUSES.has(doc.status));

  useEffect(() => {
    if (!knowledgeBaseId || !hasPending) return undefined;
    const id = window.setInterval(() => {
      fetchAll({ silent: true });
    }, POLL_INTERVAL_MS);
    return () => window.clearInterval(id);
  }, [knowledgeBaseId, hasPending, fetchAll]);

  const refresh = useCallback(() => fetchAll({ silent: true }), [fetchAll]);

  const removeDocument = useCallback(async (documentId) => {
    if (!knowledgeBaseId) return;
    await documentService.deleteDocument(knowledgeBaseId, documentId);
    setDocuments((prev) => prev.filter((doc) => doc.id !== documentId));
    setStats((prev) => {
      if (!prev) return prev;
      // Recompute optimistically; next refresh will correct.
      return { ...prev, total: Math.max(0, prev.total - 1) };
    });
    // Refresh to get accurate stats.
    fetchAll({ silent: true });
  }, [knowledgeBaseId, fetchAll]);

  return {
    documents,
    stats,
    status,
    error,
    isRefreshing,
    hasPending,
    refresh,
    removeDocument,
    setDocuments,
    setStats,
  };
}

