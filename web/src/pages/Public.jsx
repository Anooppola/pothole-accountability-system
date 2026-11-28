import "leaflet/dist/leaflet.css";
import { Link } from "react-router-dom";
import { CircleMarker, MapContainer, Polygon, Popup, TileLayer, Tooltip } from "react-leaflet";
import { useData } from "../api.js";
import { Stat } from "../components/Charts.jsx";
import { LangToggle, Logo } from "../components/ui.jsx";
import { useLang } from "../i18n.jsx";

const SEV = { Critical: "#B42318", Moderate: "#F79009", Minor: "#60A5FA" };
const GRADE_FILL = { A: "#16A34A", B: "#65A30D", C: "#CA8A04", D: "#EA580C", E: "#DC2626" };
export const inr = (v) => `₹${Math.round(v || 0).toLocaleString("en-IN")}`;

export function Grade({ g }) {
  return <span className={`grade ${g || "none"}`} title={g ? `Grade ${g}` : "Not surveyed"}>{g || "–"}</span>;
}

// Public transparency page: no login, no personal data.
export default function Public() {
  const { t } = useLang();
  const [d, err] = useData("/api/public/summary");
  const gradeOf = Object.fromEntries((d?.wards || []).map((w) => [w.ward, w]));
  return (
    <div style={{ minHeight: "100vh", background: "var(--bg)" }}>
      <header className="public-top"><div className="inner">
        <div><Logo /><div style={{ fontSize: 13, color: "#C7D2FE", marginTop: 6 }}>{t("publicTitle")}</div></div>
        <div className="row"><LangToggle onDark /><Link to="/login" className="btn secondary small">{t("signIn")}</Link></div>
      </div></header>
      <main className="public-body">
        {err && <div className="error">{err}</div>}
        {!d && !err && <div className="muted">{t("loading")}</div>}
        {d && (<>
          <div className="muted">{t("publicIntro")} · {t("updated")} {new Date(d.generated_at).toLocaleString()}</div>
          <div className="kpis">
            <Stat label={t("openDefects")} value={d.totals.open} sub={`${d.totals.critical_open} ${t("Critical").toLowerCase()}`} />
            <Stat label={t("fixedClosed")} value={d.totals.closed} tone="#15803D" />
            <Stat label={t("avgRepairDays")} value={d.totals.avg_repair_days ?? "–"} sub={t("daysFromReport")} />
            <Stat label={t("onTime")} value={d.totals.sla.pct === null ? "–" : `${d.totals.sla.pct}%`} sub={`${d.totals.sla.on_time} / ${d.totals.sla.on_time + d.totals.sla.late}`} />
            <Stat label={t("estBudget")} value={inr(d.totals.budget)} sub={t("placeholderRates")} />
          </div>

          <div className="card stack">
            <div className="spread"><b>{t("roadHealthMap")}</b>
              <div className="legend">{Object.entries(SEV).map(([k, c]) => <span key={k}><i className="dot" style={{ background: c }} />{t(k)}</span>)}</div></div>
            <div className="map" style={{ height: 460 }}>
              <MapContainer center={d.points[0] ? [d.points[0].lat, d.points[0].lon] : [12.9716, 77.5946]} zoom={d.points.length ? 13 : 11}
                style={{ height: "100%", width: "100%" }} scrollWheelZoom={false}>
                <TileLayer attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'
                  url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png" />
                {d.ward_areas.map((w) => {
                  const s = gradeOf[w.name];
                  const fill = s?.grade ? GRADE_FILL[s.grade] : "#94A3B8";
                  return (
                    <Polygon key={w.name} positions={w.polygon} pathOptions={{ color: fill, weight: 1.5, fillColor: fill, fillOpacity: s?.grade ? 0.18 : 0.06 }}>
                      <Tooltip sticky>{w.name}: {s?.grade ? `RHI ${s.rhi} (${s.grade})` : t("notSurveyed")} · {s?.open ?? 0} {t("open")}</Tooltip>
                    </Polygon>
                  );
                })}
                {d.points.map((p, i) => (
                  <CircleMarker key={i} center={[p.lat, p.lon]} radius={7} pathOptions={{ color: "#fff", weight: 2, fillColor: SEV[p.severity], fillOpacity: 1 }}>
                    <Popup>{t(p.severity)} · {p.source}<br />{p.ward}</Popup>
                  </CircleMarker>
                ))}
              </MapContainer>
            </div>
            <div className="muted">{t("wardNote")}</div>
          </div>

          <div className="card table-wrap">
            <b>{t("wardScorecard")}</b>
            <table style={{ marginTop: 8 }}>
              <thead><tr><th>{t("ward")}</th><th>{t("rhi")}</th><th>{t("open")}</th><th>{t("Critical")}</th><th>{t("fixedClosed")}</th>
                <th>{t("avgRepairDays")}</th><th>{t("reopenedTab")}</th><th>{t("surveyed")}</th><th>{t("estBudget")}</th></tr></thead>
              <tbody>{d.wards.map((w) => (
                <tr key={w.ward}><td><b>{w.ward}</b></td>
                  <td><div className="row" style={{ gap: 8, flexWrap: "nowrap" }}><Grade g={w.grade} />{w.rhi ?? <span className="muted">{t("notSurveyed")}</span>}</div></td>
                  <td>{w.open}</td><td>{w.critical_open}</td><td>{w.closed}</td><td>{w.avg_repair_days ?? "–"}</td><td>{w.reopened}</td>
                  <td>{w.surveyed_km} km</td><td>{inr(w.budget)}</td></tr>))}</tbody>
            </table>
            <div className="muted" style={{ marginTop: 8 }}>{t("rhiExplain")}</div>
          </div>

          <div className="card table-wrap">
            <b>{t("contractorScorecard")}</b>
            <table style={{ marginTop: 8 }}>
              <thead><tr><th>{t("contractor")}</th><th>{t("jobsCol")}</th><th>{t("passRate")}</th><th>{t("passed")}</th><th>{t("failedRepairs")}</th>
                <th>{t("overdue")}</th><th>{t("avgDaysToRepair")}</th></tr></thead>
              <tbody>{d.contractors.map((c) => (
                <tr key={c.employee_id}><td><b>{c.contractor}</b></td><td>{c.jobs}</td>
                  <td>{c.pass_rate === null ? <span className="muted">–</span> : <b style={{ color: c.pass_rate >= 80 ? "#15803D" : c.pass_rate >= 50 ? "#B54708" : "#B42318" }}>{c.pass_rate}%</b>}</td>
                  <td>{c.passed}</td><td>{c.failed}</td><td>{c.overdue}</td><td>{c.avg_days_to_repair ?? "–"}</td></tr>))}
                {d.contractors.length === 0 && <tr><td colSpan="7" className="muted">{t("nothing")}</td></tr>}</tbody>
            </table>
            <div className="muted" style={{ marginTop: 8 }}>{t("passExplain")}</div>
          </div>
        </>)}
      </main>
    </div>
  );
}
