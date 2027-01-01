import { Shuffle, Play, Loader2 } from "lucide-react";
import { Slider } from "@/components/ui/slider";
import { Switch } from "@/components/ui/switch";
import { Checkbox } from "@/components/ui/checkbox";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";

const Field = ({ label, value, children }) => (
  <div className="space-y-1.5">
    <div className="flex justify-between items-baseline"><span className="label-xs">{label}</span>{value != null && <span className="font-mono text-[11px] text-slate-200">{value}</span>}</div>
    {children}
  </div>
);

const Pick = ({ value, onChange, items, id }) => (
  <Select value={value} onValueChange={onChange}>
    <SelectTrigger className="h-8 rounded-none bg-[#171A26] border-[#232738] text-[12px] font-mono" data-testid={id}><SelectValue /></SelectTrigger>
    <SelectContent className="bg-[#171A26] border-[#232738]">
      {items.map((it) => <SelectItem key={it.value} value={it.value} className="text-[12px] font-mono" data-testid={`${id}-opt-${it.value}`}>{it.label}</SelectItem>)}
    </SelectContent>
  </Select>
);

const Range = ({ id, value, min, max, step, onChange }) => (
  <Slider value={[value]} min={min} max={max} step={step} onValueChange={([v]) => onChange(v)} data-testid={id} />
);

const SIZES = [25, 60, 200, 500, 1000, 2000];

