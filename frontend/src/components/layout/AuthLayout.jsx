import { MessageSquareText } from 'lucide-react';
import { APP_NAME } from '../../lib/config';

export default function AuthLayout({ eyebrow, title, description, children, footer }) {
  return (
    <div className="min-h-screen bg-[#f6f7f9] px-4 py-8 sm:px-6">
      <div className="mx-auto flex min-h-[calc(100vh-4rem)] w-full max-w-6xl items-center justify-center">
        <div className="grid w-full overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-[0_1px_2px_rgba(15,23,42,0.04),0_12px_32px_rgba(15,23,42,0.06)] lg:grid-cols-2">
          <div className="flex flex-col justify-between bg-slate-900 px-8 py-10 text-white sm:px-10 lg:px-12 lg:py-12">
            <div>
              <div className="flex items-center gap-3">
                <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-white/10 ring-1 ring-white/15">
                  <MessageSquareText className="h-5 w-5 text-white" aria-hidden="true" />
                </div>
                <span className="text-lg font-semibold tracking-tight">{APP_NAME}</span>
              </div>
              <div className="mt-16 max-w-md">
                <p className="text-sm font-medium uppercase tracking-[0.18em] text-slate-300">
                  Document intelligence
                </p>
                <h1 className="mt-4 text-3xl font-semibold leading-tight tracking-tight sm:text-4xl">
                  Answers grounded in your documents.
                </h1>
                <p className="mt-4 text-base leading-7 text-slate-300">
                  Upload knowledge, ask questions in plain language, and get responses with
                  clear source citations your team can trust.
                </p>
              </div>
            </div>
            <div className="mt-12 grid grid-cols-3 gap-6 border-t border-white/10 pt-8 text-sm">
              <div>
                <p className="font-semibold text-white">Private</p>
                <p className="mt-1 text-slate-400">Workspace-scoped access</p>
              </div>
              <div>
                <p className="font-semibold text-white">Cited</p>
                <p className="mt-1 text-slate-400">Answers with sources</p>
              </div>
              <div>
                <p className="font-semibold text-white">Fast</p>
                <p className="mt-1 text-slate-400">Upload and ask in minutes</p>
              </div>
            </div>
          </div>

          <div className="flex items-center px-6 py-10 sm:px-10 lg:px-12">
            <div className="w-full max-w-md">
              {eyebrow && (
                <p className="text-sm font-medium text-slate-500">{eyebrow}</p>
              )}
              <h2 className="mt-2 text-2xl font-semibold tracking-tight text-slate-900">
                {title}
              </h2>
              {description && (
                <p className="mt-2 text-sm leading-6 text-slate-500">{description}</p>
              )}
              <div className="mt-8">{children}</div>
              {footer && <div className="mt-6">{footer}</div>}
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
