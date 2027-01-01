import { useEffect, useMemo, useState, useCallback, useRef } from "react";
import { useLocation, Link } from "react-router-dom";
import { toast } from "sonner";
import { Loader2, CheckCircle2, XCircle } from "lucide-react";
import { http, errMsg, short } from "@/lib/aros";
import { ConfigPanel } from "@/components/aros/ConfigPanel";
import { TopologyCanvas } from "@/components/aros/TopologyCanvas";
import { Scrubber } from "@/components/aros/Scrubber";
import { FleetCharts } from "@/components/aros/FleetCharts";
import { LifecyclePanel } from "@/components/aros/LifecyclePanel";
import { DecisionLog } from "@/components/aros/DecisionLog";
import { VerifierCard } from "@/components/aros/VerifierCard";
import { LedgerList } from "@/components/aros/LedgerList";
import { Stat } from "@/components/aros/Stat";
import { NeuralResearchPanel } from "@/components/NeuralResearchPanel";

export default function Playground() {
  const location = useLocation();
  const [catalog, setCatalog] = useState(null);
  const [cfg, setCfg] = useState(null);
  const [result, setResult] = useState(null);
  const [running, setRunning] = useState(false);
  const [tick, setTick] = useState(0);
  const [playing, setPlaying] = useState(false);
  const [speed, setSpeed] = useState(1);
  const [view, setView] = useState("observed");
  const [reveal, setReveal] = useState(false);

  const show = useCallback((data) => {
    setResult(data); setTick(0); setReveal(false); setPlaying(true);
  }, []);

  const run = useCallback(async (c) => {
    setRunning(true); setPlaying(false);
    try {
      const { data } = await http.post("/episodes/run", c);
      show(data);
      toast.success(`Episode ${data.evaluation.verdict} · ${data.evaluation.outcome.replaceAll("_", " ")}`);
    } catch (e) { toast.error(errMsg(e)); } finally { setRunning(false); }
  }, [show]);

  const started = useRef(false);
  useEffect(() => {
    if (started.current) return;
    started.current = true;
    (async () => {
      try {
        const { data } = await http.get("/catalog");
        setCatalog(data);
        const replayId = location.state?.replayId;
        const defaults = { ...data.defaults, save: false };
        window.history.replaceState({}, "");
        if (replayId) {
          setRunning(true);
          try {
            const r = await http.post(`/runs/${replayId}/replay`);
            setCfg({ ...data.defaults, ...r.data.config }); show(r.data); setRunning(false);
            return;
          } catch (e) { toast.error(`Replay failed: ${errMsg(e)}`); setRunning(false); }
        }
        setCfg(defaults); run(defaults);
      } catch (e) { toast.error(errMsg(e)); setRunning(false); }
    })();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const frames = useMemo(() => result?.frames || [], [result]);
  useEffect(() => {
    if (!playing) return;
    if (tick >= frames.length - 1) { setPlaying(false); return; }
    const t = setTimeout(() => setTick((x) => x + 1), 450 / speed);
    return () => clearTimeout(t);
  }, [playing, tick, frames.length, speed]);

  const frame = frames[tick];
  const idOf = useMemo(() => {
    const m = {}; (result?.topology.nodes || []).forEach((n, i) => { m[n.id] = i; }); return m;
  }, [result]);
  const highlight = useMemo(() => {
    if (!frame) return null;
    const actioned = frames.slice(0, tick + 1).flatMap((f) => f.receipts.filter((r) => r.status === "executed").map((r) => idOf[r.target]));
    return { hyp: frame.hypotheses[0] ? idOf[frame.hypotheses[0].node] : null, actioned };
  }, [frame, frames, tick, idOf]);
  const origins = useMemo(() => (result?.evaluation.fault_origins || []).map((o) => idOf[o.node]), [result, idOf]);

  const set = (k, v) => setCfg((c) => ({ ...c, [k]: v }));
  const perf = result?.performance;

  return (
    <main className="p-3 sm:p-4 grid grid-cols-1 lg:grid-cols-12 gap-3" data-testid="playground-page">
      <div className="lg:col-span-3 order-2 lg:order-1">{cfg && <ConfigPanel cfg={cfg} set={set} catalog={catalog} running={running} onRun={() => run({ ...cfg, save: true })} />}</div>
      <section className="lg:col-span-6 order-1 lg:order-2 space-y-3 min-w-0">
        <div className="flex flex-wrap items-end justify-between gap-3 rise">
          <div>
            <h1 className="font-display font-bold tracking-tight text-3xl sm:text-4xl">Reliability playground</h1>
            <p className="text-sm text-slate-400 mt-1 max-w-xl">Inject a fault into a synthetic fleet, let a pluggable planner act through a policy gate, and let an independent verifier judge the outcome from ground truth.</p>
          </div>
          {result?.cluster && (
            <Link to={`/cluster?id=${result.cluster.id}`} data-testid="playground-cluster-link"
              className="font-mono text-[11px] px-2 py-1 border border-[#38BDF8]/60 text-[#38BDF8] hover:bg-[#38BDF8]/10 transition-colors">
              MOCK K8S · {result.cluster.stats.requests} API calls · inspect →
            </Link>
          )}
          {result?.replay && (
            <div className={`flex items-center gap-2 font-mono text-[11px] px-2 py-1 border ${result.replay.identical ? "border-[#059669] text-[#34D399]" : "border-[#DC2626] text-[#F87171]"}`} data-testid="replay-banner">
              {result.replay.identical ? <CheckCircle2 className="w-3.5 h-3.5" /> : <XCircle className="w-3.5 h-3.5" />}
              REPLAY {result.replay.identical ? "IDENTICAL" : "MISMATCH"} · {short(result.replay.replayed_head)}
            </div>
          )}
        </div>
        <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
          <Stat label="Services" value={result?.topology.nodes.length ?? "—"} sub={`${result?.topology.edges.length ?? 0} edges`} id="stat-services" />
          <Stat label="Cycle mean" value={perf ? `${perf.cycle_mean_ms} ms` : "—"} sub={perf ? `p95 ${perf.cycle_p95_ms} ms` : ""} id="stat-cycle-ms" />
          <Stat label="Throughput" value={perf?.node_cycles_per_sec ? `${Math.round(perf.node_cycles_per_sec / 1000)}k` : "—"} sub="node-cycles / sec" id="stat-throughput" />
          <Stat label="Episode" value={perf ? `${perf.total_ms} ms` : "—"} sub={`${frames.length} ticks end-to-end`} id="stat-episode-ms" />
        </div>
        <div className="panel relative noise" data-testid="topology-panel">
          <div className="flex items-center justify-between px-3 py-2 border-b border-[#232738]">
            <span className="label-xs">Topology · {view === "observed" ? "agent view (telemetry)" : "ground truth (evaluator)"}</span>
            <div className="flex">
              {["observed", "truth"].map((v) => (
                <button key={v} onClick={() => setView(v)} data-testid={`view-toggle-${v}`}
                  className={`font-mono text-[10px] px-2 py-1 border ${view === v ? "border-[#38BDF8] text-[#38BDF8] bg-[#38BDF8]/10" : "border-[#232738] text-slate-400"}`}>{v === "observed" ? "AGENT VIEW" : "GROUND TRUTH"}</button>
              ))}
            </div>
          </div>
          {running && !result && <div className="h-[520px] flex items-center justify-center text-slate-400 gap-2"><Loader2 className="w-4 h-4 animate-spin" />Simulating…</div>}
          {result && <TopologyCanvas topology={result.topology} frame={frame} view={view} highlight={highlight} reveal={reveal} origins={origins} />}
          {running && result && <div className="absolute inset-0 bg-[#090A0F]/60 flex items-center justify-center z-20"><Loader2 className="w-5 h-5 animate-spin text-[#38BDF8]" /></div>}
          <div className="flex flex-wrap gap-x-4 gap-y-1 px-3 py-1.5 border-t border-[#232738] font-mono text-[10px] text-slate-400">
            <span><span className="inline-block w-2 h-2 rounded-full border-2 border-[#38BDF8] mr-1" />top hypothesis</span>
            <span><span className="inline-block w-2 h-2 rounded-full border-2 border-[#A855F7] mr-1" />actioned</span>
            <span><span className="inline-block w-2 h-2 rounded-full border-2 border-dashed border-[#F87171] mr-1" />hidden origin (reveal)</span>
            <span className="ml-auto">pressure: <span className="text-[#10B981]">&lt;.6</span> <span className="text-[#F59E0B]">&lt;.9</span> <span className="text-[#EF4444]">≥.9</span></span>
          </div>
          {result && <Scrubber tick={tick} max={frames.length} setTick={(t) => { setTick(t); }} playing={playing} setPlaying={setPlaying} speed={speed} setSpeed={setSpeed} injectTick={result.inject_tick} />}
        </div>
        {result && <FleetCharts frames={frames} tick={tick} injectTick={result.inject_tick} />}
      </section>
      <div className="lg:col-span-3 order-3 space-y-3">
        {result && (
          <>
            <LifecyclePanel frame={frame} perf={perf} />
            <VerifierCard ev={result.evaluation} reveal={reveal} setReveal={setReveal} />
            <DecisionLog frames={frames} tick={tick} onPick={(t) => { setPlaying(false); setTick(t); }} />
            <LedgerList ledger={result.ledger} tick={tick} ticks={frames.length} />
          </>
        )}
        <NeuralResearchPanel />
      </div>
    </main>
  );
}
