import { useState } from "react";

const NS = ["all", "edge", "frontend", "workers", "cache", "data"];

export const DeploymentsTable = ({ deployments: base, snap }) => {
  const [ns, setNs] = useState("all");
  const [changed, setChanged] = useState(false);
  const deployments = snap
    ? base.map((d, i) => ({ ...d, replicas: snap.replicas[i], ready: snap.ready[i], restarted_at: snap.restarted.includes(i) ? d.restarted_at : null }))
    : base;
  const rows = deployments.filter((d) => (ns === "all" || d.namespace === ns) && (!changed || d.replicas !== 2 || d.restarted_at || d.ready < d.replicas));
  return (
    <div className="panel" data-testid="deployments-table">
      <div className="flex flex-wrap items-center gap-1 px-3 py-2 border-b border-[#232738]">
        <span className="label-xs mr-2">Deployments{snap ? ` · at T${snap.tick}` : ""}</span>
        {NS.map((n) => (
          <button key={n} onClick={() => setNs(n)} data-testid={`ns-filter-${n}`}
            className={`font-mono text-[10px] px-1.5 py-0.5 border ${ns === n ? "border-[#38BDF8] text-[#38BDF8]" : "border-[#232738] text-slate-500 hover:text-slate-200"}`}>{n}</button>
        ))}
        <label className="ml-auto flex items-center gap-1.5 font-mono text-[10px] text-slate-400 cursor-pointer">
          <input type="checkbox" checked={changed} onChange={(e) => setChanged(e.target.checked)} data-testid="deployments-changed-only" className="accent-[#38BDF8]" />
          changed / unready only
        </label>
      </div>
      <div className="max-h-[420px] overflow-auto thin-scroll">
        <table className="w-full font-mono text-[11px]">
          <thead className="sticky top-0 bg-[#10121A]"><tr className="text-left label-xs">
            {["namespace/name", "tier", "replicas", "ready", "restartedAt", "aros.io/depends-on"].map((h) => <th key={h} className="px-3 py-1.5 font-semibold">{h}</th>)}
          </tr></thead>
          <tbody>
            {rows.slice(0, 400).map((d) => (
              <tr key={d.name} className="border-t border-[#1B1F2E] hover:bg-[#171A26]" data-testid={`deployment-row-${d.name}`}>
                <td className="px-3 py-1 text-slate-100">{d.namespace}/{d.name}</td>
                <td className="px-3 py-1 text-slate-400">{d.tier}</td>
                <td className={`px-3 py-1 ${d.replicas !== 2 ? "text-[#C084FC] font-semibold" : ""}`}>{d.replicas}</td>
                <td className={`px-3 py-1 ${d.ready < d.replicas ? "text-[#F87171]" : "text-[#34D399]"}`}>{d.ready}/{d.replicas}</td>
                <td className="px-3 py-1 text-[#C084FC]">{d.restarted_at || "—"}</td>
                <td className="px-3 py-1 text-slate-500 truncate max-w-[260px]">{d.depends_on.join(", ") || "—"}</td>
              </tr>
            ))}
          </tbody>
        </table>
        {rows.length > 400 && <div className="px-3 py-2 text-[11px] text-slate-500">Showing 400 of {rows.length}. Filter by namespace to narrow.</div>}
        {rows.length === 0 && <div className="px-3 py-4 text-[12px] text-slate-500">No deployments match.</div>}
      </div>
    </div>
  );
};

export const RequestLog = ({ log }) => {
  const [writes, setWrites] = useState(false);
  const rows = log.filter((r) => !writes || r.method !== "GET").slice().reverse();
  return (
    <div className="panel" data-testid="request-log">
      <div className="flex items-center px-3 py-2 border-b border-[#232738]">
        <span className="label-xs">API request log · last {log.length}</span>
        <label className="ml-auto flex items-center gap-1.5 font-mono text-[10px] text-slate-400 cursor-pointer">
          <input type="checkbox" checked={writes} onChange={(e) => setWrites(e.target.checked)} data-testid="request-log-writes-only" className="accent-[#38BDF8]" />writes only
        </label>
      </div>
      <div className="max-h-[420px] overflow-auto thin-scroll">
        {rows.map((r, i) => (
          <div key={i} className="grid grid-cols-[34px_48px_40px_1fr_70px] gap-2 px-3 py-1 border-t border-[#1B1F2E] font-mono text-[10px]" data-testid={`request-row-${i}`}>
            <span className="text-slate-500">T{r.tick}</span>
            <span className={r.method === "GET" ? "text-[#34D399]" : "text-[#C084FC]"}>{r.method}</span>
            <span className={r.status === 200 ? "text-slate-300" : "text-[#F87171]"}>{r.status}</span>
            <span className="text-slate-400 truncate" title={r.path}>{r.path}</span>
            <span className="text-slate-500 text-right">{(r.bytes / 1024).toFixed(1)}KB</span>
          </div>
        ))}
        {rows.length === 0 && <div className="px-3 py-4 text-[12px] text-slate-500">No requests{writes ? " that write" : ""}.</div>}
      </div>
    </div>
  );
};
