import { cn } from '../../lib/cn';

export default function Spinner({ size = 'md', className, label = 'Loading' }) {
  const sizes = {
    sm: 'h-4 w-4 border-2',
    md: 'h-6 w-6 border-2',
    lg: 'h-10 w-10 border-[3px]',
  };
  return (
    <span
      role="status"
      aria-label={label}
      className={cn('inline-flex items-center justify-center', className)}
    >
      <span
        className={cn(
          'animate-spin rounded-full border-slate-200 border-t-slate-700',
          sizes[size] || sizes.md,
        )}
      />
      <span className="sr-only">{label}</span>
    </span>
  );
}
