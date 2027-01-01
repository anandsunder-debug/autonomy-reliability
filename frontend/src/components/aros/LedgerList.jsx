import { Link2 } from "lucide-react";
import { short } from "@/lib/aros";

const TYPE_COLOR = {
  topology_accepted: "#38BDF8", telemetry_observed: "#64748B", decision_recorded: "#94A3B8",
  dispatch_recorded: "#A855F7", prediction_recorded: "#38BDF8", ground_truth_sample: "#F59E0B", verification_recorded: "#34D399",
};

export const LedgerList = ({ ledger, tick, ticks }) => {
  const upto = tick + 1 >= ticks ? Infinity : tick + 1;
  const events = ledger.events.filter((e) => e.tick <= upto && (e.type !== "verification_recorded" || upto === Infinity));
  const rows = events.slice(-60).reverse();
  return (
    <div className="panel p-3" data-testid="evidence-ledger-container">
      <div className="flex justify-between items-baseline mb-2">
        <span className="label-xs flex items-center gap-1.5"><Link2 className="w-3.5 h-3.5" />Evidence ledger</span>
        <span className="font-mono text-[10px] text-slate-400" data-testid="ledger-count">{events.length}/{ledger.length} events</span>
      </div>
      <div className="font-mono text-[10px] text-slate-400 mb-2 break-all" data-testid="ledger-head">head {short(ledger.head, 16)}</div>
      <div className="max-h-52 overflow-y-auto thin-scroll space-y-0.5 pr-1">
        {rows.map((e) => (
          <div key={e.seq} className="grid grid-cols-[34px_1fr] gap-1 font-mono text-[10px] py-0.5" data-testid={`ledger-row-${e.seq}`}>
            <span className="text-slate-600">#{e.seq}</span>
            <div className="min-w-0">
              <span style={{ color: TYPE_COLOR[e.type] }}>{e.type}</span><span className="text-slate-600"> · T{e.tick}</span>
              <div className="text-slate-500 truncate">{short(e.previous, 6)} → <span className="text-slate-300">{short(e.sha256, 6)}</span></div>
            </div>
          </div>
        ))}
      </div>
    </div>
  );
};
