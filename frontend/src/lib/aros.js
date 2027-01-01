import axios from "axios";

export const API = `${process.env.REACT_APP_BACKEND_URL}/api`;
export const http = axios.create({ baseURL: API });

export const errMsg = (e) => {
  const d = e?.response?.data?.detail;
  if (Array.isArray(d)) return d.map((x) => x.msg).join("; ");
  return d || e.message || "Request failed";
};

export const KIND_COLORS = { network: "#38BDF8", database: "#F59E0B", cache: "#EC4899", worker: "#A855F7", api: "#10B981" };
export const COL_LABELS = ["network", "api", "worker", "cache", "database"];

export const pressureColor = (v) => {
  if (v < 0) return "#334155";
  if (v < 60) return "#10B981";
  if (v < 75) return "#84CC16";
  if (v < 90) return "#F59E0B";
  return "#EF4444";
};

export const short = (h, n = 8) => (h ? `${h.slice(0, n)}…${h.slice(-4)}` : "—");

export const STATUS_STYLE = {
  DISPATCHED: "text-[#A855F7] bg-[rgba(168,85,247,.15)] border-[#9333EA]",
  ABSTAIN: "text-[#94A3B8] bg-[rgba(148,163,184,.1)] border-[#475569]",
  GATE_BLOCKED: "text-[#FBBF24] bg-[rgba(245,158,11,.12)] border-[#D97706]",
  PASS: "text-[#34D399] bg-[rgba(16,185,129,.15)] border-[#059669]",
  FAIL: "text-[#F87171] bg-[rgba(239,68,68,.15)] border-[#DC2626]",
};
