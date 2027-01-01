import { useEffect, useState, useCallback } from "react";
import { useNavigate } from "react-router-dom";
import { toast } from "sonner";
import { RefreshCw, CheckCircle2, XCircle, Loader2, ExternalLink } from "lucide-react";
import { http, errMsg, short } from "@/lib/aros";
import { Badge } from "@/components/aros/DecisionLog";

export default function Runs() {
  const nav = useNavigate();
  const [runs, setRuns] = useState(null);
  const [checks, setChecks] = useState({});
  const load = useCallback(async () => {
    try { const { data } = await http.get("/runs"); setRuns(data); } catch (e) { toast.error(errMsg(e)); }
  }, []);
  useEffect(() => { load(); }, [load]);
  const verify = async (id) => {
    setChecks((c) => ({ ...c, [id]: "busy" }));
    try { const { data } = await http.post(`/runs/${id}/replay`); setChecks((c) => ({ ...c, [id]: data.replay })); }
    catch (e) { toast.error(errMsg(e)); setChecks((c) => ({ ...c, [id]: null })); }
  };
  return (
    <main className="p-4 sm:p-6 space-y-6 max-w-[1600px] mx-auto" data-testid="runs-page">
      <div className="rise">
        <h1 className="font-display font-bold tracking-tight text-3xl sm:text-4xl">Ledger & runs</h1>
        <p className="text-sm text-slate-400 mt-1 max-w-2xl">Only the configuration and the ledger head are stored. Replaying re-executes the episode from the seed and checks that the SHA-256 chain reproduces byte-for-byte — determinism as evidence.</p>
      </div>
      <div className="panel overflow-x-auto" data-testid="runs-table">
        <table className="w-full text-[12px]">
          <thead><tr className="text-left label-xs border-b border-[#232738]">
            {["when", "scenario", "planner / telemetry", "nodes", "verdict", "outcome", "actions", "degraded n·t", "ledger head", "determinism", ""].map((h) => <th key={h} className="px-3 py-2 font-semibold">{h}</th>)}
          </tr></thead>
          <tbody className="font-mono">
            {(runs || []).map((r) => {
              const c = checks[r.id];
              return (
                <tr key={r.id} className="border-b border-[#1B1F2E] hover:bg-[#171A26]" data-testid={`run-row-${r.id}`}>
                  <td className="px-3 py-2 text-slate-400 whitespace-nowrap">{new Date(r.created_at).toLocaleString()}</td>
                  <td className="px-3 py-2 text-slate-100">{r.config.fault_family}<span className="text-slate-500"> · sev {r.config.severity} · seed {r.config.seed}</span></td>
                  <td className="px-3 py-2">{r.config.planner}<div className="text-slate-500 text-[10px]">{r.config.telemetry}</div></td>
                  <td className="px-3 py-2">{r.nodes}</td>
                  <td className="px-3 py-2"><Badge status={r.verdict} id={`run-verdict-${r.id}`} /></td>
                  <td className="px-3 py-2 text-slate-300">{r.outcome}</td>
                  <td className="px-3 py-2">{r.metrics.executed_actions}{r.metrics.misdirected_actions ? <span className="text-[#F87171]"> ({r.metrics.misdirected_actions} mis)</span> : ""}</td>
                  <td className="px-3 py-2">{r.metrics.degraded_node_ticks}</td>
                  <td className="px-3 py-2 text-slate-400">{short(r.ledger_head)}</td>
                  <td className="px-3 py-2" data-testid={`run-determinism-${r.id}`}>
                    {c === "busy" ? <Loader2 className="w-4 h-4 animate-spin" /> : c ? (
                      <span className={`flex items-center gap-1 ${c.identical ? "text-[#34D399]" : "text-[#F87171]"}`}>
                        {c.identical ? <CheckCircle2 className="w-3.5 h-3.5" /> : <XCircle className="w-3.5 h-3.5" />}{c.identical ? "IDENTICAL" : "MISMATCH"}
                      </span>
                    ) : (
                      <button onClick={() => verify(r.id)} data-testid={`run-verify-btn-${r.id}`} className="flex items-center gap-1 text-[#38BDF8] hover:underline"><RefreshCw className="w-3.5 h-3.5" />replay & check</button>
                    )}
                  </td>
                  <td className="px-3 py-2">
                    <button onClick={() => nav("/", { state: { replayId: r.id } })} data-testid={`run-open-btn-${r.id}`} className="text-slate-400 hover:text-slate-100"><ExternalLink className="w-4 h-4" /></button>
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
        {runs && runs.length === 0 && <div className="p-6 text-[13px] text-slate-400" data-testid="runs-empty">No saved runs yet. Press “Run episode” in the playground — each run is saved here with its ledger head.</div>}
        {!runs && <div className="p-6 text-slate-400 flex items-center gap-2"><Loader2 className="w-4 h-4 animate-spin" />Loading…</div>}
      </div>
    </main>
  );
}
