import { useEffect, useState, useCallback, useRef } from "react";
import { toast } from "sonner";
import { Loader2, Zap } from "lucide-react";
import { ResponsiveContainer, LineChart, Line, XAxis, YAxis, Tooltip, CartesianGrid, Legend, BarChart, Bar } from "recharts";
import { http, errMsg } from "@/lib/aros";
import { Stat } from "@/components/aros/Stat";

const ALL = [25, 100, 250, 500, 1000, 2000];
const TT = { contentStyle: { background: "#171A26", border: "1px solid #232738", fontFamily: "JetBrains Mono", fontSize: 11 } };

const ChartBox = ({ title, id, children }) => (
  <div className="panel p-4" data-testid={id}><div className="label-xs mb-3">{title}</div><div className="h-64">{children}</div></div>
);

export default function Scale() {
  const [sizes, setSizes] = useState(ALL);
  const [data, setData] = useState(null);
  const [busy, setBusy] = useState(false);
  const run = useCallback(async (s) => {
    setBusy(true);
    try { const r = await http.post("/scale/benchmark", { sizes: s }); setData(r.data); toast.success("Benchmark complete"); }
    catch (e) { toast.error(errMsg(e)); } finally { setBusy(false); }
  }, []);
  const started = useRef(false);
  useEffect(() => { if (started.current) return; started.current = true; run(ALL); }, [run]);
  const rows = data?.rows || [];
  const last = rows[rows.length - 1];
  const axis = (
    <>
      <CartesianGrid stroke="#1B1F2E" vertical={false} />
      <XAxis dataKey="nodes" tick={{ fill: "#64748B", fontSize: 11 }} stroke="#232738" />
      <Tooltip {...TT} />
      <Legend wrapperStyle={{ fontSize: 11, fontFamily: "JetBrains Mono" }} />
    </>
  );
  return (
    <main className="p-4 sm:p-6 space-y-6 max-w-[1600px] mx-auto" data-testid="scale-page">
      <div className="flex flex-wrap items-end justify-between gap-4 rise">
        <div>
          <h1 className="font-display font-bold tracking-tight text-3xl sm:text-4xl">Scale matrix</h1>
          <p className="text-sm text-slate-400 mt-1 max-w-2xl">Live, server-side measurements. The original v0.9 ranker recomputes closure per node with linear lookups; the scaled ranker precomputes reachability as bitsets once per topology and only scores stressed candidates.</p>
        </div>
        <div className="flex items-center gap-2 flex-wrap">
          {ALL.map((s) => (
            <button key={s} onClick={() => setSizes((x) => (x.includes(s) ? x.filter((y) => y !== s) : [...x, s].sort((a, b) => a - b)))} data-testid={`scale-size-${s}`}
              className={`font-mono text-[11px] px-2 py-1 border ${sizes.includes(s) ? "border-[#38BDF8] text-[#38BDF8] bg-[#38BDF8]/10" : "border-[#232738] text-slate-500"}`}>{s}</button>
          ))}
          <button onClick={() => run(sizes)} disabled={busy || !sizes.length} data-testid="run-benchmark-btn"
            className="h-9 px-4 flex items-center gap-2 bg-[#38BDF8] text-[#090A0F] font-semibold text-sm hover:bg-[#7DD3FC] transition-colors disabled:opacity-50">
            {busy ? <Loader2 className="w-4 h-4 animate-spin" /> : <Zap className="w-4 h-4" />}Run benchmark
          </button>
        </div>
      </div>
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-3">
        <Stat label="Largest fleet" value={last ? `${last.nodes}` : "—"} sub={last ? `${last.edges} dependency edges` : ""} id="scale-stat-largest" />
        <Stat label="Full cycle @ largest" value={last ? `${last.cycle_mean_ms} ms` : "—"} sub={last ? `p95 ${last.cycle_p95_ms} ms` : ""} id="scale-stat-cycle" />
        <Stat label="Ranker speedup" value={last?.speedup ? `${last.speedup.toLocaleString()}×` : "—"} sub="bitset vs legacy v0.9" id="scale-stat-speedup" />
        <Stat label="Throughput" value={last ? `${Math.round(last.node_cycles_per_sec / 1000)}k` : "—"} sub="node-cycles / sec" id="scale-stat-throughput" />
      </div>
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <ChartBox title="Root-cause ranking ms (log scale)" id="chart-ranker-compare">
          <ResponsiveContainer><LineChart data={rows}>{axis}
            <YAxis scale="log" domain={["auto", "auto"]} allowDataOverflow tick={{ fill: "#64748B", fontSize: 11 }} stroke="#232738" width={50} />
            <Line dataKey="legacy_rank_ms" name="legacy O(V²·A)" stroke="#F87171" strokeWidth={2} dot isAnimationActive={false} />
            <Line dataKey="bitset_rank_ms" name="bitset scaled" stroke="#38BDF8" strokeWidth={2} dot isAnimationActive={false} />
          </LineChart></ResponsiveContainer>
        </ChartBox>
        <ChartBox title="Full lifecycle cycle ms (observe → persist)" id="chart-cycle-ms">
          <ResponsiveContainer><BarChart data={rows}>{axis}
            <YAxis tick={{ fill: "#64748B", fontSize: 11 }} stroke="#232738" width={40} />
            <Bar dataKey="cycle_mean_ms" name="mean" fill="#38BDF8" isAnimationActive={false} />
            <Bar dataKey="cycle_p95_ms" name="p95" fill="#6366F1" isAnimationActive={false} />
          </BarChart></ResponsiveContainer>
        </ChartBox>
      </div>
      <div className="panel overflow-x-auto" data-testid="scale-results-table">
        <table className="w-full font-mono text-[12px]">
          <thead><tr className="text-left label-xs border-b border-[#232738]">
            {["nodes", "edges", "reach build", "bitset rank", "legacy rank", "speedup", "cycle mean", "cycle p95", "node-cycles/s", "episode", "verdict"].map((h) => <th key={h} className="px-3 py-2 font-semibold">{h}</th>)}
          </tr></thead>
          <tbody>
            {rows.map((r) => (
              <tr key={r.nodes} className="border-b border-[#1B1F2E] hover:bg-[#171A26]" data-testid={`scale-row-${r.nodes}`}>
                <td className="px-3 py-2 text-slate-100">{r.nodes}</td><td className="px-3 py-2">{r.edges}</td>
                <td className="px-3 py-2">{r.reach_build_ms} ms</td><td className="px-3 py-2 text-[#38BDF8]">{r.bitset_rank_ms} ms</td>
                <td className="px-3 py-2 text-[#F87171]">{r.legacy_rank_ms ?? "—"} ms{r.legacy_projected ? " (proj.)" : ""}</td>
                <td className="px-3 py-2 text-slate-100">{r.speedup ? `${r.speedup}×` : "—"}</td>
                <td className="px-3 py-2">{r.cycle_mean_ms} ms</td><td className="px-3 py-2">{r.cycle_p95_ms} ms</td>
                <td className="px-3 py-2">{r.node_cycles_per_sec?.toLocaleString()}</td><td className="px-3 py-2">{r.episode_total_ms} ms</td>
                <td className={`px-3 py-2 ${r.verdict === "PASS" ? "text-[#34D399]" : "text-[#F87171]"}`}>{r.verdict}</td>
              </tr>
            ))}
          </tbody>
        </table>
        {busy && !rows.length && <div className="p-6 text-slate-400 flex items-center gap-2"><Loader2 className="w-4 h-4 animate-spin" />Measuring…</div>}
      </div>
      <p className="text-[11px] text-slate-500 font-mono">Each size runs a 20-tick database-slowdown episode with the aros-structural planner. Timings are single-process Python on this preview server; synthetic workload, not a production benchmark.</p>
    </main>
  );
}
