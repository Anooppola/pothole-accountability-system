import { useState } from "react";
import { Link, useParams } from "react-router-dom";
import { api, mediaSrc, useData } from "../../api.js";
import { Icon, Progress, Sev, fmtDate } from "../../components/ui.jsx";
import { useLang } from "../../i18n.jsx";
import { CitizenShell } from "./Home.jsx";

export default function ComplaintDetail() {
  const { id } = useParams();
  const { t } = useLang();
  const [c, err, reload] = useData(`/api/complaints/${id}`, [id]);
  const [reason, setReason] = useState("");
  const [msg, setMsg] = useState("");
  const [busy, setBusy] = useState(false);

  const answer = async (fixed) => {
    setBusy(true);
    try { await api(`/api/complaints/${id}/feedback`, { method: "POST", body: { fixed, reason } }); setMsg(t("thanks")); reload(); }
    catch (e) { setMsg(e.message); } finally { setBusy(false); }
  };

  return (
    <CitizenShell>
      <Link to="/c" className="btn secondary small" style={{ alignSelf: "flex-start" }}><Icon.back width="16" height="16" />{t("back")}</Link>
      {err && <div className="error">{err}</div>}
      {!c && !err && <div className="muted">{t("loading")}</div>}
      {c && (<div className="stack narrow">
        <div className="card stack">
          <div className="spread"><b>{c.complaint_id}</b><Sev level={c.severity} /></div>
          <div className="muted">{c.location_label || `${c.latitude?.toFixed(5)}, ${c.longitude?.toFixed(5)}`}</div>
          <Progress step={c.step} />
          {c.assignment && <div className="muted">{t("contractor")}: {c.assignment.contractor_name}{c.assignment.due_date ? ` · ${t("dueDate")} ${c.assignment.due_date}` : ""}</div>}
        </div>

        {c.status === "Resolved" && (
          <div className="card stack">
            <b>{t("contractorSays")}</b>
            <div className="photo-pair">
              <div>{c.evidence[0] && <img className="photo" alt={t("yourPhoto")} src={mediaSrc(c.evidence[0].url)} />}<div className="photo-cap">{t("yourPhoto")}</div></div>
              <div>{c.repairs.at(-1)?.after_url && <img className="photo" alt={t("repairPhoto")} src={mediaSrc(c.repairs.at(-1).after_url)} />}<div className="photo-cap">{t("repairPhoto")}</div></div>
            </div>
            <div className="field"><label htmlFor="why">{t("whyNot")}</label>
              <textarea id="why" className="input" value={reason} onChange={(e) => setReason(e.target.value)} /></div>
            <div className="row" style={{ flexWrap: "nowrap" }}>
              <button className="btn" style={{ flex: 1 }} disabled={busy} onClick={() => answer(true)}>{t("yesFixed")}</button>
              <button className="btn secondary" style={{ flex: 1 }} disabled={busy} onClick={() => answer(false)}>{t("noReopen")}</button>
            </div>
          </div>
        )}
        {msg && <div className="success" role="status">{msg}</div>}

        <div className="card">
          <div style={{ fontWeight: 700, marginBottom: 12 }}>{t("timeline")}</div>
          <div className="timeline">
            {c.history.slice().reverse().map((h) => (
              <div key={h.id} className="tl-item">
                <div className="tl-dot" />
                <div><div style={{ fontWeight: 600, fontSize: 14 }}>{h.new_status}</div>
                  <div className="muted">{fmtDate(h.changed_at)}{h.notes ? ` · ${h.notes}` : ""}</div></div>
              </div>
            ))}
          </div>
        </div>
      </div>)}
    </CitizenShell>
  );
}
