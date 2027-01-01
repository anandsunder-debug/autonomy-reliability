import { useState } from "react";
import { Loader2, Terminal, ShieldAlert } from "lucide-react";
import { http, errMsg } from "@/lib/aros";
import { toast } from "sonner";

const PRESETS = [
  "k8s/apis/apps/v1/namespaces/workers/deployments",
  "k8s/api/v1/namespaces/workers/pods",
  "k8s/api/v1/namespaces/data/services",
  "k8s/api/v1/nodes",
  "prom/api/v1/query?query=max by (deployment) (aros_request_latency_ms)",
  "prom/api/v1/query?query=aros_pressure_ratio{namespace=\"data\"}",
];

export const ApiConsole = ({ cid, onChange }) => {
  const [path, setPath] = useState(PRESETS[0]);
  const [out, setOut] = useState(null);
  const [busy, setBusy] = useState(false);
  const [rbac, setRbac] = useState(null);
  const send = async (p = path) => {
    setBusy(true);
    try { const { data } = await http.get(`/mock-clusters/${cid}/console`, { params: { path: p } }); setOut(data); onChange?.(); }
    catch (e) { toast.error(errMsg(e)); } finally { setBusy(false); }
  };
  const check = async () => {
    try { const { data } = await http.post(`/mock-clusters/${cid}/rbac-check`); setRbac(data.checks); onChange?.(); } catch (e) { toast.error(errMsg(e)); }
  };
  const text = out ? JSON.stringify(out.body, null, 2) : "";
  return (
    <div className="panel p-4 space-y-3" data-testid="api-console">
      <div className="label-xs flex items-center gap-1.5"><Terminal className="w-3.5 h-3.5" />API console · read-only token</div>
      <div className="flex flex-wrap gap-1">
        {PRESETS.map((p, i) => (
          <button key={p} onClick={() => { setPath(p); send(p); }} data-testid={`console-preset-${i}`}
            className="font-mono text-[10px] px-1.5 py-0.5 border border-[#232738] text-slate-400 hover:text-slate-100 hover:border-[#3A425E] transition-colors truncate max-w-[260px]">GET /{p}</button>
        ))}
      </div>
      <div className="flex gap-1">
        <span className="h-9 px-2 flex items-center font-mono text-[11px] text-[#34D399] border border-[#232738] bg-[#171A26]">GET /</span>
        <input value={path} onChange={(e) => setPath(e.target.value)} onKeyDown={(e) => e.key === "Enter" && send()} data-testid="console-path-input"
          className="flex-1 min-w-0 h-9 bg-[#171A26] border border-[#232738] px-2 font-mono text-[11px] outline-none focus:border-[#38BDF8]" />
        <button onClick={() => send()} disabled={busy} data-testid="console-send-btn" className="h-9 px-3 bg-[#38BDF8] text-[#090A0F] text-sm font-semibold hover:bg-[#7DD3FC] transition-colors disabled:opacity-50">
          {busy ? <Loader2 className="w-4 h-4 animate-spin" /> : "Send"}
        </button>
      </div>
      {out && (
        <div data-testid="console-response">
          <div className={`font-mono text-[11px] mb-1 ${out.status === 200 ? "text-[#34D399]" : "text-[#F87171]"}`} data-testid="console-status">HTTP {out.status} · {text.length.toLocaleString()} chars</div>
          <pre className="max-h-72 overflow-auto thin-scroll bg-[#090A0F] border border-[#1B1F2E] p-2 font-mono text-[10px] text-slate-300">{text.slice(0, 20000)}{text.length > 20000 ? "\n… truncated" : ""}</pre>
        </div>
      )}
      <div className="pt-3 border-t border-[#232738]">
        <button onClick={check} data-testid="rbac-check-btn" className="flex items-center gap-2 text-[12px] font-mono text-[#FBBF24] border border-dashed border-[#D97706]/70 px-2.5 py-1.5 hover:bg-[rgba(245,158,11,.08)] transition-colors">
          <ShieldAlert className="w-3.5 h-3.5" />Try writing with the telemetry token
        </button>
        {rbac && (
          <div className="mt-2 space-y-1" data-testid="rbac-results">
            {rbac.map((c, i) => (
              <div key={i} className="font-mono text-[10px] grid grid-cols-[40px_1fr] gap-2">
                <span className={c.status === 200 ? "text-[#34D399]" : "text-[#F87171]"}>{c.status}</span>
                <span className="text-slate-400 break-all">{c.token}: {c.request} — {c.message}</span>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
};
