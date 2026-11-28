import { useState } from "react";
import { api, mediaSrc, useData } from "../../api.js";
import { Prio, RepairChip, Sev } from "../../components/ui.jsx";
import { useLang } from "../../i18n.jsx";

export default function Review() {
  const { t } = useLang();
  const [filter, setFilter] = useState("Pending");
  const [list, err, reload] = useData(`/api/potholes${filter ? `?review=${filter}` : ""}`, [filter]);
  const decide = async (id, status) => { await api(`/api/potholes/${id}/review`, { method: "PATCH", body: { status } }); reload(); };
  const tabs = [["Pending", t("pending")], ["Approved", t("approved")], ["Rejected", t("rejected")], ["", t("all")]];
  return (<>
    <div className="spread">
      <h1 style={{ fontSize: 22 }}>{t("aiDetections")}</h1>
      <div className="tabs" style={{ gridTemplateColumns: "repeat(4, auto)" }} role="tablist">
        {tabs.map(([v, l]) => <button key={l} role="tab" aria-selected={filter === v} onClick={() => setFilter(v)} style={{ padding: "0 14px" }}>{l}</button>)}
      </div>
    </div>
    {err && <div className="error">{err}</div>}
    {list?.length === 0 && <div className="card muted">{t("nothing")}</div>}
    <div className="det-grid">
      {list?.map((p) => (
        <div key={p.id} className="card stack" style={{ gap: 10 }}>
          {p.image_url ? <a href={mediaSrc(p.image_url)} target="_blank" rel="noreferrer"><img className="photo" alt={p.id} src={mediaSrc(p.crop_url || p.image_url)} /></a> : <div className="photo" />}
          <div className="spread"><b style={{ fontSize: 14 }}>{p.id}</b><div className="row" style={{ gap: 6 }}><Sev level={p.severity} /><Prio priority={p.priority} /></div></div>
          <div className="muted" style={{ fontSize: 12 }}>
            {t("confidence")} {Math.round((p.confidence || 0) * 100)}% · {p.frames_seen} {t("frames")}{p.in_path ? ` · ${t("inPath")}` : ""} · score {p.score}{p.area_m2 ? ` · ≈${p.area_m2} m²` : ""} · ₹{p.estimate.cost.toLocaleString("en-IN")}
            <br />{t("authority")}: {p.authority || "—"}{p.citizen_reports ? ` · ${p.citizen_reports} ${t("reports")}` : ""}
          </div>
          <RepairChip status={p.repair_status} />
          <div className="row" style={{ flexWrap: "nowrap" }}>
            <button className="btn small" style={{ flex: 1 }} disabled={p.review_status === "Approved"} onClick={() => decide(p.id, "Approved")}>{t("approve")}</button>
            <button className="btn secondary small" style={{ flex: 1 }} disabled={p.review_status === "Rejected"} onClick={() => decide(p.id, "Rejected")}>{t("reject")}</button>
          </div>
        </div>
      ))}
    </div>
  </>);
}
