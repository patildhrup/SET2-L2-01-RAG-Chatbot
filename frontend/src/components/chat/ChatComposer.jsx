import { useRef } from 'react';
import { SendHorizontal } from 'lucide-react';
import Button from '../ui/Button';

export default function ChatComposer({
  value,
  onChange,
  onSend,
  disabled = false,
  isStreaming = false,
  onStop,
}) {
  const textareaRef = useRef(null);

  const handleKeyDown = (event) => {
    if (event.key === 'Enter' && !event.shiftKey) {
      event.preventDefault();
      if (!disabled && !isStreaming && value.trim()) onSend();
    }
  };

  const handleInput = (event) => {
    onChange(event.target.value);
    // Auto-resize
    const el = textareaRef.current;
    if (el) {
      el.style.height = 'auto';
      el.style.height = `${Math.min(el.scrollHeight, 180)}px`;
    }
  };

  return (
    <div className="border-t border-slate-200 bg-white px-4 py-4 sm:px-6">
      <div className="mx-auto max-w-4xl">
        <div className="flex items-end gap-3 rounded-xl border border-slate-200 bg-white px-3 py-2 shadow-sm focus-within:border-slate-400 focus-within:ring-4 focus-within:ring-slate-100">
          <label htmlFor="chat-message" className="sr-only">
            Message
          </label>
          <textarea
            ref={textareaRef}
            id="chat-message"
            rows={1}
            value={value}
            onChange={handleInput}
            onKeyDown={handleKeyDown}
            placeholder="Ask a question about your documents…"
            disabled={disabled}
            className="max-h-[180px] min-h-[44px] flex-1 resize-none bg-transparent px-1 py-2.5 text-sm text-slate-900 outline-none placeholder:text-slate-400 disabled:opacity-60"
          />
          {isStreaming ? (
            <Button
              type="button"
              variant="secondary"
              onClick={onStop}
              className="mb-0.5 flex-none"
              aria-label="Stop generating"
            >
              Stop
            </Button>
          ) : (
            <Button
              type="button"
              onClick={onSend}
              disabled={disabled || !value.trim()}
              className="mb-0.5 flex-none"
              aria-label="Send message"
            >
              <SendHorizontal className="h-4 w-4" aria-hidden="true" />
              <span className="hidden sm:inline">Send</span>
            </Button>
          )}
        </div>
        <p className="mt-2 text-center text-xs text-slate-400">
          Answers are based on your uploaded documents. Press Enter to send, Shift+Enter for a new line.
        </p>
      </div>
    </div>
  );
}
