import { BookOpen } from 'lucide-react';

export default function CitationList({ citations }) {
  if (!citations || citations.length === 0) return null;

  return (
    <div className="mt-4 border-t border-slate-200/80 pt-3">
      <p className="mb-2 flex items-center gap-2 text-xs font-semibold uppercase tracking-[0.12em] text-slate-500">
        <BookOpen className="h-3.5 w-3.5" aria-hidden="true" />
        Sources
      </p>
      <ul className="space-y-2">
        {citations.map((citation, index) => (
          <li
            key={`${citation.chunk_id || citation.document_id || 'cite'}-${index}`}
            className="rounded-lg border border-slate-200 bg-slate-50 px-3 py-2"
          >
            <div className="flex min-w-0 items-start gap-2">
              <span className="mt-0.5 inline-flex h-5 min-w-5 flex-none items-center justify-center rounded bg-white px-1 text-[11px] font-semibold text-slate-600 ring-1 ring-slate-200">
                {index + 1}
              </span>
              <div className="min-w-0">
                <p className="truncate text-xs font-medium text-slate-800">
                  {citation.filename || 'Document'}
                  {citation.page_number ? (
                    <span className="font-normal text-slate-500"> · Page {citation.page_number}</span>
                  ) : null}
                </p>
                {citation.snippet && (
                  <p className="mt-1 text-xs leading-5 text-slate-500 line-clamp-2">
                    {citation.snippet}
                  </p>
                )}
              </div>
            </div>
          </li>
        ))}
      </ul>
    </div>
  );
}
