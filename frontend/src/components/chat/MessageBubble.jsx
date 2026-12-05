import { useState } from 'react';
import { Copy, Check, User, Bot, AlertCircle } from 'lucide-react';
import MarkdownMessage from './MarkdownMessage';
import CitationList from './CitationList';
import { cn } from '../../lib/cn';
import { formatDateTime } from '../../lib/format';

export default function MessageBubble({ message, isStreaming = false }) {
  const [copied, setCopied] = useState(false);
  const isUser = message.role === 'user';
  const isError = message.role === 'error';

  const handleCopy = async () => {
    if (!message.content) return;
    try {
      await navigator.clipboard.writeText(message.content);
      setCopied(true);
      window.setTimeout(() => setCopied(false), 2000);
    } catch {
      // Fallback
      const textarea = document.createElement('textarea');
      textarea.value = message.content;
      textarea.style.position = 'fixed';
      textarea.style.opacity = '0';
      document.body.appendChild(textarea);
      textarea.select();
      document.execCommand('copy');
      document.body.removeChild(textarea);
      setCopied(true);
      window.setTimeout(() => setCopied(false), 2000);
    }
  };

  if (isError) {
    return (
      <div className="flex gap-3">
        <div className="flex h-8 w-8 flex-none items-center justify-center rounded-full bg-rose-100 text-rose-600">
          <AlertCircle className="h-4 w-4" aria-hidden="true" />
        </div>
        <div className="max-w-[85%] rounded-2xl rounded-tl-md border border-rose-200 bg-rose-50 px-4 py-3">
          <p className="text-sm text-rose-800">{message.content}</p>
        </div>
      </div>
    );
  }

  return (
    <div className={cn('flex gap-3', isUser ? 'justify-end' : 'justify-start')}>
      {!isUser && (
        <div className="flex h-8 w-8 flex-none items-center justify-center rounded-full bg-slate-900 text-white">
          <Bot className="h-4 w-4" aria-hidden="true" />
        </div>
      )}

      <div className={cn('min-w-0 max-w-[85%]', isUser ? 'order-first' : '')}>
        <div
          className={cn(
            'rounded-2xl px-4 py-3',
            isUser
              ? 'rounded-tr-md bg-slate-900 text-white'
              : 'rounded-tl-md border border-slate-200 bg-white text-slate-800 shadow-[0_1px_2px_rgba(15,23,42,0.04)]',
          )}
        >
          {isUser ? (
            <p className="whitespace-pre-wrap text-sm leading-6">{message.content}</p>
          ) : (
            <>
              {message.content ? (
                <MarkdownMessage content={message.content} />
              ) : isStreaming ? (
                <div className="flex items-center gap-1.5 py-1" aria-label="Assistant is typing">
                  <span className="h-2 w-2 animate-bounce rounded-full bg-slate-400 [animation-delay:-0.2s]" />
                  <span className="h-2 w-2 animate-bounce rounded-full bg-slate-400 [animation-delay:-0.1s]" />
                  <span className="h-2 w-2 animate-bounce rounded-full bg-slate-400" />
                </div>
              ) : null}
              {!isStreaming && <CitationList citations={message.citations} />}
            </>
          )}
        </div>

        <div
          className={cn(
            'mt-1.5 flex items-center gap-3 px-1 text-xs text-slate-400',
            isUser ? 'justify-end' : 'justify-start',
          )}
        >
          {message.created_at && <span>{formatDateTime(message.created_at)}</span>}
          {!isUser && message.content && !isStreaming && (
            <button
              type="button"
              onClick={handleCopy}
              className="inline-flex items-center gap-1 rounded px-1 py-0.5 text-slate-400 transition hover:bg-slate-100 hover:text-slate-700"
              aria-label="Copy answer"
              title="Copy answer"
            >
              {copied ? (
                <>
                  <Check className="h-3.5 w-3.5" aria-hidden="true" />
                  <span>Copied</span>
                </>
              ) : (
                <>
                  <Copy className="h-3.5 w-3.5" aria-hidden="true" />
                  <span>Copy</span>
                </>
              )}
            </button>
          )}
        </div>
      </div>

      {isUser && (
        <div className="flex h-8 w-8 flex-none items-center justify-center rounded-full bg-slate-200 text-slate-700">
          <User className="h-4 w-4" aria-hidden="true" />
        </div>
      )}
    </div>
  );
}
