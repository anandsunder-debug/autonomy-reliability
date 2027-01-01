export const Stat = ({ label, value, sub, id }) => (
  <div className="panel p-3 rise" data-testid={id}>
    <div className="label-xs">{label}</div>
    <div className="font-mono text-lg sm:text-xl font-semibold text-slate-100 mt-1" data-testid={`${id}-value`}>{value}</div>
    {sub && <div className="text-[10px] text-slate-500 font-mono mt-0.5">{sub}</div>}
  </div>
);
