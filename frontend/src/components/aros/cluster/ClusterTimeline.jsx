import { useMemo } from "react";
import { KIND_COLORS } from "@/lib/aros";

const NS = [["edge", "network"], ["frontend", "api"], ["workers", "worker"], ["cache", "cache"], ["data", "database"]];

export const clusterEvents = (summary, tick) => {
  const tl = summary.timeline, cur = tl[tick], prev = tl[tick - 1];
  if (!cur) return [];
  const deps = summary.deployments, ev = [];
  cur.replicas.forEach((r, i) => {
    const d = deps[i], pr = prev ? prev.replicas[i] : 2;
    if (r > pr) ev.push({ type: "Normal", reason: "ScalingReplicaSet", obj: `deployment/${d.name}`, msg: `Scaled up replica set to ${r}` });
    const bad = r - cur.ready[i], pbad = prev ? prev.replicas[i] - prev.ready[i] : 0;
    if (bad > pbad) ev.push({ type: "Warning", reason: "Unhealthy", obj: `deployment/${d.name}`, msg: `Readiness probe failed on ${bad}/${r} pods` });
    if (bad > 0 && bad < pbad) ev.push({ type: "Normal", reason: "Recovering", obj: `deployment/${d.name}`, msg: `${r - bad}/${r} pods ready` });
    if (bad === 0 && pbad > 0) ev.push({ type: "Normal", reason: "Ready", obj: `deployment/${d.name}`, msg: `All ${r} pods ready` });
  });
  const pRest = new Set(prev?.restarted || []);
  cur.restarted.filter((i) => !pRest.has(i)).forEach((i) => ev.push({ type: "Normal", reason: "RolloutRestart", obj: `deployment/${deps[i].name}`, msg: "Pods recreated by rollout restart" }));
  summary.log.filter((l) => l.tick === cur.tick && l.method !== "GET").forEach((l) =>
    ev.push({ type: l.status === 200 ? "Normal" : "Warning", reason: `API ${l.method} ${l.status}`, obj: l.path.split("/").slice(-2).join("/"), msg: l.path }));
  return ev;
};

const PodGrid = ({ summary, snap, prevSnap }) => {
  const groups = useMemo(() => NS.map(([ns, kind]) => ({ ns, kind, idx: summary.deployments.map((d, i) => (d.namespace === ns ? i : -1)).filter((i) => i >= 0) })), [summary]);
  const big = summary.deployments.length > 300;
  const sz = big ? "w-[5px] h-[5px]" : "w-2 h-2";
  return (
    <div className="space-y-3" data-testid="pod-grid">
      {groups.map((g) => (
        <div key={g.ns}>
          <div className="label-xs mb-1 flex items-center gap-1.5"><span className="w-1.5 h-1.5 rounded-full" style={{ background: KIND_COLORS[g.kind] }} />{g.ns} · {g.idx.length} deploy</div>
          <div className="flex flex-wrap gap-[3px]">
            {g.idx.map((i) => {
              const reps = snap.replicas[i], bad = reps - snap.ready[i];
              const grown = prevSnap ? reps > prevSnap.replicas[i] : false;
              const restarted = snap.restarted.includes(i);
              const d = summary.deployments[i];
              return (
                <div key={i} title={`${d.namespace}/${d.name} · ${snap.ready[i]}/${reps} ready${restarted ? " · restarted" : ""}`} data-testid={`pod-group-${d.name}`}
                  className={`flex gap-[1px] p-[1px] border transition-colors duration-300 ${grown ? "border-[#A855F7] bg-[rgba(168,85,247,.2)]" : restarted ? "border-[#A855F7]/50" : bad ? "border-[#DC2626]/60" : "border-transparent"}`}>
                  {Array.from({ length: reps }, (_, r) => (
                    <span key={r} className={`${sz} transition-colors duration-300 ${r < bad ? "bg-[#EF4444]" : r >= 2 && reps > 2 ? "bg-[#A855F7]" : "bg-[#10B981]"}`} />
                  ))}
                </div>
              );
            })}
          </div>
        </div>
      ))}
      <div className="flex flex-wrap gap-4 font-mono text-[10px] text-slate-400 pt-1">
        <span><span className="inline-block w-2 h-2 bg-[#10B981] mr-1" />ready pod</span>
        <span><span className="inline-block w-2 h-2 bg-[#EF4444] mr-1" />not ready</span>
        <span><span className="inline-block w-2 h-2 bg-[#A855F7] mr-1" />added by scale-up</span>
        <span><span className="inline-block w-2 h-2 border border-[#A855F7] mr-1" />changed this tick / restarted</span>
      </div>
    </div>
  );
};

const EventFeed = ({ events }) => (
  <div className="max-h-[360px] overflow-y-auto thin-scroll space-y-1" data-testid="cluster-event-feed">
    {events.length === 0 && <div className="text-[12px] text-slate-500 font-mono">No cluster events this tick.</div>}
    {events.map((e, i) => (
      <div key={i} className="font-mono text-[10px] grid grid-cols-[58px_1fr] gap-2 rise" data-testid={`cluster-event-${i}`}>
        <span className={e.type === "Warning" ? "text-[#FBBF24]" : "text-[#34D399]"}>{e.type}</span>
        <div className="min-w-0"><span className="text-slate-200">{e.reason}</span> <span className="text-slate-500">{e.obj}</span><div className="text-slate-400 truncate">{e.msg}</div></div>
      </div>
    ))}
  </div>
);

export const ClusterTimeline = ({ summary, tick, children }) => {
  const snap = summary.timeline[tick], prev = summary.timeline[tick - 1];
  const events = useMemo(() => clusterEvents(summary, tick), [summary, tick]);
  if (!snap) return null;
  const pods = snap.replicas.reduce((a, b) => a + b, 0);
  const unready = pods - snap.ready.reduce((a, b) => a + b, 0);
  const degraded = snap.replicas.filter((r, i) => snap.ready[i] < r).length;
  const writes = summary.log.filter((l) => l.method !== "GET" && l.tick <= snap.tick && l.status === 200 && !l.path.includes("[")).length;
  const M = ({ label, value, tone, id }) => (
    <div><div className="label-xs">{label}</div><div className={`font-mono text-lg font-semibold ${tone || "text-slate-100"}`} data-testid={id}>{value}</div></div>
  );
  return (
    <div className="panel" data-testid="cluster-timeline">
      <div className="flex flex-wrap items-center gap-6 px-4 py-3 border-b border-[#232738]">
        <div className="font-display font-semibold">Live cluster timeline</div>
        <M label="Tick" value={`T${snap.tick}`} id="timeline-tick" />
        <M label="Pods" value={pods} id="timeline-pods" />
        <M label="Not ready" value={unready} tone={unready ? "text-[#F87171]" : "text-[#34D399]"} id="timeline-unready" />
        <M label="Degraded deploys" value={degraded} tone={degraded ? "text-[#FBBF24]" : "text-[#34D399]"} id="timeline-degraded" />
        <M label="Writes so far" value={writes} tone="text-[#C084FC]" id="timeline-writes" />
      </div>
      <div className="grid grid-cols-1 xl:grid-cols-12 gap-4 p-4">
        <div className="xl:col-span-8"><PodGrid summary={summary} snap={snap} prevSnap={prev} /></div>
        <div className="xl:col-span-4"><div className="label-xs mb-2">Events · T{snap.tick}</div><EventFeed events={events} /></div>
      </div>
      {children}
    </div>
  );
};
