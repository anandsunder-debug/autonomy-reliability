import { useEffect, useState } from "react";
import { BrainCircuit, Loader2, Play, AlertTriangle } from "lucide-react";
import { http, errMsg } from "@/lib/aros";

export function NeuralResearchPanel() {
  const [status, setStatus] = useState(null);
  const [result, setResult] = useState(null);
  const [running, setRunning] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    http.get("/neural/status")
      .then(({ data }) => setStatus(data))
      .catch((e) => setError(errMsg(e)));
  }, []);

  const run = async () => {
    setRunning(true); setError(""); setResult(null);
    try {
      const { data } = await http.post("/neural/experiment", {
        episodes: 8, size: 24, ticks: 20, epochs: 5, seed: 20270101,
      }, { timeout: 180000 });
      setResult(data);
    } catch (e) { setError(errMsg(e)); }
    finally { setRunning(false); }
  };

  const last = result?.training?.history?.at(-1);
  return (
    <section className="panel p-3 space-y-3" data-testid="neural-research-panel">
      <div className="flex items-center gap-2">
        <BrainCircuit className="w-4 h-4 text-[#A78BFA]" />
        <h2 className="label-xs">Neural research · advisory only</h2>
      </div>
      <p className="text-xs text-slate-400">
        Masked telemetry reconstruction and next-step prediction on independent synthetic episodes.
        Neural outputs never enter the deterministic control path.
      </p>
      <div className="font-mono text-[10px] text-slate-400">
        Dependencies: {status ? (status.available ? "available" : "optional research package not installed") : "checking…"}
      </div>
      <button type="button" onClick={run} disabled={!status?.available || running}
        className="w-full flex items-center justify-center gap-2 border border-[#8B5CF6]/60 text-[#C4B5FD] px-3 py-2 text-xs disabled:opacity-40 hover:bg-[#8B5CF6]/10">
        {running ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Play className="w-3.5 h-3.5" />}
        {running ? "Training research baseline…" : "Run neural experiment"}
      </button>
      {error && <p className="text-xs text-[#F87171]">{error}</p>}
      {status && !status.available && (
        <p className="text-[11px] text-slate-500">Enable with <code>pip install -r backend/requirements-neural.txt</code>.</p>
      )}
      {last && (
        <div className="space-y-2 border-t border-[#232738] pt-2">
          <div className="grid grid-cols-2 gap-2 font-mono text-[10px]">
            <div><div className="text-slate-500">Validation loss</div><div className="text-slate-100 text-sm">{last.validation_loss}</div></div>
            <div><div className="text-slate-500">Train episodes</div><div className="text-slate-100 text-sm">{result.training.train_episodes}</div></div>
          </div>
          <div className="text-[10px] text-slate-400">Final masked reconstruction: {last.validation_masked_reconstruction_loss} · next-step: {last.validation_next_step_loss}</div>
          <div className="text-[10px] text-amber-300 flex items-start gap-1"><AlertTriangle className="w-3 h-3 shrink-0 mt-0.5" />Synthetic evidence only. Not a calibrated forecast or safety result.</div>
        </div>
      )}
    </section>
  );
}
