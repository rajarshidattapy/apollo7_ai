"use client";

import type { InspectorPayload } from "@/lib/mock/dashboard";

export function NodeInspector({
  payload,
  onClose,
}: {
  payload: InspectorPayload;
  onClose: () => void;
}) {
  const ring = Math.max(0, Math.min(100, payload.confidence));

  return (
    <aside
      className="absolute right-3 top-3 z-30 w-[220px] border border-line bg-ink/95 p-2.5 backdrop-blur-sm cutout"
      aria-label="Director inspector"
    >
      <div className="flex items-start justify-between gap-2">
        <div className="min-w-0">
          <p className="font-mono text-[8px] uppercase tracking-[0.18em] text-accent">
            Director lens
          </p>
          <h2 className="mt-0.5 truncate font-display text-lg leading-none text-paper">
            {payload.title}
          </h2>
        </div>
        <button
          type="button"
          onClick={onClose}
          className="shrink-0 font-mono text-[8px] uppercase tracking-[0.14em] text-muted hover:text-paper"
        >
          Close
        </button>
      </div>

      <div className="mt-2.5 flex items-center gap-2.5">
        <ConfidenceRing value={ring} />
        <div>
          <p className="font-mono text-[8px] uppercase tracking-[0.14em] text-muted">
            Confidence
          </p>
          <p className="font-display text-xl leading-none text-paper">{ring}%</p>
        </div>
      </div>

      <dl className="mt-2.5 space-y-1.5 border-t border-line pt-2">
        <Field label="Reasoning" value={payload.reasoning} />
        <Field label="Task" value={payload.currentTask} />
        <Field label="Agent" value={payload.delegatedAgent} />
        <Field label="Outcome" value={payload.expectedOutcome} />
      </dl>
    </aside>
  );
}

function Field({ label, value }: { label: string; value: string }) {
  return (
    <div>
      <dt className="font-mono text-[8px] uppercase tracking-[0.14em] text-muted">
        {label}
      </dt>
      <dd className="mt-0.5 line-clamp-2 text-[11px] leading-snug text-paper">
        {value}
      </dd>
    </div>
  );
}

function ConfidenceRing({ value }: { value: number }) {
  const size = 40;
  const r = 14;
  const c = 2 * Math.PI * r;
  const offset = c - (value / 100) * c;
  const mid = size / 2;

  return (
    <svg
      width={size}
      height={size}
      viewBox={`0 0 ${size} ${size}`}
      className="shrink-0 animate-heartbeat"
    >
      <circle
        cx={mid}
        cy={mid}
        r={r}
        fill="none"
        stroke="#2a2a2a"
        strokeWidth="2.5"
      />
      <circle
        cx={mid}
        cy={mid}
        r={r}
        fill="none"
        stroke="#e10600"
        strokeWidth="2.5"
        strokeLinecap="square"
        strokeDasharray={c}
        strokeDashoffset={offset}
        transform={`rotate(-90 ${mid} ${mid})`}
      />
    </svg>
  );
}
