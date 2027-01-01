import { useEffect, useRef, useState, useCallback } from "react";
import { KIND_COLORS, COL_LABELS, pressureColor } from "@/lib/aros";

const PAD_X = 70, PAD_Y = 34;

function layout(nodes, w, h, r) {
  const colW = (w - PAD_X * 2) / 4;
  const rows = Math.max(1, Math.floor((h - PAD_Y * 2) / (r * 2 + 1.5)));
  const counts = {}, seen = {};
  nodes.forEach((n) => { counts[n.col] = (counts[n.col] || 0) + 1; });
  return nodes.map((n) => {
    const i = (seen[n.col] = (seen[n.col] ?? -1) + 1);
    const sub = Math.ceil(counts[n.col] / rows);
    const perCol = Math.ceil(counts[n.col] / sub);
    const band = Math.min(colW * 0.78, sub * (r * 2 + 2));
    const sc = Math.floor(i / perCol), row = i % perCol;
    const x = PAD_X + n.col * colW + (sub > 1 ? -band / 2 + (sc + 0.5) * (band / sub) : 0);
    return { x, y: PAD_Y + ((row + 0.5) / perCol) * (h - PAD_Y * 2) };
  });
}

export const TopologyCanvas = ({ topology, frame, view, highlight, reveal, origins }) => {
  const wrap = useRef(null), canvas = useRef(null);
  const [size, setSize] = useState({ w: 800, h: 520 });
  const [hover, setHover] = useState(null);
  const pos = useRef([]);

  useEffect(() => {
    const ro = new ResizeObserver(([e]) => setSize({ w: Math.max(320, e.contentRect.width), h: 520 }));
    ro.observe(wrap.current);
    return () => ro.disconnect();
  }, []);

  useEffect(() => {
    if (!topology) return;
    const { w, h } = size, c = canvas.current, dpr = window.devicePixelRatio || 1;
    c.width = w * dpr; c.height = h * dpr; c.style.width = `${w}px`; c.style.height = `${h}px`;
    const ctx = c.getContext("2d");
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.clearRect(0, 0, w, h);
    const n = topology.nodes.length;
    const r = n > 1000 ? 1.7 : n > 400 ? 2.2 : n > 150 ? 3 : n > 60 ? 4.5 : 6;
    const P = layout(topology.nodes, w, h, r); pos.current = P;
    const vals = frame ? (view === "truth" ? frame.truth : frame.observed) : null;
    ctx.lineWidth = 1;
    ctx.strokeStyle = `rgba(100,116,139,${n > 800 ? 0.05 : n > 200 ? 0.09 : 0.18})`;
    ctx.beginPath();
    for (const [s, t] of topology.edges) { ctx.moveTo(P[s].x, P[s].y); ctx.lineTo(P[t].x, P[t].y); }
    ctx.stroke();
    if (vals) {
      ctx.strokeStyle = "rgba(239,68,68,.35)";
      ctx.beginPath();
      for (const [s, t] of topology.edges) if (vals[s] >= 90 && vals[t] >= 75) { ctx.moveTo(P[s].x, P[s].y); ctx.lineTo(P[t].x, P[t].y); }
      ctx.stroke();
    }
    topology.nodes.forEach((nd, i) => {
      ctx.fillStyle = vals ? pressureColor(vals[i]) : KIND_COLORS[nd.kind];
      ctx.beginPath(); ctx.arc(P[i].x, P[i].y, r, 0, Math.PI * 2); ctx.fill();
    });
    const ring = (i, color, rad, dash) => {
      if (i == null || !P[i]) return;
      ctx.setLineDash(dash || []); ctx.strokeStyle = color; ctx.lineWidth = 2;
      ctx.beginPath(); ctx.arc(P[i].x, P[i].y, rad, 0, Math.PI * 2); ctx.stroke(); ctx.setLineDash([]);
    };
    (highlight?.actioned || []).forEach((i) => ring(i, "#A855F7", r + 7));
    if (highlight?.hyp != null) ring(highlight.hyp, "#38BDF8", r + 4);
    if (reveal) (origins || []).forEach((i) => ring(i, "#F87171", r + 11, [3, 3]));
  }, [topology, frame, view, highlight, reveal, origins, size]);

  const onMove = useCallback((e) => {
    if (!topology) return;
    const rect = canvas.current.getBoundingClientRect();
    const x = e.clientX - rect.left, y = e.clientY - rect.top;
    let best = null, bd = 144;
    pos.current.forEach((p, i) => { const d = (p.x - x) ** 2 + (p.y - y) ** 2; if (d < bd) { bd = d; best = i; } });
    setHover(best == null ? null : { i: best, x, y });
  }, [topology]);

  const colW = (size.w - PAD_X * 2) / 4;
  return (
    <div ref={wrap} className="relative w-full grid-bg" data-testid="topology-canvas-container">
      {COL_LABELS.map((k, i) => (
        <div key={k} className="absolute top-2 -translate-x-1/2 label-xs flex items-center gap-1.5" style={{ left: PAD_X + i * colW }}>
          <span className="w-1.5 h-1.5 rounded-full" style={{ background: KIND_COLORS[k] }} />{size.w < 640 ? k.slice(0, 2) : k}
          <span className="text-slate-500 hidden sm:inline">{topology?.counts?.[k] ?? ""}</span>
        </div>
      ))}
      <canvas ref={canvas} onMouseMove={onMove} onMouseLeave={() => setHover(null)} data-testid="topology-canvas" />
      {hover && topology && frame && (
        <div className="absolute pointer-events-none panel-elev px-2.5 py-1.5 font-mono text-[11px] z-10 shadow-xl" data-testid="topology-tooltip"
          style={{ left: Math.min(hover.x + 14, size.w - 190), top: hover.y + 12 }}>
          <div className="text-slate-100 font-semibold">{topology.nodes[hover.i].id}</div>
          <div className="text-slate-400">observed p: {frame.observed[hover.i] < 0 ? "dropped" : (frame.observed[hover.i] / 100).toFixed(2)}</div>
          {view === "truth" && <div className="text-slate-400">truth p: {(frame.truth[hover.i] / 100).toFixed(2)}</div>}
        </div>
      )}
    </div>
  );
};
