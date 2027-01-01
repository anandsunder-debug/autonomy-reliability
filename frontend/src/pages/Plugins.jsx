import { useEffect, useState, useCallback } from "react";
import { toast } from "sonner";
import { Trash2, Plus, CheckCircle2, XCircle, MinusCircle, Package } from "lucide-react";
import { http, errMsg } from "@/lib/aros";
import { Checkbox } from "@/components/ui/checkbox";
import { Slider } from "@/components/ui/slider";

const CAT_COLOR = { telemetry: "#38BDF8", actuator: "#A855F7", planner: "#F59E0B", verifier: "#34D399" };
const ICON = { loaded: [CheckCircle2, "#34D399"], rejected: [XCircle, "#F87171"], skipped: [MinusCircle, "#94A3B8"] };
const EMPTY = { name: "", category: "telemetry", description: "", noise: 0.02, drop_rate: 0.05, lag: 0, supported_actions: [], failure_rate: 0.1 };

const PluginCard = ({ p }) => (
  <div className="panel p-3 rise hover:border-[#3A425E] transition-colors" data-testid={`plugin-card-${p.name}`}>
    <div className="flex items-start justify-between gap-2">
      <div className="min-w-0">
        <div className="font-mono text-[13px] text-slate-100 truncate">{p.name}</div>
        <div className="font-mono text-[10px] text-slate-500">v{p.version} · api {p.api_version} · {p.source}</div>
      </div>
      <span className="font-mono text-[10px] px-1.5 py-0.5 border" style={{ color: CAT_COLOR[p.category], borderColor: `${CAT_COLOR[p.category]}66` }}>{p.category}</span>
    </div>
    {p.description && <p className="text-[12px] text-slate-400 mt-2 leading-snug">{p.description}</p>}
    <div className="flex flex-wrap gap-1 mt-2">
      {p.capabilities.map((c) => <span key={c} className="font-mono text-[10px] px-1.5 py-0.5 bg-[#1F2333] text-slate-300">{c}</span>)}
    </div>
    <div className="font-mono text-[10px] text-slate-500 mt-2 break-words">
      {Object.entries(p.params).map(([k, v]) => `${k}=${Array.isArray(v) ? v.join("|") : v}`).join("  ")}
    </div>
  </div>
);

const Builder = ({ actions, onCreated }) => {
  const [f, setF] = useState(EMPTY);
  const [busy, setBusy] = useState(false);
  const set = (k, v) => setF((x) => ({ ...x, [k]: v }));
  const submit = async () => {
    setBusy(true);
    try { await http.post("/plugins", f); toast.success(`Registered ${f.name}`); setF(EMPTY); onCreated(); }
    catch (e) { toast.error(errMsg(e)); } finally { setBusy(false); }
  };
  const R = ({ k, label, min, max, step }) => (
    <div className="space-y-1.5"><div className="flex justify-between"><span className="label-xs">{label}</span><span className="font-mono text-[11px]">{f[k]}</span></div>
      <Slider value={[f[k]]} min={min} max={max} step={step} onValueChange={([v]) => set(k, v)} data-testid={`builder-${k}-slider`} /></div>
  );
  return (
    <div className="panel p-4 space-y-3" data-testid="plugin-builder-form">
      <div className="font-display font-semibold">Register a declarative connector</div>
      <p className="text-[12px] text-slate-400">No code is executed — the manifest is validated against the connector contract, then the plugin becomes selectable in the playground.</p>
      <div className="flex">
        {["telemetry", "actuator"].map((c) => (
          <button key={c} onClick={() => set("category", c)} data-testid={`builder-category-${c}`}
            className={`flex-1 font-mono text-[11px] py-1.5 border ${f.category === c ? "border-[#38BDF8] text-[#38BDF8] bg-[#38BDF8]/10" : "border-[#232738] text-slate-400"}`}>{c}</button>
        ))}
      </div>
      <input placeholder="name (kebab-case, e.g. my-datadog-bridge)" value={f.name} onChange={(e) => set("name", e.target.value.toLowerCase())} data-testid="builder-name-input"
        className="w-full h-9 bg-[#171A26] border border-[#232738] px-2 font-mono text-[12px] outline-none focus:border-[#38BDF8]" />
      <input placeholder="description" value={f.description} onChange={(e) => set("description", e.target.value)} data-testid="builder-description-input"
        className="w-full h-9 bg-[#171A26] border border-[#232738] px-2 text-[12px] outline-none focus:border-[#38BDF8]" />
      {f.category === "telemetry" ? (
        <>{R({ k: "noise", label: "Noise", min: 0, max: 0.2, step: 0.005 })}{R({ k: "drop_rate", label: "Drop rate", min: 0, max: 0.6, step: 0.01 })}{R({ k: "lag", label: "Lag ticks", min: 0, max: 3, step: 1 })}</>
      ) : (
        <>
          <div className="space-y-1" data-testid="builder-actions">
            <span className="label-xs">Supported actions</span>
            {actions.map((a) => (
              <label key={a} className="flex items-center gap-2 cursor-pointer">
                <Checkbox checked={f.supported_actions.includes(a)} className="rounded-none border-[#3A425E]" data-testid={`builder-action-${a}`}
                  onCheckedChange={() => set("supported_actions", f.supported_actions.includes(a) ? f.supported_actions.filter((x) => x !== a) : [...f.supported_actions, a])} />
                <span className="font-mono text-[11px] text-slate-300">{a}</span>
              </label>
            ))}
          </div>
          {R({ k: "failure_rate", label: "Failure rate", min: 0, max: 1, step: 0.05 })}
        </>
      )}
      <button onClick={submit} disabled={busy || !f.name} data-testid="builder-submit-btn"
        className="w-full h-9 flex items-center justify-center gap-2 bg-[#38BDF8] text-[#090A0F] font-semibold text-sm hover:bg-[#7DD3FC] transition-colors disabled:opacity-50">
        <Plus className="w-4 h-4" />Validate & register
      </button>
    </div>
  );
};

