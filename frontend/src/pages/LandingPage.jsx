import { Link } from 'react-router-dom';
import {
  ArrowRight,
  FileText,
  MessageSquareText,
  ShieldCheck,
  Sparkles,
  Upload,
  Search,
  Quote,
} from 'lucide-react';
import { APP_NAME } from '../lib/config';
import Button from '../components/ui/Button';

const features = [
  {
    icon: Upload,
    title: 'Upload your knowledge',
    description:
      'Add PDF and TXT documents. Files are processed in the background so you can keep working.',
  },
  {
    icon: Search,
    title: 'Ask in plain language',
    description:
      'Chat naturally with your documents and get clear, grounded answers in seconds.',
  },
  {
    icon: Quote,
    title: 'Answers with sources',
    description:
      'Every response can include citations, so you can verify where information came from.',
  },
  {
    icon: ShieldCheck,
    title: 'Private workspace',
    description:
      'Your documents, conversations, and knowledge base are scoped to your account.',
  },
];

const steps = [
  { step: '01', title: 'Create an account', description: 'Sign in securely with Firebase.' },
  { step: '02', title: 'Upload documents', description: 'Drop in PDFs or text files.' },
  { step: '03', title: 'Start chatting', description: 'Ask questions and get cited answers.' },
];

export default function LandingPage() {
  return (
    <div className="min-h-screen bg-[#f6f7f9] text-slate-900">
      <header className="border-b border-slate-200/80 bg-white/90 backdrop-blur">
        <div className="mx-auto flex h-16 max-w-7xl items-center justify-between px-4 sm:px-6 lg:px-8">
          <Link to="/" className="flex items-center gap-3">
            <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-slate-900 text-white">
              <MessageSquareText className="h-5 w-5" aria-hidden="true" />
            </div>
            <span className="text-base font-semibold tracking-tight">{APP_NAME}</span>
          </Link>
          <div className="flex items-center gap-3">
            <Link
              to="/login"
              className="hidden rounded-lg px-3 py-2 text-sm font-medium text-slate-600 hover:bg-slate-100 hover:text-slate-900 sm:inline-flex"
            >
              Sign in
            </Link>
            <Button as={Link} to="/register" size="md">
              Get started
              <ArrowRight className="h-4 w-4" aria-hidden="true" />
            </Button>
          </div>
        </div>
      </header>

      <main>
        <section className="relative overflow-hidden">
          <div className="absolute inset-0 bg-[radial-gradient(ellipse_at_top,_rgba(15,23,42,0.06),_transparent_60%)]" aria-hidden="true" />
          <div className="mx-auto grid max-w-7xl gap-12 px-4 py-16 sm:px-6 sm:py-20 lg:grid-cols-2 lg:items-center lg:gap-16 lg:px-8 lg:py-24">
            <div className="relative">
              <div className="inline-flex items-center gap-2 rounded-full border border-slate-200 bg-white px-3 py-1 text-xs font-medium text-slate-600 shadow-sm">
                <Sparkles className="h-3.5 w-3.5 text-slate-700" aria-hidden="true" />
                AI answers grounded in your documents
              </div>
              <h1 className="mt-6 text-4xl font-semibold leading-tight tracking-tight text-slate-900 sm:text-5xl">
                Your documents,
                <span className="block text-slate-600">ready to answer.</span>
              </h1>
              <p className="mt-5 max-w-xl text-base leading-7 text-slate-600 sm:text-lg">
                Upload files, ask questions, and get trustworthy answers with source citations.
                A clean workspace built for teams who need clarity, not guesswork.
              </p>
              <div className="mt-8 flex flex-col gap-3 sm:flex-row sm:items-center">
                <Button as={Link} to="/register" size="lg">
                  Create free account
                  <ArrowRight className="h-4 w-4" aria-hidden="true" />
                </Button>
                <Button as={Link} to="/login" variant="secondary" size="lg">
                  Sign in
                </Button>
              </div>
              <div className="mt-8 flex flex-wrap items-center gap-x-6 gap-y-3 text-sm text-slate-500">
                <span className="flex items-center gap-2">
                  <ShieldCheck className="h-4 w-4 text-slate-400" aria-hidden="true" />
                  Secure sign-in
                </span>
                <span className="flex items-center gap-2">
                  <FileText className="h-4 w-4 text-slate-400" aria-hidden="true" />
                  PDF & TXT support
                </span>
                <span className="flex items-center gap-2">
                  <Quote className="h-4 w-4 text-slate-400" aria-hidden="true" />
                  Source citations
                </span>
              </div>
            </div>

            <div className="relative">
              <div className="rounded-2xl border border-slate-200 bg-white p-4 shadow-[0_1px_2px_rgba(15,23,42,0.04),0_20px_48px_rgba(15,23,42,0.08)] sm:p-6">
                <div className="flex items-center justify-between border-b border-slate-100 pb-4">
                  <div>
                    <p className="text-sm font-semibold text-slate-900">Workspace chat</p>
                    <p className="text-xs text-slate-500">Grounded in your documents</p>
                  </div>
                  <span className="inline-flex items-center gap-1.5 rounded-full bg-emerald-50 px-2.5 py-1 text-xs font-medium text-emerald-700 ring-1 ring-emerald-200">
                    <span className="h-1.5 w-1.5 rounded-full bg-emerald-500" />
                    Ready
                  </span>
                </div>
                <div className="space-y-4 py-5">
                  <div className="flex justify-end">
                    <div className="max-w-[85%] rounded-2xl rounded-tr-md bg-slate-900 px-4 py-3 text-sm text-white">
                      What are the key points from the onboarding guide?
                    </div>
                  </div>
                  <div className="flex gap-3">
                    <div className="flex h-8 w-8 flex-none items-center justify-center rounded-full bg-slate-100 text-slate-700 ring-1 ring-slate-200">
                      <MessageSquareText className="h-4 w-4" />
                    </div>
                    <div className="max-w-[85%] rounded-2xl rounded-tl-md border border-slate-200 bg-slate-50 px-4 py-3 text-sm text-slate-700">
                      <p className="leading-6">
                        Based on the onboarding guide, the key points are:
                      </p>
                      <ul className="mt-2 list-disc space-y-1 pl-5 text-slate-600">
                        <li>Complete account setup and invite your team.</li>
                        <li>Upload your source documents to the workspace.</li>
                        <li>Ask questions and review cited answers.</li>
                      </ul>
                      <div className="mt-3 flex flex-wrap gap-2">
                        <span className="rounded-md bg-white px-2 py-1 text-[11px] font-medium text-slate-600 ring-1 ring-slate-200">
                          Source: onboarding-guide.pdf, p.2
                        </span>
                      </div>
                    </div>
                  </div>
                </div>
                <div className="rounded-xl border border-slate-200 bg-white px-4 py-3 text-sm text-slate-400">
                  Ask a question about your documents…
                </div>
              </div>
            </div>
          </div>
        </section>

        <section className="border-y border-slate-200 bg-white">
          <div className="mx-auto max-w-7xl px-4 py-16 sm:px-6 lg:px-8 lg:py-20">
            <div className="max-w-2xl">
              <p className="text-sm font-semibold uppercase tracking-[0.16em] text-slate-500">Why {APP_NAME}</p>
              <h2 className="mt-3 text-3xl font-semibold tracking-tight text-slate-900">
                Built for clear, reliable answers
              </h2>
              <p className="mt-3 text-base leading-7 text-slate-600">
                Everything you need to turn documents into a helpful, searchable assistant.
              </p>
            </div>
            <div className="mt-10 grid gap-6 sm:grid-cols-2 xl:grid-cols-4">
              {features.map((feature) => {
                const Icon = feature.icon;
                return (
                  <div
                    key={feature.title}
                    className="rounded-xl border border-slate-200 bg-slate-50/50 p-6"
                  >
                    <div className="flex h-10 w-10 items-center justify-center rounded-lg bg-white text-slate-700 ring-1 ring-slate-200">
                      <Icon className="h-5 w-5" aria-hidden="true" />
                    </div>
                    <h3 className="mt-4 text-base font-semibold text-slate-900">{feature.title}</h3>
                    <p className="mt-2 text-sm leading-6 text-slate-600">{feature.description}</p>
                  </div>
                );
              })}
            </div>
          </div>
        </section>

        <section>
          <div className="mx-auto max-w-7xl px-4 py-16 sm:px-6 lg:px-8 lg:py-20">
            <div className="grid gap-10 lg:grid-cols-2 lg:items-center">
              <div>
                <p className="text-sm font-semibold uppercase tracking-[0.16em] text-slate-500">How it works</p>
                <h2 className="mt-3 text-3xl font-semibold tracking-tight text-slate-900">
                  From upload to answer in minutes
                </h2>
                <p className="mt-3 text-base leading-7 text-slate-600">
                  A simple flow that keeps your team focused on the work that matters.
                </p>
                <div className="mt-8 space-y-5">
                  {steps.map((item) => (
                    <div key={item.step} className="flex gap-4">
                      <div className="flex h-9 w-9 flex-none items-center justify-center rounded-lg bg-slate-900 text-xs font-semibold text-white">
                        {item.step}
                      </div>
                      <div>
                        <p className="text-sm font-semibold text-slate-900">{item.title}</p>
                        <p className="mt-1 text-sm text-slate-600">{item.description}</p>
                      </div>
                    </div>
                  ))}
                </div>
              </div>
              <div className="rounded-2xl border border-slate-200 bg-slate-900 p-8 text-white shadow-lg">
                <p className="text-sm font-medium text-slate-300">Ready when you are</p>
                <h3 className="mt-3 text-2xl font-semibold tracking-tight">
                  Start building your knowledge workspace today.
                </h3>
                <p className="mt-3 text-sm leading-6 text-slate-300">
                  Create an account, upload your first document, and ask your first question.
                  No complicated setup.
                </p>
                <div className="mt-8 flex flex-col gap-3 sm:flex-row">
                  <Button
                    as={Link}
                    to="/register"
                    className="bg-white text-slate-900 hover:bg-slate-100 focus-visible:outline-white"
                  >
                    Get started
                  </Button>
                  <Button
                    as={Link}
                    to="/login"
                    variant="ghost"
                    className="text-white hover:bg-white/10 hover:text-white focus-visible:outline-white"
                  >
                    Sign in
                  </Button>
                </div>
              </div>
            </div>
          </div>
        </section>
      </main>

      <footer className="border-t border-slate-200 bg-white">
        <div className="mx-auto flex max-w-7xl flex-col items-center justify-between gap-4 px-4 py-8 text-sm text-slate-500 sm:flex-row sm:px-6 lg:px-8">
          <p>© {new Date().getFullYear()} {APP_NAME}. All rights reserved.</p>
          <div className="flex items-center gap-5">
            <Link to="/login" className="hover:text-slate-900">Sign in</Link>
            <Link to="/register" className="hover:text-slate-900">Create account</Link>
          </div>
        </div>
      </footer>
    </div>
  );
}
