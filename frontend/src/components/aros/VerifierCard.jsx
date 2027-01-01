import { Eye, EyeOff, ShieldCheck } from "lucide-react";
import { Badge } from "./DecisionLog";

const Row = ({ label, value, tone, id }) => (
  <div className="flex justify-between items-baseline py-1 border-b border-[#1B1F2E] last:border-0">
    <span className="text-[11px] text-slate-400">{label}</span>
    <span data-testid={id} className={`font-mono text-[11px] ${tone || "text-slate-100"}`}>{value}</span>
  </div>
);

const fmt = (v, fallback = "—") => (v === null || v === undefined ? fallback : String(v));

export const VerifierCard = ({ ev, reveal, setReveal }) => {
  if (!ev) return null;
  const good = "text-[#34D399]", bad = "text-[#F87171]";
  return (
    <div className="panel p-3" data-testid="verifier-verdict-card">
      <div className="flex items-center justify-between mb-2">
        <span className="label-xs flex items-center gap-1.5"><ShieldCheck className="w-3.5 h-3.5 text-[#34D399]" />Independent verifier</span>
        <Badge status={ev.verdict} id="verifier-verdict-badge" />
      </div>
      <div className="font-mono text-[12px] mb-2 text-slate-100" data-testid="verifier-outcome">{ev.outcome.replaceAll("_", " ")}</div>
      <Row label="Fault onset (ground truth)" value={fmt(ev.fault_onset_tick, "none")} id="verifier-onset" />
      <Row label="Prediction lead" value={ev.prediction_lead_ticks != null ? `+${ev.prediction_lead_ticks} ticks` : "—"} tone={ev.prediction_lead_ticks ? good : undefined} id="verifier-lead" />
      <Row label="Predicted node is origin" value={ev.prediction ? (ev.prediction_target_is_origin ? "yes" : "no") : "—"} id="verifier-pred-target" />
      <Row label="Recovery confirmed" value={fmt(ev.recovery_confirmed_at_tick, ev.outcome === "PREVENTED_BEFORE_IMPACT" ? "n/a · prevented" : "pending")} id="verifier-recovery" />
      <Row label="Executed / failed actions" value={`${ev.executed_actions} / ${ev.failed_actions}`} id="verifier-actions" />
      <Row label="Misdirected actions" value={ev.misdirected_actions} tone={ev.misdirected_actions ? bad : good} id="verifier-misdirected" />
      <Row label="False interventions" value={ev.false_interventions} tone={ev.false_interventions ? bad : good} id="verifier-false" />
      <Row label="Missing receipts" value={ev.missing_action_receipts.length} tone={ev.missing_action_receipts.length ? bad : good} id="verifier-missing" />
      <Row label="Degraded node-ticks" value={ev.degraded_node_ticks} id="verifier-dnt" />
      <Row label="Ledger chain" value={ev.ledger_integrity ? "VALID" : "BROKEN"} tone={ev.ledger_integrity ? good : bad} id="verifier-ledger" />
      <button onClick={() => setReveal(!reveal)} data-testid="verifier-reveal-toggle"
        className="mt-2 w-full flex items-center justify-center gap-2 text-[11px] font-mono border border-dashed border-[#DC2626]/60 text-[#F87171] py-1.5 hover:bg-[rgba(239,68,68,.08)] transition-colors">
        {reveal ? <EyeOff className="w-3.5 h-3.5" /> : <Eye className="w-3.5 h-3.5" />}
        {reveal ? "Hide" : "Reveal"} hidden fault origin
      </button>
      {reveal && (
        <div className="mt-2 space-y-1 rise" data-testid="verifier-origins">
          {ev.fault_origins.length === 0 && <div className="font-mono text-[11px] text-slate-400">No fault injected (healthy control)</div>}
          {ev.fault_origins.map((o) => (
            <div key={o.node} className="font-mono text-[11px] text-slate-300">
              <span className="text-[#F87171]">{o.node}</span> · {o.family} · remedy {o.remedy} · {o.mitigated ? `mitigated T${o.mitigated_tick}` : "unmitigated"}
            </div>
          ))}
        </div>
      )}
    </div>
  );
};
