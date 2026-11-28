import { useState } from "react";
import { mediaSrc, useData } from "../../api.js";
import { BarChart, LineChart, Stat } from "../../components/Charts.jsx";
import { useLang } from "../../i18n.jsx";
import { Grade, inr } from "../Public.jsx";

const shortWeek = (iso) => new Date(iso).toLocaleDateString(undefined, { day: "2-digit", month: "short" });

export default function Analytics() {
  const { t } = useLang();
  const [weeks, setWeeks] = useState(12);
  const [d, err] = useData(`/api/analytics?weeks=${weeks}`, [weeks]);
  if (err) return <div className="error">{err}</div>;
  if (!d) return <div className="muted">{t("loading")}</div>;
  const series = d.weeks.map((w) => ({ ...w, x: shortWeek(w.week) }));
  const wards = d.wards.filter((w) => w.ward !== "Unmapped" || w.open);
  return (<>
    <div className="spread">
      <h1 style={{ fontSize: 22 }}>{t("analytics")}</h1>
      <div className="status-tabs" role="tablist" aria-label={t("period")}>
        {[8, 12, 26].map((n) => <button key={n} role="tab" aria-selected={weeks === n} onClick={() => setWeeks(n)}>{n} {t("weeksShort")}</button>)}
      </div>
    </div>
    <div className="kpis">
      <Stat label={t("onTime")} value={d.sla.pct === null ? "–" : `${d.sla.pct}%`} sub={`${d.sla.on_time} ${t("onTimeOf")} ${d.sla.on_time + d.sla.late}`} />
      <Stat label={t("openDefects")} value={d.severity_open.Minor + d.severity_open.Moderate + d.severity_open.Critical}
        sub={`${d.severity_open.Critical} ${t("Critical")} · ${d.severity_open.Moderate} ${t("Moderate")} · ${d.severity_open.Minor} ${t("Minor")}`} />
      <Stat label={t("estBudget")} value={inr(wards.reduce((a, w) => a + w.budget, 0))} sub={t("placeholderRates")} />
      <Stat label={t("reopenedTab")} value={series.reduce((a, w) => a + w.reopened, 0)} sub={t("inPeriod")} tone="#B54708" />
    </div>
    <div className="chart-grid">
      <LineChart title={t("createdVsClosed")} subtitle={t("perWeek")} data={series}
        series={[{ key: "created", label: t("newComplaints") }, { key: "closed", label: t("closedTab") }]} />
      <LineChart title={t("backlog")} subtitle={t("backlogSub")} data={series} series={[{ key: "backlog", label: t("openAtWeekEnd") }]} />
      <BarChart title={t("avgRepairDays")} subtitle={t("byWard")} data={wards.filter((w) => w.avg_repair_days !== null).map((w) => ({ label: w.ward, value: w.avg_repair_days }))}
        unit={` ${t("daysShort")}`} emptyText={t("noRepairsYet")} />
      <LineChart title={t("reopenedRepairs")} subtitle={t("perWeek")} data={series} series={[{ key: "reopened", label: t("reopenedTab") }]} />
      <BarChart title={t("estBudget")} subtitle={t("byWardOpen")} data={wards.filter((w) => w.budget > 0).map((w) => ({ label: w.ward, value: w.budget }))} format={inr} emptyText={t("nothing")} />
      <BarChart title={t("rhi")} subtitle={t("rhiSub")} data={wards.map((w) => ({ label: w.ward, value: w.rhi }))} emptyText={t("noSurveyYet")} />
    </div>
    <div className="card table-wrap">
      <b>{t("wardScorecard")}</b>
      <table style={{ marginTop: 8 }}>
        <thead><tr><th>{t("ward")}</th><th>{t("rhi")}</th><th>{t("open")}</th><th>{t("Critical")}</th><th>{t("closedTab")}</th><th>{t("avgRepairDays")}</th><th>{t("estBudget")}</th></tr></thead>
        <tbody>{wards.map((w) => (<tr key={w.ward}><td><b>{w.ward}</b></td>
          <td><div className="row" style={{ gap: 8, flexWrap: "nowrap" }}><Grade g={w.grade} />{w.rhi ?? <span className="muted">{t("notSurveyed")}</span>}</div></td>
          <td>{w.open}</td><td>{w.critical_open}</td><td>{w.closed}</td><td>{w.avg_repair_days ?? "–"}</td><td>{inr(w.budget)}</td></tr>))}</tbody>
      </table>
    </div>
    <WardReport />
  </>);
}

function WardReport() {
  const { t } = useLang();
  const [wardList] = useData("/api/wards");
  const [ward, setWard] = useState("");
  const [month, setMonth] = useState(new Date().toISOString().slice(0, 7));
  const href = ward ? mediaSrc(`/api/reports/ward.pdf?ward=${encodeURIComponent(ward)}&month=${month}`) : "";
  return (
    <div className="card stack">
      <b>{t("wardReportPdf")}</b>
      <div className="row" style={{ alignItems: "flex-end" }}>
        <div className="field" style={{ minWidth: 200 }}><label htmlFor="rp-ward">{t("ward")}</label>
          <select id="rp-ward" className="input" value={ward} onChange={(e) => setWard(e.target.value)}>
            <option value="" disabled>{t("choose")}</option>{(wardList || []).map((w) => <option key={w}>{w}</option>)}</select></div>
        <div className="field"><label htmlFor="rp-month">{t("month")}</label>
          <input id="rp-month" className="input" type="month" value={month} onChange={(e) => setMonth(e.target.value)} /></div>
        <a className={`btn${ward ? "" : " disabled"}`} href={href || undefined} aria-disabled={!ward} download>{t("downloadPdf")}</a>
      </div>
    </div>
  );
}
