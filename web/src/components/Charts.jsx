// Small dependency-free SVG charts: thin marks, recessive grid, hover tooltip, legend, table view.
// Colours: validated categorical slots 1-2 (blue, orange) from the data-viz reference palette.
import { useMemo, useRef, useState } from "react";

export const SERIES = ["#2a78d6", "#eb6834"];
const GRID = "#E2E8F0";
const AXIS_TEXT = "#64748B";

const niceMax = (v) => {
  if (v <= 0) return 1;
  const p = 10 ** Math.floor(Math.log10(v));
  return Math.ceil(v / p) * p;
};

function Tooltip({ tip }) {
  if (!tip) return null;
  return (
    <div className="chart-tip" style={{ left: tip.x, top: tip.y }} role="status">
      <div style={{ fontWeight: 600, marginBottom: 2 }}>{tip.title}</div>
      {tip.rows.map((r) => (
        <div key={r.label} className="row" style={{ gap: 6, flexWrap: "nowrap" }}>
          {r.color && <i className="dot" style={{ background: r.color }} />}<span>{r.label}</span><b style={{ marginLeft: "auto" }}>{r.value}</b>
        </div>
      ))}
    </div>
  );
}

function TableView({ columns, rows }) {
  return (
    <div className="table-wrap"><table>
      <thead><tr>{columns.map((c) => <th key={c}>{c}</th>)}</tr></thead>
      <tbody>{rows.map((r, i) => <tr key={i}>{r.map((v, j) => <td key={j}>{v ?? "–"}</td>)}</tr>)}</tbody>
    </table></div>
  );
}

function Frame({ title, subtitle, legend, table, children }) {
  const [asTable, setAsTable] = useState(false);
  return (
    <figure className="card chart" style={{ margin: 0 }}>
      <div className="spread" style={{ marginBottom: 8 }}>
        <figcaption><div style={{ fontWeight: 700, fontSize: 15 }}>{title}</div>{subtitle && <div className="muted">{subtitle}</div>}</figcaption>
        <button className="btn secondary small" onClick={() => setAsTable(!asTable)} aria-pressed={asTable}>{asTable ? "Chart" : "Table"}</button>
      </div>
      {legend && !asTable && <div className="legend" style={{ marginBottom: 6 }}>{legend.map((l) => (
        <span key={l.label}><i className="dot" style={{ background: l.color }} />{l.label}</span>))}</div>}
      {asTable ? <TableView {...table} /> : children}
    </figure>
  );
}

