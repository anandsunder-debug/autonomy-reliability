const PHASES = [
  ["accept", "Accept topology", "Ingest DAG, build bitset reachability"],
  ["observe", "Observe telemetry", "Sample via telemetry connector"],
  ["assess", "Assess root causes", "Rank hypotheses over the graph"],
  ["plan", "Plan", "Bounded, non-duplicate proposals"],
  ["gate", "Policy gate", "Mode, allowlist, budget, margin"],
  ["dispatch", "Dispatch", "Idempotent actuator calls"],
  ["verify", "Verify", "Independent ground-truth sample"],
  ["persist", "Persist evidence", "SHA-256 hash-linked events"],
];

export const LifecyclePanel = ({ frame, perf }) => {
  const t = frame?.timings_ms || {};
  const max = Math.max(0.001, ...Object.values(t));
  return (
    <div className="panel p-3" data-testid="lifecycle-pipeline-panel">
      <div className="flex justify-between items-baseline mb-2">
        <span className="label-xs">Lifecycle · tick {frame?.tick ?? "—"}</span>
        <span className="font-mono text-[11px] text-slate-400" data-testid="lifecycle-cycle-ms">
          {Object.values(t).reduce((a, b) => a + b, 0).toFixed(2)} ms/cycle
        </span>
      </div>
      <ol className="space-y-1">
        {PHASES.map(([k, label, desc], i) => {
          const ms = k === "accept" ? perf?.accept_topology_ms : t[k];
          const active = k === "dispatch" ? frame?.receipts?.length : k === "gate" ? frame?.decision?.status !== "ABSTAIN" : true;
          return (
            <li key={k} className="group grid grid-cols-[18px_1fr_auto] gap-2 items-center" data-testid={`lifecycle-phase-${k}`}>
              <span className={`font-mono text-[10px] ${active ? "text-[#38BDF8]" : "text-slate-600"}`}>{i + 1}</span>
              <div className="min-w-0">
                <div className={`text-[12px] leading-tight ${active ? "text-slate-100" : "text-slate-500"}`}>{label}</div>
                <div className="h-[3px] bg-[#1B1F2E] mt-1"><div className="h-full bg-[#38BDF8]/70 transition-[width] duration-300" style={{ width: `${k === "accept" ? 100 : Math.min(100, ((ms || 0) / max) * 100)}%` }} /></div>
                <div className="text-[10px] text-slate-500 hidden group-hover:block">{desc}</div>
              </div>
              <span className="font-mono text-[10px] text-slate-400 w-14 text-right">{ms != null ? `${ms.toFixed(3)}` : "—"}</span>
            </li>
          );
        })}
      </ol>
    </div>
  );
};
