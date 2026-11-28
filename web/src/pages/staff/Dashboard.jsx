import { Link } from "react-router-dom";
import { mediaSrc, useData } from "../../api.js";
import MapView from "../../components/MapView.jsx";
import { Prio, RepairChip, Sev } from "../../components/ui.jsx";
import { useLang } from "../../i18n.jsx";

export default function Dashboard() {
  const { t } = useLang();
  const [d, err] = useData("/api/dashboard");
  if (err) return <div className="error">{err}</div>;
  if (!d) return <div className="muted">{t("loading")}</div>;
  const k = d.kpis;
  const points = [
    ...d.map.potholes.map((p) => ({ id: p.id, lat: p.latitude, lon: p.longitude, severity: p.severity, kind: "pothole",
      label: `${p.priority} · ${p.authority || ""}` })),
    ...d.map.complaints.map((c) => ({ id: c.complaint_id, lat: c.latitude, lon: c.longitude, severity: c.severity, kind: "complaint",
      label: `${t("citizen")} · ${c.status}` })),
  ];
  const kpis = [
    { l: t("openPotholes"), v: k.open_potholes, s: t("openSub") },
    { l: t("p1"), v: k.p1_urgent, s: t("p1Sub"), c: "#B42318" },
    { l: t("verifiedFixed"), v: k.verified_repaired, s: t("verifiedSub"), c: "#15803D" },
    { l: t("failed"), v: k.failed_repairs, s: t("failedSub"), c: "#B54708" },
    { l: t("estBudget"), v: `₹${Math.round(k.budget).toLocaleString("en-IN")}`, s: t("placeholderRates") },
    { l: t("escalatedTab"), v: k.escalated, s: t("escalatedSub"), c: k.escalated ? "#B42318" : undefined },
  ];
  return (<>
    <div className="spread">
      <div><h1 style={{ fontSize: 22 }}>{t("dashboard")}</h1>
        <div className="muted">{k.open_complaints} {t("complaints").toLowerCase()} · {k.pending_review} {t("aiDetections")} {t("pending").toLowerCase()}</div></div>
      <Link className="btn" to="/s/videos">{t("uploadVideo")}</Link>
    </div>
    <div className="kpis">
      {kpis.map((x) => (
        <div key={x.l} className="card kpi"><div className="l">{x.l}</div><div className="v" style={{ color: x.c }}>{x.v}</div><div className="s">{x.s}</div></div>
      ))}
    </div>
    <div className="grid-2">
      <div className="card stack">
        <div className="spread"><b>{t("potholeMap")}</b>
          <div className="legend">
            <span><i className="dot" style={{ background: "#B42318" }} />{t("Critical")}</span>
            <span><i className="dot" style={{ background: "#F79009" }} />{t("Moderate")}</span>
            <span><i className="dot" style={{ background: "#60A5FA" }} />{t("Minor")}</span>
          </div></div>
        <MapView points={points} />
      </div>
      <div className="stack">
        <div className="card">
          <b>{t("priorityQueue")}</b>
          {d.queue.length === 0 && <div className="muted" style={{ marginTop: 8 }}>{t("nothing")}</div>}
          {d.queue.map((p) => (
            <div key={p.id} className="queue-row">
              <Prio priority={p.priority} />
              <div style={{ flex: 1, minWidth: 0 }}>
                <div style={{ fontSize: 13, fontWeight: 600 }}>{p.id}</div>
                <div className="muted" style={{ fontSize: 12 }}>{t(p.severity)}{p.area_m2 ? ` · ≈${p.area_m2} m²` : ""} · ₹{p.estimate.cost.toLocaleString("en-IN")} · {p.authority || "—"}{p.citizen_reports ? ` · ${p.citizen_reports} ${t("reports")}` : ""}</div>
              </div>
              <Sev level={p.severity} />
            </div>
          ))}
        </div>
        <div className="card stack">
          <b>{t("repairVerification")}</b>
          {d.failed_repairs.length === 0 && <div className="muted">{t("noFailed")}</div>}
          {d.failed_repairs.map((r) => (
            <div key={r.id} className="stack" style={{ gap: 8 }}>
              <div className="spread"><span style={{ fontSize: 13, fontWeight: 600 }}>{r.pothole_id}</span><RepairChip status={r.status} /></div>
              <div className="photo-pair">
                <div><img className="photo" alt={t("before")} src={mediaSrc(r.before_url)} /><div className="photo-cap">{t("before")}</div></div>
                <div>{r.after_url ? <img className="photo" alt={t("after")} src={mediaSrc(r.after_url)} /> : <div className="photo" />}<div className="photo-cap">{t("after")}</div></div>
              </div>
            </div>
          ))}
        </div>
      </div>
    </div>
  </>);
}
