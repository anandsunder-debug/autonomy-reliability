import { STATUS_STYLE } from "@/lib/aros";

export const Badge = ({ status, id }) => (
  <span data-testid={id} className={`font-mono text-[10px] font-semibold px-1.5 py-0.5 border ${STATUS_STYLE[status] || STATUS_STYLE.ABSTAIN}`}>{status}</span>
);

export const DecisionLog = ({ frames, tick, onPick }) => {
  const rows = frames.slice(0, tick + 1).reverse();
  return (
    <div className="panel p-3" data-testid="decision-log-stream">
      <div className="label-xs mb-2">Policy gate decisions</div>
      <div className="max-h-56 overflow-y-auto thin-scroll space-y-1 pr-1">
        {rows.map((f) => {
          const d = f.decision;
          return (
            <button key={f.tick} onClick={() => onPick(f.tick - 1)} data-testid={`decision-row-${f.tick}`}
              className={`w-full text-left p-1.5 border transition-colors duration-150 ${f.tick === tick + 1 ? "border-[#3A425E] bg-[#171A26]" : "border-transparent hover:bg-[#171A26]"}`}>
              <div className="flex items-center gap-2">
                <span className="font-mono text-[10px] text-slate-500 w-7">T{f.tick}</span>
                <Badge status={d.status} id={`decision-status-${f.tick}`} />
                <span className="font-mono text-[10px] text-slate-400 truncate">{d.reason}</span>
              </div>
              {(f.receipts.length > 0 || d.blocked.length > 0 || f.prediction) && (
                <div className="pl-9 mt-1 space-y-0.5">
                  {f.prediction && <div className="font-mono text-[10px] text-[#38BDF8]">◆ prediction: {f.prediction.node} breaches ~T{f.prediction.predicted_breach_tick}</div>}
                  {f.receipts.map((r) => (
                    <div key={r.action_id} className={`font-mono text-[10px] ${r.status === "executed" ? "text-[#C084FC]" : "text-[#F87171]"}`}>
                      → {r.action}({r.target}) via {r.actuator}: {r.status}{r.http_status ? ` · HTTP ${r.http_status}` : ""}
                    </div>
                  ))}
                  {d.blocked.map((b, i) => <div key={i} className="font-mono text-[10px] text-[#FBBF24]">✕ {b.action}({b.target}): {b.reason}</div>)}
                </div>
              )}
            </button>
          );
        })}
      </div>
    </div>
  );
};
