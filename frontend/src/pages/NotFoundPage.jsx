import { Link } from 'react-router-dom';
import Button from '../components/ui/Button';

export default function NotFoundPage() {
  return (
    <div className="flex min-h-[60vh] flex-col items-center justify-center px-6 py-16 text-center">
      <p className="text-sm font-semibold uppercase tracking-[0.18em] text-slate-500">404</p>
      <h1 className="mt-3 text-3xl font-semibold tracking-tight text-slate-900">Page not found</h1>
      <p className="mt-3 max-w-md text-sm leading-6 text-slate-500">
        The page youâ€™re looking for doesnâ€™t exist or may have been moved.
      </p>
      <div className="mt-8">
        <Button as={Link} to="/app">
          Go to dashboard
        </Button>
      </div>
    </div>
  );
}

