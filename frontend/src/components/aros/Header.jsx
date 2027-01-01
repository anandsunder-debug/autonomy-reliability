import { NavLink } from "react-router-dom";
import { Terminal, PlugZap, Gauge, ShieldCheck, Hexagon, Boxes } from "lucide-react";

const LINKS = [
  { to: "/", label: "Playground", icon: Terminal, id: "nav-playground-link" },
  { to: "/plugins", label: "Connectors", icon: PlugZap, id: "nav-plugins-link" },
  { to: "/cluster", label: "K8s Mock", icon: Boxes, id: "nav-cluster-link" },
  { to: "/scale", label: "Scale Matrix", icon: Gauge, id: "nav-scale-link" },
  { to: "/runs", label: "Ledger & Runs", icon: ShieldCheck, id: "nav-runs-link" },
];

export const Header = () => (
  <header className="sticky top-0 z-50 backdrop-blur-xl bg-[#090A0F]/90 border-b border-[#232738] px-3 sm:px-6 py-2.5 flex items-center justify-between gap-2 sm:gap-4" data-testid="app-header">
    <div className="flex items-center gap-3 min-w-0">
      <Hexagon className="w-6 h-6 text-[#38BDF8] shrink-0" strokeWidth={2.2} />
      <div className="min-w-0">
        <div className="font-display font-bold tracking-tight text-lg leading-none hidden sm:block">AROS</div>
        <div className="label-xs !text-[9px] truncate hidden sm:block">Autonomous Reliability OS · simulation-first kernel</div>
      </div>
    </div>
    <nav className="flex items-center gap-1 overflow-x-auto">
      {LINKS.map(({ to, label, icon: Icon, id }) => (
        <NavLink key={to} to={to} end data-testid={id}
          className={({ isActive }) => `flex items-center gap-2 px-2.5 sm:px-3 py-1.5 text-sm font-medium border transition-colors duration-150 whitespace-nowrap ${isActive ? "border-[#38BDF8]/50 bg-[#38BDF8]/10 text-[#38BDF8]" : "border-transparent text-slate-400 hover:text-slate-100 hover:bg-[#171A26]"}`}>
          <Icon className="w-4 h-4" /><span className="hidden md:inline">{label}</span>
        </NavLink>
      ))}
    </nav>
    <div className="hidden lg:flex items-center gap-2 font-mono text-[11px] text-[#34D399] border border-[#059669]/60 bg-[rgba(16,185,129,.08)] px-2.5 py-1" data-testid="header-mode-indicator">
      <span className="w-1.5 h-1.5 rounded-full bg-[#34D399] pulse-dot" /> SIMULATION · NO PROD ACTUATION
    </div>
  </header>
);
