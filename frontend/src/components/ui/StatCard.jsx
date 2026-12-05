import { Card } from './Card';
import { cn } from '../../lib/cn';

const toneStyles = {
  slate: 'bg-slate-100 text-slate-700',
  blue: 'bg-blue-50 text-blue-700',
  green: 'bg-emerald-50 text-emerald-700',
  rose: 'bg-rose-50 text-rose-700',
  amber: 'bg-amber-50 text-amber-700',
};

export default function StatCard({ label, value, icon: Icon, tone = 'slate', description }) {
  return (
    <Card className="p-5">
      <div className="flex items-start justify-between gap-4">
        <div>
          <p className="text-sm font-medium text-slate-500">{label}</p>
          <p className="mt-2 text-3xl font-semibold tracking-tight text-slate-900">{value}</p>
          {description && <p className="mt-2 text-xs text-slate-500">{description}</p>}
        </div>
        {Icon && (
          <div
            className={cn(
              'flex h-10 w-10 flex-none items-center justify-center rounded-lg',
              toneStyles[tone] || toneStyles.slate,
            )}
          >
            <Icon className="h-5 w-5" aria-hidden="true" />
          </div>
        )}
      </div>
    </Card>
  );
}
