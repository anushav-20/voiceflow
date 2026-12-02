/** Dependency-free SVG bar chart with an accessible text alternative. */
export function BarChart({ data, label, color = '#6366f1' }: { data: { label: string; value: number }[]; label: string; color?: string }) {
  const max = Math.max(1, ...data.map((d) => d.value));
  const w = 520, h = 140, bw = data.length ? Math.min(32, (w - 20) / data.length - 4) : 0;
  return (
    <figure>
      <svg viewBox={`0 0 ${w} ${h + 22}`} role="img" aria-label={label} className="w-full">
        {data.map((d, i) => {
          const bh = (d.value / max) * h;
          const x = 10 + i * ((w - 20) / data.length);
          return (
            <g key={d.label}>
              <rect x={x} y={h - bh} width={bw} height={bh} rx={3} fill={color}><title>{`${d.label}: ${d.value}`}</title></rect>
              {(i % Math.ceil(data.length / 8) === 0) && <text x={x} y={h + 14} fontSize="9" fill="currentColor" opacity=".6">{d.label.slice(5)}</text>}
            </g>
          );
        })}
      </svg>
      <figcaption className="sr-only">{label}: {data.map((d) => `${d.label} ${d.value}`).join(', ')}</figcaption>
    </figure>
  );
}

export function Meter({ value, max, label }: { value: number; max: number; label: string }) {
  const pct = Math.min(100, max ? (value / max) * 100 : 0);
  return (
    <div role="progressbar" aria-label={label} aria-valuenow={Math.round(pct)} aria-valuemin={0} aria-valuemax={100} className="h-2 w-full overflow-hidden rounded-full bg-slate-200 dark:bg-slate-800">
      <div className={`h-full rounded-full ${pct > 90 ? 'bg-red-500' : pct > 70 ? 'bg-amber-500' : 'bg-brand-500'}`} style={{ width: `${pct}%` }} />
    </div>
  );
}
