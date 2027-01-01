import { useEffect, useState, useCallback, useRef } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import { toast } from "sonner";
import { Loader2, Boxes, ExternalLink, Play } from "lucide-react";
import { http, errMsg } from "@/lib/aros";
import { Stat } from "@/components/aros/Stat";
import { Badge } from "@/components/aros/DecisionLog";
import { ApiConsole } from "@/components/aros/cluster/ApiConsole";
import { DeploymentsTable, RequestLog } from "@/components/aros/cluster/Tables";
import { ClusterTimeline } from "@/components/aros/cluster/ClusterTimeline";
import { Scrubber } from "@/components/aros/Scrubber";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";

const FAMS = ["worker_saturation", "memory_leak", "database_slowdown", "network_partition", "cache_stampede", "multi_fault", "healthy_control"];
const SIZES = [25, 60, 200, 500, 1000];

export default function Cluster() {
  const nav = useNavigate();
  const [params, setParams] = useSearchParams();
  const cid = params.get("id");
  const [clusters, setClusters] = useState([]);
  const [summary, setSummary] = useState(null);
  const [episode, setEpisode] = useState(null);
  const [fam, setFam] = useState("worker_saturation");
  const [size, setSize] = useState(60);
  const [planner, setPlanner] = useState("aros-structural");
  const [busy, setBusy] = useState(false);
  const [tick, setTick] = useState(0);
  const [playing, setPlaying] = useState(false);
  const [speed, setSpeed] = useState(1);
  const autoplay = useRef(false);
  const shownId = useRef(null);

  const loadList = useCallback(async () => {
    const { data } = await http.get("/mock-clusters"); setClusters(data); return data;
  }, []);
  const run = useCallback(async (f, s, pl = "aros-structural") => {
    setBusy(true);
    try {
      const { data } = await http.post("/episodes/run", {
        size: s, fault_family: f, planner: pl, telemetry: "k8s-prometheus-adapter",
        actuators: ["k8s-api-actuator", "sim-service-mesh", "sim-db-governor"], save: true,
      });
      autoplay.current = true;
      setEpisode(data); setParams({ id: data.cluster.id }); await loadList();
      toast.success(`${data.evaluation.verdict} · ${data.evaluation.outcome.replaceAll("_", " ")}`);
    } catch (e) { toast.error(errMsg(e)); } finally { setBusy(false); }
  }, [loadList, setParams]);

  const started = useRef(false);
  useEffect(() => {
    if (started.current) return; started.current = true;
    loadList().then((list) => { if (!cid && !list.length) run("worker_saturation", 60); else if (!cid) setParams({ id: list[0].id }); })
      .catch((e) => toast.error(errMsg(e)));
  }, [cid, loadList, run, setParams]);

  const refresh = useCallback(() => {
    if (!cid) return;
    http.get(`/mock-clusters/${cid}`).then((r) => setSummary(r.data)).catch((e) => { setSummary(null); toast.error(errMsg(e)); });
  }, [cid]);
  useEffect(() => { refresh(); }, [refresh, episode]);

  const total = summary?.timeline?.length || 0;
  useEffect(() => {
    if (!summary || summary.id === shownId.current) return;
    shownId.current = summary.id;
    if (autoplay.current) { autoplay.current = false; setTick(0); setPlaying(true); }
    else { setPlaying(false); setTick(Math.max(0, total - 1)); }
  }, [summary, total]);
  useEffect(() => {
    if (!playing) return;
    if (tick >= total - 1) { setPlaying(false); return; }
    const t = setTimeout(() => setTick((x) => x + 1), 500 / speed);
    return () => clearTimeout(t);
  }, [playing, tick, total, speed]);
  const snap = summary?.timeline?.[tick];

  const ep = episode?.cluster?.id === cid ? episode : null;
  const disc = ep?.cluster.discovery;
  const st = summary?.stats;
  return (
    <main className="p-4 sm:p-6 space-y-5 max-w-[1600px] mx-auto" data-testid="cluster-page">
      <div className="flex flex-wrap items-end justify-between gap-4 rise">
        <div className="max-w-3xl">
          <h1 className="font-display font-bold tracking-tight text-3xl sm:text-4xl flex items-center gap-3"><Boxes className="w-8 h-8 text-[#38BDF8]" />Mock Kubernetes cluster</h1>
          <p className="text-sm text-slate-400 mt-1">The backend answers in the same formats as the Kubernetes REST API and Prometheus. AROS finds services and reads metrics over real HTTP with a <span className="text-slate-200">read-only token</span>. The Kubernetes actuator changes things only through the Deployment <span className="font-mono text-slate-200">/scale</span> subresource and rollout-restart patches, using a separate operator token. Pods and metrics come from the simulator. This is a mock, not a real cluster.</p>
        </div>
        <div className="panel p-3 flex flex-wrap items-end gap-2" data-testid="cluster-run-panel">
          <div className="space-y-1">
            <div className="label-xs">Fault</div>
            <Select value={fam} onValueChange={setFam}>
              <SelectTrigger className="h-9 w-48 rounded-none bg-[#171A26] border-[#232738] font-mono text-[12px]" data-testid="cluster-fault-select"><SelectValue /></SelectTrigger>
              <SelectContent className="bg-[#171A26] border-[#232738]">{FAMS.map((f) => <SelectItem key={f} value={f} className="font-mono text-[12px]" data-testid={`cluster-fault-opt-${f}`}>{f}</SelectItem>)}</SelectContent>
            </Select>
          </div>
          <div className="space-y-1">
            <div className="label-xs">Deployments</div>
            <div className="flex">{SIZES.map((s) => (
              <button key={s} onClick={() => setSize(s)} data-testid={`cluster-size-${s}`}
                className={`h-9 px-2 font-mono text-[11px] border ${size === s ? "border-[#38BDF8] text-[#38BDF8] bg-[#38BDF8]/10" : "border-[#232738] text-slate-400"}`}>{s}</button>
            ))}</div>
          </div>
          <div className="space-y-1">
            <div className="label-xs">Responder</div>
            <div className="flex">{["aros-structural", "fixed-threshold", "no-action"].map((p) => (
              <button key={p} onClick={() => setPlanner(p)} data-testid={`cluster-planner-${p}`}
                className={`h-9 px-2 font-mono text-[11px] border ${planner === p ? "border-[#38BDF8] text-[#38BDF8] bg-[#38BDF8]/10" : "border-[#232738] text-slate-400"}`}>{p}</button>
            ))}</div>
          </div>
          <button onClick={() => run(fam, size, planner)} disabled={busy} data-testid="cluster-run-btn"
            className="h-9 px-4 flex items-center gap-2 bg-[#38BDF8] text-[#090A0F] font-semibold text-sm hover:bg-[#7DD3FC] transition-colors disabled:opacity-50">
            {busy ? <Loader2 className="w-4 h-4 animate-spin" /> : <Play className="w-4 h-4" />}Run on mock cluster
          </button>
        </div>
      </div>

      <div className="flex flex-wrap items-center gap-2" data-testid="cluster-list">
        <span className="label-xs">Recent clusters (in memory)</span>
        {clusters.map((c) => (
          <button key={c.id} onClick={() => setParams({ id: c.id })} data-testid={`cluster-chip-${c.id}`}
            className={`font-mono text-[10px] px-2 py-1 border transition-colors ${c.id === cid ? "border-[#38BDF8] text-[#38BDF8]" : "border-[#232738] text-slate-400 hover:text-slate-100"}`}>
            {c.id.slice(0, 6)} · {c.family} · {c.deployments} deploy · {c.writes} writes
          </button>
        ))}
      </div>

      {ep && (
        <div className="panel p-3 flex flex-wrap items-center gap-3 rise" data-testid="cluster-episode-result">
          <Badge status={ep.evaluation.verdict} id="cluster-episode-verdict" />
          <span className="font-mono text-[12px] text-slate-100">{ep.evaluation.outcome.replaceAll("_", " ")}</span>
          <span className="font-mono text-[11px] text-slate-400">cycle {ep.performance.cycle_mean_ms} ms · discovery + accept {ep.performance.accept_topology_ms} ms</span>
          {ep.frames.flatMap((f) => f.receipts).map((r) => (
            <span key={r.action_id} className="font-mono text-[10px] text-[#C084FC]">T{r.tick} {r.api_call || `${r.action}(${r.target}) via ${r.actuator}`}{r.http_status ? ` → ${r.http_status}` : ""}</span>
          ))}
          {ep.run_id && <button onClick={() => nav("/", { state: { replayId: ep.run_id } })} data-testid="cluster-open-playground-btn"
            className="ml-auto flex items-center gap-1 text-[12px] text-[#38BDF8] hover:underline"><ExternalLink className="w-3.5 h-3.5" />Replay in playground</button>}
        </div>
      )}

      <div className="grid grid-cols-2 md:grid-cols-4 xl:grid-cols-8 gap-3">
        <Stat label="Deployments" value={summary?.deployments.length ?? "—"} id="cluster-stat-deployments" />
        <Stat label="Pods" value={summary?.deployments.reduce((a, d) => a + d.replicas, 0) ?? "—"} sub={disc ? `${disc.pods} at discovery` : "live"} id="cluster-stat-pods" />
        <Stat label="Cluster nodes" value={summary?.nodes ?? "—"} id="cluster-stat-nodes" />
        <Stat label="Dependency edges" value={disc?.dependency_edges ?? summary?.deployments.reduce((a, d) => a + d.depends_on.length, 0) ?? "—"} sub="from annotations" id="cluster-stat-edges" />
        <Stat label="API requests" value={st?.requests ?? "—"} id="cluster-stat-requests" />
        <Stat label="Bytes served" value={st ? `${(st.bytes / 1048576).toFixed(1)} MB` : "—"} id="cluster-stat-bytes" />
        <Stat label="Writes" value={st?.writes ?? "—"} sub="scale / restart" id="cluster-stat-writes" />
        <Stat label="Denied" value={st?.denied ?? "—"} sub="403 read-only" id="cluster-stat-denied" />
      </div>

      {summary ? (
        <div className="grid grid-cols-1 xl:grid-cols-12 gap-4">
          <div className="xl:col-span-12">
            {total > 0 ? (
              <ClusterTimeline summary={summary} tick={tick}>
                <Scrubber tick={tick} max={total} setTick={setTick} playing={playing} setPlaying={setPlaying} speed={speed} setSpeed={setSpeed} injectTick={Math.max(3, Math.floor(total / 5))} />
              </ClusterTimeline>
            ) : <div className="panel p-4 text-[12px] text-slate-500" data-testid="timeline-empty">This cluster has no timeline (it was started before timelines were recorded). Run a new episode.</div>}
          </div>
          <div className="xl:col-span-7 space-y-4"><DeploymentsTable deployments={summary.deployments} snap={snap} /><RequestLog log={summary.log} /></div>
          <div className="xl:col-span-5"><ApiConsole cid={cid} onChange={refresh} /></div>
        </div>
      ) : (
        <div className="panel p-6 text-slate-400 flex items-center gap-2">{busy ? <><Loader2 className="w-4 h-4 animate-spin" />Starting a mock cluster…</> : "Run an episode to start a mock cluster."}</div>
      )}
    </main>
  );
}
