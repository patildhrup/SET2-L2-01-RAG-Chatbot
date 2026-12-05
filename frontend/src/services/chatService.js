import http from './http';
import { API_BASE_URL, STORAGE_KEYS } from '../lib/config';
import { readJson } from '../lib/storage';

export async function listSessions(knowledgeBaseId, { limit = 50, offset = 0 } = {}) {
  const { data } = await http.get(
    `/knowledge-bases/${knowledgeBaseId}/chat/sessions`,
    { params: { limit, offset } },
  );
  return data;
}

export async function createSession(knowledgeBaseId, payload = {}) {
  const { data } = await http.post(
    `/knowledge-bases/${knowledgeBaseId}/chat/sessions`,
    payload,
  );
  return data;
}

export async function getSessionMessages(sessionId) {
  const { data } = await http.get(`/chat/sessions/${sessionId}/messages`);
  return data;
}

export async function deleteSession(sessionId) {
  await http.delete(`/chat/sessions/${sessionId}`);
}

/**
 * Streams an assistant response over SSE.
 * `onEvent` receives: start | citations | token | done | error.
 * Returns an abort function.
 */
export function streamMessage({ sessionId, message, topK, onEvent, onError, onComplete }) {
  const controller = new AbortController();
  const token = readJson(STORAGE_KEYS.token);

  (async () => {
    let response;
    try {
      response = await fetch(`${API_BASE_URL}/chat/sessions/${sessionId}/messages`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          Accept: 'text/event-stream',
          ...(token ? { Authorization: `Bearer ${token}` } : {}),
        },
        body: JSON.stringify({ message, ...(topK ? { top_k: topK } : {}) }),
        signal: controller.signal,
      });
    } catch (error) {
      if (error.name !== 'AbortError') onError?.(error);
      return;
    }

    if (!response.ok) {
      let messageText = 'The assistant could not respond. Please try again.';
      try {
        const payload = await response.json();
        messageText = payload?.error?.message || messageText;
      } catch {
        // ignore parse errors
      }
      const err = new Error(messageText);
      err.status = response.status;
      onError?.(err);
      return;
    }

    const reader = response.body?.getReader();
    if (!reader) {
      onError?.(new Error('Streaming is not supported in this browser.'));
      return;
    }

    const decoder = new TextDecoder();
    let buffer = '';

    const dispatchBlock = (block) => {
      const lines = block.split(/\r?\n/);
      let eventName = 'message';
      const dataLines = [];

      for (const line of lines) {
        if (line.startsWith('event:')) {
          eventName = line.slice(6).trim();
        } else if (line.startsWith('data:')) {
          dataLines.push(line.slice(5).trimStart());
        }
      }

      if (dataLines.length === 0) return;
      const raw = dataLines.join('\n');
      let data;
      try {
        data = JSON.parse(raw);
      } catch {
        data = { raw };
      }
      onEvent?.({ event: eventName, data });
    };

    try {
      while (true) {
        const { value, done } = await reader.read();
        if (done) break;
        buffer += decoder.decode(value, { stream: true });

        let boundary;
        while ((boundary = buffer.indexOf('\n\n')) !== -1) {
          const block = buffer.slice(0, boundary).trim();
          buffer = buffer.slice(boundary + 2);
          if (block) dispatchBlock(block);
        }
      }
      // Flush any trailing event (some servers omit the final blank line).
      const trailing = buffer.trim();
      if (trailing) dispatchBlock(trailing);
      onComplete?.();
    } catch (error) {
      if (error.name !== 'AbortError') onError?.(error);
    } finally {
      try {
        reader.releaseLock();
      } catch {
        // ignore
      }
    }
  })();

  return () => controller.abort();
}