export const ConfigPanel = ({ cfg, set, catalog, onRun, running }) => {
  const plugins = catalog?.plugins || [];
  const byCat = (c) => plugins.filter((p) => p.category === c);
  const fam = catalog?.families?.find((f) => f.id === cfg.fault_family);
  const toggle = (key, v) => set(key, cfg[key].includes(v) ? cfg[key].filter((x) => x !== v) : [...cfg[key], v]);
  return (
    <aside className="panel p-4 space-y-4" data-testid="config-panel">
      <div className="space-y-3">
        <div className="font-display font-semibold text-sm">Scenario</div>
        <Field label="Topology size" value={`${cfg.size} services`}>
          <Range id="control-topology-size-slider" value={cfg.size} min={10} max={2000} step={5} onChange={(v) => set("size", v)} />
          <div className="flex gap-1 flex-wrap">
            {SIZES.map((s) => (
              <button key={s} onClick={() => set("size", s)} data-testid={`size-preset-${s}`}
                className={`font-mono text-[10px] px-1.5 py-0.5 border transition-colors ${cfg.size === s ? "border-[#38BDF8] text-[#38BDF8]" : "border-[#232738] text-slate-400 hover:text-slate-100"}`}>{s}</button>
            ))}
          </div>
        </Field>
        <Field label="Seed">
          <div className="flex gap-1">
            <input type="number" value={cfg.seed} min={0} max={1000000000} onChange={(e) => set("seed", Math.min(1e9, Math.max(0, Math.floor(Number(e.target.value) || 0))))} data-testid="control-seed-input"
              className="flex-1 h-8 bg-[#171A26] border border-[#232738] px-2 font-mono text-[12px] outline-none focus:border-[#38BDF8]" />
            <button onClick={() => set("seed", Math.floor(Math.random() * 99999))} data-testid="control-seed-randomize" className="h-8 w-8 flex items-center justify-center border border-[#232738] hover:bg-[#1F2333]"><Shuffle className="w-3.5 h-3.5" /></button>
          </div>
        </Field>
        <Field label="Fault family">
          <Pick id="control-fault-family-select" value={cfg.fault_family} onChange={(v) => set("fault_family", v)}
            items={(catalog?.families || []).map((f) => ({ value: f.id, label: f.label }))} />
          {fam && <p className="text-[11px] text-slate-500 leading-snug" data-testid="fault-family-description">{fam.description}</p>}
        </Field>
        <Field label="Severity" value={cfg.severity.toFixed(2)}><Range id="control-severity-slider" value={cfg.severity} min={0.3} max={1.5} step={0.05} onChange={(v) => set("severity", v)} /></Field>
        <Field label="Episode ticks" value={cfg.ticks}><Range id="control-ticks-slider" value={cfg.ticks} min={10} max={60} step={1} onChange={(v) => set("ticks", v)} /></Field>
      </div>
      <div className="space-y-3 pt-3 border-t border-[#232738]">
        <div className="font-display font-semibold text-sm">Plugins</div>
        <Field label="Planner"><Pick id="control-planner-select" value={cfg.planner} onChange={(v) => set("planner", v)} items={byCat("planner").map((p) => ({ value: p.name, label: p.name }))} /></Field>
        <Field label="Telemetry connector"><Pick id="control-telemetry-select" value={cfg.telemetry} onChange={(v) => set("telemetry", v)} items={byCat("telemetry").map((p) => ({ value: p.name, label: `${p.name}${p.source !== "builtin" ? ` · ${p.source}` : ""}` }))} /></Field>
        <Field label="Actuator connectors">
          <div className="space-y-1.5" data-testid="control-actuators-checkboxes">
            {byCat("actuator").map((p) => (
              <label key={p.name} className="flex items-start gap-2 cursor-pointer">
                <Checkbox checked={cfg.actuators.includes(p.name)} onCheckedChange={() => toggle("actuators", p.name)} data-testid={`actuator-checkbox-${p.name}`} className="mt-0.5 rounded-none border-[#3A425E]" />
                <span className="min-w-0">
                  <span className="font-mono text-[11px] text-slate-200 block">{p.name}{p.source !== "builtin" && <span className="text-[#38BDF8]"> · {p.source}</span>}</span>
                  <span className="text-[10px] text-slate-500 block truncate">{p.params.supported_actions?.join(", ")}{p.params.failure_rate ? ` · ${p.params.failure_rate * 100}% fail` : ""}</span>
                </span>
              </label>
            ))}
          </div>
        </Field>
      </div>
      <div className="space-y-3 pt-3 border-t border-[#232738]">
        <div className="flex items-center justify-between">
          <div className="font-display font-semibold text-sm">Policy gate</div>
          <label className="flex items-center gap-2 font-mono text-[10px] text-slate-400">
            {cfg.mode === "simulation" ? "SIMULATION" : "OBSERVE-ONLY"}
            <Switch checked={cfg.mode === "simulation"} onCheckedChange={(v) => set("mode", v ? "simulation" : "observe_only")} data-testid="control-gate-mode-toggle" />
          </label>
        </div>
        <Field label="Action allowlist">
          <div className="grid grid-cols-1 gap-1" data-testid="control-action-allowlist">
            {(catalog?.actions || []).map((a) => (
              <label key={a} className="flex items-center gap-2 cursor-pointer">
                <Checkbox checked={cfg.allowed_actions.includes(a)} onCheckedChange={() => toggle("allowed_actions", a)} data-testid={`allow-action-${a}`} className="rounded-none border-[#3A425E]" />
                <span className="font-mono text-[11px] text-slate-300">{a}</span>
              </label>
            ))}
          </div>
        </Field>
        <Field label="Action budget / episode" value={cfg.action_budget}><Range id="control-action-budget-slider" value={cfg.action_budget} min={1} max={10} step={1} onChange={(v) => set("action_budget", v)} /></Field>
        <Field label="Max actions / tick" value={cfg.per_tick}><Range id="control-per-tick-slider" value={cfg.per_tick} min={1} max={3} step={1} onChange={(v) => set("per_tick", v)} /></Field>
        <Field label="Min pressure to act" value={cfg.min_pressure.toFixed(2)}><Range id="control-min-pressure-slider" value={cfg.min_pressure} min={0.5} max={1.2} step={0.01} onChange={(v) => set("min_pressure", v)} /></Field>
        <Field label="Min confidence margin" value={cfg.min_margin.toFixed(2)}><Range id="control-min-margin-slider" value={cfg.min_margin} min={0} max={0.5} step={0.01} onChange={(v) => set("min_margin", v)} /></Field>
      </div>
      <button onClick={onRun} disabled={running} data-testid="run-episode-btn"
        className="w-full h-10 flex items-center justify-center gap-2 bg-[#38BDF8] text-[#090A0F] font-semibold text-sm hover:bg-[#7DD3FC] active:scale-[.99] transition-[background-color,transform] duration-150 disabled:opacity-60">
        {running ? <Loader2 className="w-4 h-4 animate-spin" /> : <Play className="w-4 h-4" />} Run episode
      </button>
    </aside>
  );
};
