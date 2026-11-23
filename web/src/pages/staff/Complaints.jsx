import { useState } from "react";
import { api, mediaSrc, useAuth, useData } from "../../api.js";
import { Sev, fmtDate } from "../../components/ui.jsx";
import { useLang } from "../../i18n.jsx";

const STATUSES = ["Registered", "Under Review", "Assigned", "In Repair", "Resolved", "Reopened", "Closed"];

export default function Complaints() {
  const { t } = useLang();
  const { user } = useAuth();
  const official = user.role !== "contractor";
  const [status, setStatus] = useState("");
  const [list, err, reload] = useData(`/api/complaints${status ? `?status=${encodeURIComponent(status)}` : ""}`, [status]);
  const [contractors] = useData(official ? "/api/staff?role=contractor" : "/api/me", [official]);
  const [open, setOpen] = useState(null);

  return (<>
    <div className="spread">
      <h1 style={{ fontSize: 22 }}>{official ? t("complaints") : t("jobs")}</h1>
      <select className="input" style={{ width: 200 }} aria-label={t("status")} value={status} onChange={(e) => setStatus(e.target.value)}>
        <option value="">{t("all")}</option>{STATUSES.map((s) => <option key={s}>{s}</option>)}
      </select>
    </div>
    {err && <div className="error">{err}</div>}
    <div className="card table-wrap"><table>
      <thead><tr><th>{t("id")}</th><th>{t("location")}</th><th>{t("severity")}</th><th>{t("status")}</th><th>{t("contractor")}</th><th>{t("citizenReports")}</th><th /></tr></thead>
      <tbody>
        {list?.map((c) => (<Row key={c.complaint_id} c={c} official={official} contractors={Array.isArray(contractors) ? contractors : []}
          open={open === c.complaint_id} toggle={() => setOpen(open === c.complaint_id ? null : c.complaint_id)} reload={reload} />))}
        {list?.length === 0 && <tr><td colSpan="7" className="muted">{t("nothing")}</td></tr>}
      </tbody>
    </table></div>
  </>);
}

function Row({ c, official, contractors, open, toggle, reload }) {
  const { t } = useLang();
  return (<>
    <tr>
      <td><b>{c.complaint_id}</b><div className="muted">{fmtDate(c.created_at)}</div></td>
      <td>{c.location_label || ""}<div className="muted">{c.latitude?.toFixed(5)}, {c.longitude?.toFixed(5)}</div>
        {c.links.length > 0 && <div className="muted">AI: {c.links.map((l) => l.pothole_id).join(", ")}</div>}</td>
      <td><Sev level={c.severity} /></td>
      <td><span className="chip neutral">{c.status}</span></td>
      <td>{c.assignment?.contractor_name || "—"}{c.assignment?.due_date && <div className="muted">{c.assignment.due_date}</div>}</td>
      <td>{1 + (c.duplicate_count || 0)}</td>
      <td><button className="btn secondary small" onClick={toggle} aria-expanded={open}>{open ? "▲" : "▼"}</button></td>
    </tr>
    {open && <tr><td colSpan="7" style={{ background: "#F8FAFC" }}><Actions c={c} official={official} contractors={contractors} reload={reload} /></td></tr>}
  </>);
}

function Actions({ c, official, contractors, reload }) {
  const { t } = useLang();
  const [msg, setMsg] = useState("");
  const run = async (fn) => { setMsg(""); try { await fn(); reload(); } catch (e) { setMsg(e.message); } };

  const assign = (e) => { e.preventDefault(); const f = new FormData(e.target);
    run(() => api(`/api/complaints/${c.complaint_id}/assign`, { method: "POST", body: { contractor_id: Number(f.get("contractor")), due_date: f.get("due") } })); };
  const setStatus = (e) => { e.preventDefault(); const f = new FormData(e.target);
    run(() => api(`/api/complaints/${c.complaint_id}/status`, { method: "PATCH", body: { status: f.get("status"), notes: f.get("notes") } })); };
  const repair = (e) => { e.preventDefault(); const f = new FormData(e.target);
    run(() => api(`/api/complaints/${c.complaint_id}/repair`, { method: "POST", form: f })); };

  return (
    <div className="stack">
      <div className="row" style={{ alignItems: "flex-start" }}>
        {c.evidence.slice(0, 3).map((e) => e.evidence_type === "photo"
          ? <img key={e.id} className="thumb" alt="evidence" src={mediaSrc(e.url)} />
          : <a key={e.id} href={mediaSrc(e.url)} target="_blank" rel="noreferrer">video</a>)}
        {c.repairs.map((r) => r.after_url && <img key={r.id} className="thumb" alt={t("repairPhoto")} src={mediaSrc(r.after_url)} />)}
      </div>
      {official && (
        <div className="row" style={{ alignItems: "flex-end" }}>
          <form className="row" style={{ alignItems: "flex-end" }} onSubmit={assign}>
            <div className="field"><label>{t("contractor")}</label>
              <select name="contractor" className="input" style={{ width: 200 }} required defaultValue={c.assignment?.contractor_id || ""}>
                <option value="" disabled>—</option>{contractors.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
              </select></div>
            <div className="field"><label>{t("dueDate")}</label><input name="due" type="date" className="input" style={{ width: 170 }} /></div>
            <button className="btn small">{t("assign")}</button>
          </form>
          <form className="row" style={{ alignItems: "flex-end" }} onSubmit={setStatus}>
            <div className="field"><label>{t("status")}</label>
              <select name="status" className="input" style={{ width: 170 }} defaultValue={c.status}>{STATUSES.map((s) => <option key={s}>{s}</option>)}</select></div>
            <div className="field"><label>{t("notes")}</label><input name="notes" className="input" style={{ width: 220 }} /></div>
            <button className="btn secondary small">{t("save")}</button>
          </form>
        </div>
      )}
      {["Assigned", "In Repair", "Reopened"].includes(c.status) && (
        <form className="row" style={{ alignItems: "flex-end" }} onSubmit={repair}>
          <div className="field"><label>{t("afterPhoto")}</label><input name="after_photo" type="file" accept="image/*" capture="environment" className="input" style={{ paddingTop: 10, width: 260 }} required /></div>
          <div className="field"><label>{t("description")}</label><input name="description" className="input" style={{ width: 260 }} required /></div>
          <button className="btn small">{t("reportRepair")}</button>
        </form>
      )}
      {msg && <div className="error">{msg}</div>}
    </div>
  );
}
