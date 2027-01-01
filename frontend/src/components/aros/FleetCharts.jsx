import { ResponsiveContainer, AreaChart, Area, LineChart, Line, XAxis, YAxis, Tooltip, ReferenceLine, CartesianGrid } from "recharts";

const TT = { contentStyle: { background: "#171A26", border: "1px solid #232738", fontFamily: "JetBrains Mono", fontSize: 11 }, labelStyle: { color: "#94A3B8" } };

const Chart = ({ title, id, children, value }) => (
  <div className="panel p-3 min-w-0" data-testid={id}>
    <div className="flex justify-between items-baseline mb-1"><span className="label-xs">{title}</span><span className="font-mono text-sm text-slate-100">{value}</span></div>
    <div className="h-28">{children}</div>
  </div>
);

export const FleetCharts = ({ frames, tick, injectTick }) => {
  const data = frames.map((f) => ({ t: f.tick, healthy: f.healthy_pct, lat: f.mean_latency, p: f.max_pressure }));
  const cur = frames[tick] || {};
  const refs = (
    <>
      <ReferenceLine x={tick + 1} stroke="#38BDF8" strokeDasharray="2 2" />
      <ReferenceLine x={injectTick} stroke="#F87171" strokeOpacity={0.5} />
    </>
  );
  const axes = (
    <>
      <CartesianGrid stroke="#1B1F2E" vertical={false} />
      <XAxis dataKey="t" tick={{ fill: "#64748B", fontSize: 10 }} stroke="#232738" />
      <YAxis tick={{ fill: "#64748B", fontSize: 10 }} stroke="#232738" width={34} />
      <Tooltip {...TT} />
    </>
  );
  return (
    <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
      <Chart title="Fleet health %" id="chart-fleet-health" value={`${cur.healthy_pct ?? "—"}%`}>
        <ResponsiveContainer><AreaChart data={data}>{axes}{refs}
          <Area type="monotone" dataKey="healthy" stroke="#34D399" fill="rgba(16,185,129,.15)" strokeWidth={1.5} isAnimationActive={false} />
        </AreaChart></ResponsiveContainer>
      </Chart>
      <Chart title="Mean latency ms" id="chart-mean-latency" value={cur.mean_latency ?? "—"}>
        <ResponsiveContainer><LineChart data={data}>{axes}{refs}
          <Line type="monotone" dataKey="lat" stroke="#FBBF24" dot={false} strokeWidth={1.5} isAnimationActive={false} />
        </LineChart></ResponsiveContainer>
      </Chart>
      <Chart title="Peak pressure" id="chart-peak-pressure" value={cur.max_pressure ?? "—"}>
        <ResponsiveContainer><LineChart data={data}>{axes}{refs}
          <ReferenceLine y={0.9} stroke="#EF4444" strokeDasharray="4 3" />
          <Line type="monotone" dataKey="p" stroke="#F87171" dot={false} strokeWidth={1.5} isAnimationActive={false} />
        </LineChart></ResponsiveContainer>
      </Chart>
    </div>
  );
};
