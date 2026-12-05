import { AlertCircle, CheckCircle2, Info } from 'lucide-react';
import { cn } from '../../lib/cn';

const styles = {
  error: {
    wrapper: 'border-rose-200 bg-rose-50 text-rose-800',
    icon: AlertCircle,
  },
  success: {
    wrapper: 'border-emerald-200 bg-emerald-50 text-emerald-800',
    icon: CheckCircle2,
  },
  info: {
    wrapper: 'border-slate-200 bg-slate-50 text-slate-700',
    icon: Info,
  },
};

export default function Alert({ variant = 'info', title, children, className }) {
  const style = styles[variant] || styles.info;
  const Icon = style.icon;
  return (
    <div
      role={variant === 'error' ? 'alert' : 'status'}
      className={cn(
        'flex gap-3 rounded-lg border px-4 py-3 text-sm',
        style.wrapper,
        className,
      )}
    >
      <Icon className="mt-0.5 h-4 w-4 flex-none" aria-hidden="true" />
      <div className="min-w-0">
        {title && <p className="font-medium">{title}</p>}
        {children && <div className={cn(title && 'mt-0.5')}>{children}</div>}
      </div>
    </div>
  );
}
