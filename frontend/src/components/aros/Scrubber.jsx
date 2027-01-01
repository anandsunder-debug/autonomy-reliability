import { Play, Pause, SkipBack, SkipForward, RotateCcw } from "lucide-react";
import { Slider } from "@/components/ui/slider";

const Btn = ({ onClick, children, id, active }) => (
  <button onClick={onClick} data-testid={id}
    className={`h-8 w-8 flex items-center justify-center border transition-colors duration-150 ${active ? "border-[#38BDF8] text-[#38BDF8] bg-[#38BDF8]/10" : "border-[#232738] text-slate-300 hover:bg-[#1F2333]"}`}>
    {children}
  </button>
);

export const Scrubber = ({ tick, max, setTick, playing, setPlaying, speed, setSpeed, injectTick }) => (
  <div className="flex flex-wrap items-center gap-2 px-3 py-2 border-t border-[#232738]" data-testid="tick-scrubber-controls">
    <Btn id="scrubber-reset-btn" onClick={() => { setPlaying(false); setTick(0); }}><RotateCcw className="w-3.5 h-3.5" /></Btn>
    <Btn id="scrubber-back-btn" onClick={() => setTick(Math.max(0, tick - 1))}><SkipBack className="w-3.5 h-3.5" /></Btn>
    <Btn id="scrubber-play-btn" active={playing} onClick={() => { if (tick >= max - 1) setTick(0); setPlaying(!playing); }}>
      {playing ? <Pause className="w-3.5 h-3.5" /> : <Play className="w-3.5 h-3.5" />}
    </Btn>
    <Btn id="scrubber-forward-btn" onClick={() => setTick(Math.min(max - 1, tick + 1))}><SkipForward className="w-3.5 h-3.5" /></Btn>
    <div className="relative flex-1 min-w-[140px] mx-2">
      <Slider value={[tick]} min={0} max={Math.max(0, max - 1)} step={1} onValueChange={([v]) => setTick(v)} data-testid="scrubber-tick-slider" />
      {max > 1 && <div className="absolute -top-2 w-px h-5 bg-[#F87171]/70" style={{ left: `${((injectTick - 1) / (max - 1)) * 100}%` }} title="fault injection" />}
    </div>
    <div className="font-mono text-xs text-slate-300 w-20 text-right" data-testid="scrubber-tick-label">T{tick + 1}/{max}</div>
    {[1, 2, 4].map((s) => (
      <button key={s} onClick={() => setSpeed(s)} data-testid={`scrubber-speed-${s}x`}
        className={`font-mono text-[11px] px-1.5 h-6 border ${speed === s ? "border-[#38BDF8] text-[#38BDF8]" : "border-[#232738] text-slate-500 hover:text-slate-200"}`}>{s}x</button>
    ))}
  </div>
);
