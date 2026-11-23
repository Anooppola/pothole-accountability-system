import { useState } from "react";
import { api, mediaSrc, useData } from "../../api.js";
import { RepairChip, Sev } from "../../components/ui.jsx";
import { useLang } from "../../i18n.jsx";

export default function Reinspect() {
  const { t } = useLang();
  const [videos] = useData("/api/videos");
  const [history, , reload] = useData("/api/reinspections");
  const [before, setBefore] = useState("");
  const [after, setAfter] = useState("");
  const [res, setRes] = useState(null);
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);
  const done = (videos || []).filter((v) => v.status === "done");

  const run = async (e) => {
    e.preventDefault(); setErr(""); setBusy(true);
    try { setRes(await api("/api/reinspect", { method: "POST", body: { before_video_id: Number(before), after_video_id: Number(after) } })); reload(); }
    catch (e2) { setErr(e2.message); } finally { setBusy(false); }
  };
  const rows = res?.results || history || [];

  return (<>
    <h1 style={{ fontSize: 22 }}>{t("reinspection")}</h1>
    <form className="card row" style={{ alignItems: "flex-end" }} onSubmit={run}>
      <div className="field" style={{ flex: 1, minWidth: 220 }}><label htmlFor="b">{t("beforeVideo")}</label>
        <select id="b" className="input" value={before} onChange={(e) => setBefore(e.target.value)} required>
          <option value="" disabled>—</option>{done.map((v) => <option key={v.id} value={v.id}>#{v.id} {v.filename}</option>)}</select></div>
      <div className="field" style={{ flex: 1, minWidth: 220 }}><label htmlFor="a">{t("afterVideo")}</label>
        <select id="a" className="input" value={after} onChange={(e) => setAfter(e.target.value)} required>
          <option value="" disabled>—</option>{done.map((v) => <option key={v.id} value={v.id}>#{v.id} {v.filename}</option>)}</select></div>
      <button className="btn" disabled={busy || !before || !after || before === after}>{t("runCheck")}</button>
    </form>
    {err && <div className="error">{err}</div>}
    {res && (
      <div className="kpis">
        {Object.entries(res.summary).map(([k, v]) => <div key={k} className="card kpi"><div className="l">{t(k)}</div><div className="v">{v}</div></div>)}
      </div>
    )}
    <div className="card table-wrap"><table>
      <thead><tr><th>{t("id")}</th><th>{t("severity")}</th><th>{t("status")}</th><th>{t("before")}</th><th>{t("after")}</th><th>m</th></tr></thead>
      <tbody>
        {rows.map((r) => (
          <tr key={r.id}><td><b>{r.pothole_id}</b><div className="muted">#{r.before_video_id} → #{r.after_video_id}</div></td>
            <td><Sev level={r.severity} /></td><td><RepairChip status={r.status} /></td>
            <td>{r.before_url && <img className="thumb" alt={t("before")} src={mediaSrc(r.before_url)} />}</td>
            <td>{r.after_url ? <img className="thumb" alt={t("after")} src={mediaSrc(r.after_url)} /> : "—"}</td>
            <td>{r.distance_m ?? ""}</td></tr>
        ))}
        {rows.length === 0 && <tr><td colSpan="6" className="muted">{t("nothing")}</td></tr>}
      </tbody>
    </table></div>
  </>);
}
