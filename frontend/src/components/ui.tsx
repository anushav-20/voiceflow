import Link from 'next/link';

export const Spinner = () => <div role="status" aria-label="Loading" className="h-5 w-5 animate-spin rounded-full border-2 border-slate-300 border-t-brand-600" />;

export function Loading({ error, loading, children }: { error?: string | null; loading: boolean; children: React.ReactNode }) {
  if (loading) return <div className="flex justify-center p-10"><Spinner /></div>;
  if (error) return <p role="alert" className="rounded-lg bg-red-50 p-3 text-sm text-red-700 dark:bg-red-950 dark:text-red-300">{error}</p>;
  return <>{children}</>;
}

export const PageTitle = ({ title, children }: { title: string; children?: React.ReactNode }) => (
  <div className="mb-6 flex flex-wrap items-center justify-between gap-3"><h1 className="text-2xl font-semibold tracking-tight">{title}</h1><div className="flex gap-2">{children}</div></div>
);

export const Stat = ({ label, value, hint }: { label: string; value: React.ReactNode; hint?: string }) => (
  <div className="card"><p className="text-xs uppercase tracking-wide text-slate-500">{label}</p><p className="mt-1 text-2xl font-semibold">{value}</p>{hint && <p className="mt-1 text-xs text-slate-500">{hint}</p>}</div>
);

const tone: Record<string, string> = {
  deployed: 'bg-emerald-100 text-emerald-700 dark:bg-emerald-950 dark:text-emerald-300',
  completed: 'bg-emerald-100 text-emerald-700 dark:bg-emerald-950 dark:text-emerald-300',
  positive: 'bg-emerald-100 text-emerald-700 dark:bg-emerald-950 dark:text-emerald-300',
  active: 'bg-sky-100 text-sky-700 dark:bg-sky-950 dark:text-sky-300',
  draft: 'bg-slate-100 text-slate-600 dark:bg-slate-800 dark:text-slate-300',
  neutral: 'bg-slate-100 text-slate-600 dark:bg-slate-800 dark:text-slate-300',
  paused: 'bg-amber-100 text-amber-700 dark:bg-amber-950 dark:text-amber-300',
  failed: 'bg-red-100 text-red-700 dark:bg-red-950 dark:text-red-300',
  negative: 'bg-red-100 text-red-700 dark:bg-red-950 dark:text-red-300',
  admin: 'bg-violet-100 text-violet-700 dark:bg-violet-950 dark:text-violet-300',
};
export const Badge = ({ value }: { value: string }) => <span className={`badge ${tone[value] ?? tone.draft}`}>{value}</span>;

export const Empty = ({ title, href, cta }: { title: string; href?: string; cta?: string }) => (
  <div className="card text-center"><p className="text-slate-500">{title}</p>{href && <Link href={href} className="btn-primary mt-3">{cta}</Link>}</div>
);

export const fmtDuration = (s: number) => (s < 60 ? `${Math.round(s)}s` : `${Math.floor(s / 60)}m ${Math.round(s % 60)}s`);
export const fmtDate = (iso: string) => new Date(iso).toLocaleString(undefined, { dateStyle: 'medium', timeStyle: 'short' });