// series: [{ key, label }] ; data: [{ x: label, [key]: number }]
export function LineChart({ title, subtitle, data, series, height = 220, format = (v) => v }) {
  const ref = useRef(null);
  const [tip, setTip] = useState(null);
  const [hover, setHover] = useState(null);
  const W = 640, H = height, L = 36, R = 12, T = 10, B = 26;
  const max = useMemo(() => niceMax(Math.max(1, ...data.flatMap((d) => series.map((s) => d[s.key] || 0)))), [data, series]);
  const x = (i) => L + (data.length <= 1 ? 0 : (i * (W - L - R)) / (data.length - 1));
  const y = (v) => T + (H - T - B) * (1 - v / max);
  const ticks = [0, max / 2, max];
  const move = (e) => {
    const box = ref.current.getBoundingClientRect();
    const px = ((e.clientX - box.left) / box.width) * W;
    const i = Math.max(0, Math.min(data.length - 1, Math.round(((px - L) / (W - L - R)) * (data.length - 1))));
    setHover(i);
    setTip({ x: Math.min(box.width - 150, (x(i) / W) * box.width + 12), y: 8, title: data[i].x,
      rows: series.map((s, k) => ({ label: s.label, value: format(data[i][s.key] || 0), color: SERIES[k] })) });
  };
  return (
    <Frame title={title} subtitle={subtitle} legend={series.length > 1 ? series.map((s, k) => ({ label: s.label, color: SERIES[k] })) : null}
      table={{ columns: ["Week", ...series.map((s) => s.label)], rows: data.map((d) => [d.x, ...series.map((s) => d[s.key] || 0)]) }}>
      <div style={{ position: "relative" }}>
        <svg ref={ref} viewBox={`0 0 ${W} ${H}`} width="100%" role="img" aria-label={title}
          onMouseMove={move} onMouseLeave={() => { setTip(null); setHover(null); }}>
          {ticks.map((t) => (<g key={t}><line x1={L} x2={W - R} y1={y(t)} y2={y(t)} stroke={GRID} />
            <text x={L - 6} y={y(t) + 4} textAnchor="end" fontSize="11" fill={AXIS_TEXT}>{format(Math.round(t * 10) / 10)}</text></g>))}
          {data.map((d, i) => {
            const step = Math.ceil(data.length / 6);
            const show = i === data.length - 1 || (i % step === 0 && data.length - 1 - i >= step * 0.6);  // no overlap with the last label
            return show;
          }).map((show, i) => show && (
            <text key={data[i].x} x={x(i)} y={H - 6} textAnchor="middle" fontSize="11" fill={AXIS_TEXT}>{data[i].x}</text>))}
          {hover !== null && <line x1={x(hover)} x2={x(hover)} y1={T} y2={H - B} stroke="#94A3B8" strokeDasharray="3 3" />}
          {series.map((s, k) => (
            <g key={s.key}>
              <polyline fill="none" stroke={SERIES[k]} strokeWidth="2" strokeLinejoin="round" strokeLinecap="round"
                points={data.map((d, i) => `${x(i)},${y(d[s.key] || 0)}`).join(" ")} />
              {hover !== null && <circle cx={x(hover)} cy={y(data[hover][s.key] || 0)} r="5" fill={SERIES[k]} stroke="#fff" strokeWidth="2" />}
              {series.length <= 4 && data.length > 0 && (
                <text x={x(data.length - 1) - 4} y={y(data[data.length - 1][s.key] || 0) - 8} textAnchor="end" fontSize="11" fill="#334155">{s.label}</text>)}
            </g>
          ))}
        </svg>
        <Tooltip tip={tip} />
      </div>
    </Frame>
  );
}

// data: [{ label, value }]  (one series, horizontal bars - good for long ward names)
export function BarChart({ title, subtitle, data, format = (v) => v, unit = "", emptyText = "No data yet" }) {
  const [tip, setTip] = useState(null);
  const rows = data.filter((d) => d.value !== null && d.value !== undefined);
  const max = niceMax(Math.max(1, ...rows.map((d) => d.value)));
  const rowH = 30, W = 640, L = 120, R = 70, H = Math.max(rowH, rows.length * rowH) + 8;
  return (
    <Frame title={title} subtitle={subtitle} table={{ columns: ["", title], rows: data.map((d) => [d.label, d.value === null ? null : `${format(d.value)}${unit}`]) }}>
      {rows.length === 0 ? <div className="muted" style={{ padding: "24px 0" }}>{emptyText}</div> : (
        <div style={{ position: "relative" }}>
          <svg viewBox={`0 0 ${W} ${H}`} width="100%" role="img" aria-label={title} onMouseLeave={() => setTip(null)}>
            {rows.map((d, i) => {
              const w = Math.max(2, ((W - L - R) * d.value) / max);
              const yy = 4 + i * rowH;
              return (
                <g key={d.label} onMouseMove={(e) => {
                  const box = e.currentTarget.ownerSVGElement.getBoundingClientRect();
                  setTip({ x: Math.min(box.width - 150, e.clientX - box.left + 12), y: e.clientY - box.top - 40, title: d.label,
                    rows: [{ label: title, value: `${format(d.value)}${unit}` }] });
                }}>
                  <rect x="0" y={yy} width={W} height={rowH} fill="transparent" />
                  <text x={L - 8} y={yy + 19} textAnchor="end" fontSize="12" fill="#334155">{d.label}</text>
                  <rect x={L} y={yy + 6} width={w} height={rowH - 12} rx="4" fill={SERIES[0]} />
                  <text x={L + w + 6} y={yy + 19} fontSize="12" fill="#0F172A">{format(d.value)}{unit}</text>
                </g>
              );
            })}
          </svg>
          <Tooltip tip={tip} />
        </div>
      )}
    </Frame>
  );
}

export function Stat({ label, value, sub, tone }) {
  return (
    <div className="card kpi"><div className="l">{label}</div>
      <div className="v" style={{ color: tone }}>{value}</div>{sub && <div className="s">{sub}</div>}</div>
  );
}