export default function Plugins() {
  const [data, setData] = useState(null);
  const [actions, setActions] = useState([]);
  const load = useCallback(async () => {
    try {
      const [p, c] = await Promise.all([http.get("/plugins"), http.get("/catalog")]);
      setData(p.data); setActions(c.data.actions);
    } catch (e) { toast.error(errMsg(e)); }
  }, []);
  useEffect(() => { load(); }, [load]);
  const remove = async (id) => {
    try { await http.delete(`/plugins/${id}`); toast.success("Plugin removed"); load(); } catch (e) { toast.error(errMsg(e)); }
  };
  const cats = ["telemetry", "actuator", "planner", "verifier"];
  return (
    <main className="p-4 sm:p-6 space-y-6 max-w-[1600px] mx-auto" data-testid="plugins-page">
      <div className="rise">
        <h1 className="font-display font-bold tracking-tight text-3xl sm:text-4xl">Connectors & plugins</h1>
        <p className="text-sm text-slate-400 mt-1 max-w-2xl">Every stage is a plugin behind a versioned manifest contract (api {data?.api_version}). Extensions in the <span className="font-mono text-slate-300">{data?.entry_point_group}</span> entry-point group load only when allowlisted, and each declared capability must have its method.</p>
      </div>
      <div className="panel p-4" data-testid="load-report-panel">
        <div className="label-xs mb-3 flex items-center gap-2"><Package className="w-3.5 h-3.5" />Extension load report</div>
        <div className="grid grid-cols-1 md:grid-cols-2 gap-2">
          {(data?.load_report || []).map((r) => {
            const [Icon, color] = ICON[r.status];
            return (
              <div key={`${r.group}-${r.name}`} className="flex items-start gap-2 p-2 bg-[#171A26] border border-[#1B1F2E]" data-testid={`load-report-${r.name}`}>
                <Icon className="w-4 h-4 mt-0.5 shrink-0" style={{ color }} />
                <div className="min-w-0"><div className="font-mono text-[12px]"><span className="text-slate-100">{r.name}</span> <span style={{ color }}>{r.status}</span></div>
                  <div className="font-mono text-[10px] text-slate-500 break-words">{r.reason}</div></div>
              </div>
            );
          })}
        </div>
      </div>
      <div className="grid grid-cols-1 xl:grid-cols-12 gap-6">
        <div className="xl:col-span-8 space-y-6">
          {cats.map((c) => (
            <section key={c}>
              <div className="label-xs mb-2" style={{ color: CAT_COLOR[c] }}>{c} · {(data?.plugins || []).filter((p) => p.category === c).length}</div>
              <div className="grid grid-cols-1 md:grid-cols-2 gap-3">{(data?.plugins || []).filter((p) => p.category === c).map((p) => <PluginCard key={p.name} p={p} />)}</div>
            </section>
          ))}
        </div>
        <div className="xl:col-span-4 space-y-4">
          <Builder actions={actions} onCreated={load} />
          <div className="panel p-4" data-testid="custom-plugins-list">
            <div className="label-xs mb-2">Your custom connectors</div>
            {(data?.custom || []).length === 0 && <div className="text-[12px] text-slate-500">None yet — register one above and it appears in the playground selectors.</div>}
            {(data?.custom || []).map((c) => (
              <div key={c.id} className="flex items-center justify-between py-1.5 border-b border-[#1B1F2E] last:border-0">
                <span className="font-mono text-[12px]">{c.name} <span className="text-slate-500">· {c.category}</span></span>
                <button onClick={() => remove(c.id)} data-testid={`delete-plugin-${c.name}`} className="text-slate-500 hover:text-[#F87171] transition-colors"><Trash2 className="w-4 h-4" /></button>
              </div>
            ))}
          </div>
        </div>
      </div>
    </main>
  );
}
