import { useEffect, useMemo, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { api, mediaSrc, useAuth, useData } from "../../api.js";
import { Sev, fmtDate } from "../../components/ui.jsx";
import { useLang } from "../../i18n.jsx";

// Status tabs: what staff work on, in workflow order.
const TABS = [
  ["all", null],
  ["new", ["Registered", "Under Review"]],
  ["reopenedTab", ["Reopened"]],
  ["assignedTab", ["Assigned", "In Repair"]],
  ["awaitingCheck", ["Resolved"]],
  ["closedTab", ["Closed"]],
  ["duplicateTab", ["Duplicate"]],
  ["escalatedTab", "escalated"],
  ["possibleDupTab", "possibleDup"],
];
const CONTRACTOR_TABS = [["all", null], ["toDo", ["Assigned", "Reopened"]], ["inProgress", ["In Repair"]], ["doneTab", ["Resolved", "Closed"]]];

const STATUS_CLASS = {
  Registered: "neutral", "Under Review": "neutral", Reopened: "Critical", Assigned: "Minor", "In Repair": "Minor",
  Resolved: "Moderate", Closed: "ok", Duplicate: "neutral",
};

export function StatusChip({ status }) {
  const { t } = useLang();
  return <span className={`chip ${STATUS_CLASS[status] || "neutral"}`}>{t(`st.${status}`)}</span>;
}

const matches = (c, st) => (st === "escalated" ? !!c.escalation : st === "possibleDup" ? !!c.possible_duplicate_of
  : !st || st.includes(c.status));

export default function Complaints() {
  const { t } = useLang();
  const { user } = useAuth();
  const official = user.role !== "contractor";
  const [list, err, reload] = useData("/api/complaints");
  const [params, setParams] = useSearchParams();
  const [tab, setTab] = useState(official ? "new" : "toDo");
  const [q, setQ] = useState("");
  const selected = params.get("id");
  const select = (id) => setParams(id ? { id } : {});
  const tabs = official ? TABS : CONTRACTOR_TABS;

  const counts = useMemo(() => Object.fromEntries(tabs.map(([k, st]) =>
    [k, (list || []).filter((c) => matches(c, st)).length])), [list, tabs]);
  const rows = useMemo(() => {
    const st = tabs.find(([k]) => k === tab)?.[1];
    const needle = q.trim().toLowerCase();
    return (list || [])
      .filter((c) => matches(c, st))
      .filter((c) => !needle || [c.complaint_id, c.location_label, c.citizen_name, c.assignment?.contractor_name]
        .some((v) => (v || "").toLowerCase().includes(needle)))
      .sort((a, b) => (b.overdue - a.overdue) || b.updated_at.localeCompare(a.updated_at));
  }, [list, tab, q, tabs]);

  return (<>
    <div className="spread">
      <h1 style={{ fontSize: 22 }}>{official ? t("complaints") : t("jobs")}</h1>
      <input className="input" style={{ width: 280 }} type="search" aria-label={t("searchComplaints")}
        placeholder={t("searchComplaints")} value={q} onChange={(e) => setQ(e.target.value)} />
    </div>
    <div className="status-tabs" role="tablist" aria-label={t("status")}>
      {tabs.map(([k]) => (
        <button key={k} role="tab" aria-selected={tab === k} onClick={() => setTab(k)}>
          {t(k)} <span className="count">{counts[k] ?? 0}</span>
        </button>
      ))}
    </div>
    {err && <div className="error">{err}</div>}

    <div className={`work-area${selected ? " has-panel" : ""}`}>
      <div className="card table-wrap" style={{ padding: 0 }}>
        <table className="clickable">
          <thead><tr><th>{t("id")}</th><th>{t("location")}</th><th>{t("severity")}</th><th>{t("status")}</th><th>{t("contractor")}</th></tr></thead>
          <tbody>
            {!list && <tr><td colSpan="5" className="muted">{t("loading")}</td></tr>}
            {rows.map((c) => (
              <tr key={c.complaint_id} className={selected === c.complaint_id ? "sel" : ""}
                onClick={() => select(c.complaint_id)} onKeyDown={(e) => e.key === "Enter" && select(c.complaint_id)} tabIndex={0}
                aria-selected={selected === c.complaint_id}>
                <td><b>{c.complaint_id}</b><div className="muted">{fmtDate(c.created_at)}</div></td>
                <td>{c.location_label || <span className="muted">{c.latitude?.toFixed(5)}, {c.longitude?.toFixed(5)}</span>}
                  {c.duplicate_count > 0 && <div className="muted">+{c.duplicate_count} {t("moreReports")}</div>}</td>
                <td><Sev level={c.severity} /></td>
                <td><StatusChip status={c.status} />{c.overdue && <div><span className="chip Critical" style={{ marginTop: 4 }}>{t("overdue")}</span></div>}
                  {c.escalation && <div><span className="chip Critical" style={{ marginTop: 4 }}>↑ {c.escalation.to}</span></div>}
                  {c.possible_duplicate_of && <div><span className="chip Moderate" style={{ marginTop: 4 }}>⚠ {t("possibleDupOf")} {c.possible_duplicate_of}</span></div>}</td>
                <td>{c.assignment?.contractor_name || <span className="muted">—</span>}
                  {c.assignment?.due_date && <div className="muted">{t("due")} {c.assignment.due_date}</div>}</td>
              </tr>
            ))}
            {list && rows.length === 0 && <tr><td colSpan="5" className="muted">{t("nothing")}</td></tr>}
          </tbody>
        </table>
      </div>
      {selected && <ComplaintPanel key={selected} id={selected} onClose={() => select(null)} onChanged={reload} />}
    </div>
  </>);
}

function ComplaintPanel({ id, onClose, onChanged }) {
  const { t } = useLang();
  const [c, setC] = useState(null);
  const [err, setErr] = useState("");
  const [toast, setToast] = useState("");

  const load = () => api(`/api/complaints/${id}`).then(setC).catch((e) => setErr(e.message));
  useEffect(() => { load(); }, [id]); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => { if (!toast) return undefined; const h = setTimeout(() => setToast(""), 4000); return () => clearTimeout(h); }, [toast]);

  // every action returns the updated complaint -> show it at once, refresh the list behind
  const done = (updated, message) => { setC(updated); setToast(message); onChanged(); };

  return (
    <aside className="card panel" aria-label={id}>
      <div className="spread">
        <div><div style={{ fontSize: 18, fontWeight: 700 }}>{id}</div>{c && <div className="muted">{fmtDate(c.created_at)} · {c.citizen_name}</div>}</div>
        <button className="btn secondary small" onClick={onClose} aria-label={t("close")}>✕</button>
      </div>
      {err && <div className="error">{err}</div>}
      {!c && !err && <div className="muted">{t("loading")}</div>}
      {c && (<>
        <div className="row"><StatusChip status={c.status} /><Sev level={c.severity} />
          {c.overdue && <span className="chip Critical">{t("overdue")}</span>}
          {c.reopened_count > 0 && <span className="chip neutral">{t("reopenedTimes")}: {c.reopened_count}</span>}</div>
        {toast && <div className="success" role="status">✓ {toast}</div>}
        {c.escalation && <div className="esc"><b>↑ {t("escalatedTo")} {c.escalation.to}</b> · {c.escalation.reason}</div>}
        {c.possible_duplicate_of && <DupFlag c={c} onDone={done} />}

        <NextStep c={c} onDone={done} />

        <section className="stack" style={{ gap: 8 }}>
          <div className="section-title">{t("details")}</div>
          <div className="kv"><span>{t("location")}</span>
            <a href={`https://www.google.com/maps?q=${c.latitude},${c.longitude}`} target="_blank" rel="noreferrer">
              {c.location_label || `${c.latitude?.toFixed(5)}, ${c.longitude?.toFixed(5)}`} ↗</a></div>
          <div className="kv"><span>{t("citizenReports")}</span><b>{1 + (c.duplicate_count || 0)}</b></div>
          <div className="kv"><span>{t("ward")}</span><span>{c.ward}</span></div>
          <div className="kv"><span>{t("estCost")}</span><span>₹{c.estimate.cost.toLocaleString("en-IN")} <span className="muted">({t("typicalSize")} {c.estimate.area_m2} m²)</span></span></div>
          {c.links.length > 0 && <div className="kv"><span>{t("aiMatch")}</span><span>{c.links.map((l) => `${l.pothole_id} (${l.distance_m} m)`).join(", ")}</span></div>}
          {c.assignment && <div className="kv"><span>{t("contractor")}</span>
            <span>{c.assignment.contractor_name}{c.assignment.due_date ? ` · ${t("due")} ${c.assignment.due_date}` : ""}</span></div>}
        </section>

        <section className="stack" style={{ gap: 8 }}>
          <div className="section-title">{t("evidence")}</div>
          <div className="evidence">
            {c.evidence.map((e) => (
              <figure key={e.id}>
                {e.evidence_type === "video"
                  ? <video controls preload="metadata" src={mediaSrc(e.url)} />
                  : <a href={mediaSrc(e.url)} target="_blank" rel="noreferrer"><img alt={t("yourPhoto")} src={mediaSrc(e.url)} /></a>}
                <figcaption>{e.is_duplicate ? t("extraReport") : t("citizenPhoto")} · {fmtDate(e.uploaded_at)}</figcaption>
              </figure>
            ))}
            {c.repairs.map((r) => r.after_url && (
              <figure key={`r${r.id}`}>
                <a href={mediaSrc(r.after_url)} target="_blank" rel="noreferrer"><img alt={t("repairPhoto")} src={mediaSrc(r.after_url)} /></a>
                <figcaption>{t("repairPhoto")} · {r.staff_id} · {fmtDate(r.repair_date)}<br />{r.repair_description}</figcaption>
              </figure>
            ))}
          </div>
        </section>

        <section>
          <div className="section-title" style={{ marginBottom: 10 }}>{t("timeline")}</div>
          <div className="timeline">
            {c.history.filter((h) => h.old_status !== h.new_status || h.notes).slice().reverse().map((h) => (
              <div key={h.id} className="tl-item"><div className="tl-dot" />
                <div><div style={{ fontWeight: 600, fontSize: 14 }}>{t(`st.${h.new_status}`)}</div>
                  <div className="muted">{fmtDate(h.changed_at)} · {h.changed_by}</div>
                  {h.notes && <div style={{ fontSize: 13 }}>{h.notes}</div>}</div></div>
            ))}
          </div>
        </section>
      </>)}
    </aside>
  );
}

// Shows only the steps that are possible for this complaint and this user (decided by the server).
function NextStep({ c, onDone }) {
  const { t } = useLang();
  const { user } = useAuth();
  const isContractor = user.role === "contractor";
  const a = new Set(c.actions || []);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  const [open, setOpen] = useState(null); // which form is expanded: reject | reopen | duplicate | reassign
  const run = async (fn, msg) => {
    setErr(""); setBusy(true);
    try { onDone(await fn(), msg); setOpen(null); } catch (e) { setErr(e.message); } finally { setBusy(false); }
  };
  const action = (name, notes, msg) => run(() => api(`/api/complaints/${c.complaint_id}/action`, { method: "POST", body: { action: name, notes } }), msg);

  const hint = {
    Registered: t("hintNew"), "Under Review": t("hintNew"), Reopened: t("hintReopened"), Assigned: t("hintAssigned"),
    "In Repair": t("hintInRepair"), Resolved: t("hintResolved"), Closed: t("hintClosed"), Duplicate: t("hintDuplicate"),
  }[c.status];

  return (
    <section className="next-step stack">
      <div><div className="section-title">{t("nextStep")}</div><div className="muted">{hint}</div></div>
      {(a.has("assign") || (a.has("reassign") && open === "reassign")) && <AssignForm c={c} busy={busy} run={run} />}
      {a.has("repair") && (isContractor || open === "repair") && <RepairForm c={c} busy={busy} run={run} primary={isContractor} />}
      {a.has("verify") && (<>
        <RepairCompare c={c} />
        <button className="btn" disabled={busy} onClick={() => action("verify", "", t("doneVerify"))}>{t("verifyClose")}</button>
      </>)}
      <div className="row">
        {a.has("start") && <button className={isContractor ? "btn" : "btn secondary small"} disabled={busy} onClick={() => action("start", "", t("doneStart"))}>{t("startWork")}</button>}
        {a.has("repair") && !isContractor && open !== "repair" && <button className="btn secondary small" onClick={() => setOpen("repair")}>{t("recordRepair")}</button>}
        {a.has("review") && <button className="btn secondary small" disabled={busy} onClick={() => action("review", "", t("doneReview"))}>{t("markReview")}</button>}
        {a.has("reassign") && open !== "reassign" && <button className="btn secondary small" onClick={() => setOpen("reassign")}>{t("reassign")}</button>}
        {a.has("duplicate") && <button className="btn secondary small" onClick={() => setOpen(open === "duplicate" ? null : "duplicate")}>{t("markDuplicate")}</button>}
        {a.has("reject") && <button className="btn secondary small" style={{ color: "var(--crit)" }} onClick={() => setOpen(open === "reject" ? null : "reject")}>{t("rejectBtn")}</button>}
        {a.has("reopen") && <button className="btn secondary small" style={{ color: "var(--crit)" }} onClick={() => setOpen(open === "reopen" ? null : "reopen")}>{t("reopenBtn")}</button>}
        {a.has("restore") && <button className="btn secondary small" disabled={busy} onClick={() => action("restore", "", t("doneRestore"))}>{t("notDuplicate")}</button>}
      </div>
      {["reject", "reopen", "duplicate"].includes(open) && (
        <ReasonForm key={open} required={open !== "duplicate"} label={t(open === "duplicate" ? "duplicateOf" : "reason")}
          button={t(open === "reject" ? "rejectBtn" : open === "reopen" ? "reopenBtn" : "markDuplicate")}
          busy={busy} onCancel={() => setOpen(null)}
          onSubmit={(notes) => action(open, notes, t(open === "reject" ? "doneReject" : open === "reopen" ? "doneReopen" : "doneDuplicate"))} />
      )}
      {a.size === 0 && c.status !== "Closed" && <div className="muted">{t("nothingForYou")}</div>}
      {err && <div className="error" role="alert">{err}</div>}
    </section>
  );
}

function AssignForm({ c, busy, run }) {
  const { t } = useLang();
  const [contractors] = useData("/api/staff?role=contractor");
  const [who, setWho] = useState(c.assignment?.contractor_id ? String(c.assignment.contractor_id) : "");
  const [due, setDue] = useState("");
  const today = new Date().toISOString().slice(0, 10);
  const submit = (e) => {
    e.preventDefault();
    run(() => api(`/api/complaints/${c.complaint_id}/assign`, { method: "POST", body: { contractor_id: Number(who), due_date: due } }),
      t("doneAssign"));
  };
  return (
    <form className="stack" style={{ gap: 10 }} onSubmit={submit}>
      <div className="row" style={{ alignItems: "flex-end" }}>
        <div className="field" style={{ flex: 2, minWidth: 180 }}><label htmlFor="as-who">{t("contractor")}</label>
          <select id="as-who" className="input" value={who} onChange={(e) => setWho(e.target.value)} required>
            <option value="" disabled>{t("choose")}</option>
            {(contractors || []).filter((s) => s.active).map((s) => <option key={s.id} value={s.id}>{s.name} ({s.employee_id})</option>)}
          </select></div>
        <div className="field" style={{ flex: 1, minWidth: 150 }}><label htmlFor="as-due">{t("dueDate")}</label>
          <input id="as-due" className="input" type="date" min={today} value={due} onChange={(e) => setDue(e.target.value)} /></div>
      </div>
      <button className="btn" disabled={busy || !who}>{c.assignment ? t("reassign") : t("assign")}</button>
    </form>
  );
}

function RepairForm({ c, busy, run, primary }) {
  const { t } = useLang();
  const [file, setFile] = useState(null);
  const [desc, setDesc] = useState("");
  const submit = (e) => {
    e.preventDefault();
    const f = new FormData();
    f.append("after_photo", file);
    f.append("description", desc);
    run(() => api(`/api/complaints/${c.complaint_id}/repair`, { method: "POST", form: f }), t("doneRepair"));
  };
  return (
    <form className="stack" style={{ gap: 10 }} onSubmit={submit}>
      <div className="field"><label htmlFor="rp-photo">{t("afterPhoto")}</label>
        <input id="rp-photo" className="input" style={{ paddingTop: 10 }} type="file" accept="image/*" capture="environment"
          onChange={(e) => setFile(e.target.files?.[0] || null)} required /></div>
      <div className="field"><label htmlFor="rp-desc">{t("description")}</label>
        <input id="rp-desc" className="input" value={desc} onChange={(e) => setDesc(e.target.value)} placeholder={t("repairExample")} required /></div>
      <button className={`btn${primary ? "" : " secondary"}`} disabled={busy || !file || !desc.trim()}>{t("reportRepair")}</button>
    </form>
  );
}

function RepairCompare({ c }) {
  const { t } = useLang();
  const before = c.evidence.find((e) => e.evidence_type !== "video");
  const after = c.repairs.at(-1);
  if (!after?.after_url) return null;
  return (
    <div className="photo-pair">
      <div>{before ? <img className="photo" alt={t("before")} src={mediaSrc(before.url)} /> : <div className="photo" />}<div className="photo-cap">{t("before")}</div></div>
      <div><img className="photo" alt={t("after")} src={mediaSrc(after.after_url)} /><div className="photo-cap">{t("after")} · {after.repair_description}</div></div>
    </div>
  );
}

function ReasonForm({ label, button, required, busy, onSubmit, onCancel }) {
  const { t } = useLang();
  const [text, setText] = useState("");
  return (
    <form className="stack" style={{ gap: 10 }} onSubmit={(e) => { e.preventDefault(); onSubmit(text); }}>
      <div className="field"><label htmlFor="rs-text">{label}</label>
        <textarea id="rs-text" className="input" value={text} onChange={(e) => setText(e.target.value)} required={required} autoFocus /></div>
      <div className="row"><button className="btn small" disabled={busy || (required && !text.trim())}>{button}</button>
        <button type="button" className="btn secondary small" onClick={onCancel}>{t("cancel")}</button></div>
    </form>
  );
}


function DupFlag({ c, onDone }) {
  const { t } = useLang();
  const [, setParams] = useSearchParams();
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  const official = (c.actions || []).includes("duplicate") || (c.actions || []).includes("review");
  const run = async (fn, msg) => { setBusy(true); setErr(""); try { onDone(await fn(), msg); } catch (e) { setErr(e.message); } finally { setBusy(false); } };
  return (
    <div className="dup-warn" role="status">
      <div className="dup-title">⚠ {t("possibleDupOf")} {c.possible_duplicate_of}</div>
      <div>{c.possible_duplicate_reason}</div>
      <div className="row">
        <button className="btn secondary small" onClick={() => setParams({ id: c.possible_duplicate_of })}>{t("openOriginal")}</button>
        {official && (c.actions || []).includes("duplicate") && (
          <button className="btn small" disabled={busy} onClick={() => run(() => api(`/api/complaints/${c.complaint_id}/action`,
            { method: "POST", body: { action: "duplicate", notes: c.possible_duplicate_of } }), t("doneDuplicate"))}>
            {t("mergeInto")} {c.possible_duplicate_of}</button>)}
        {official && <button className="btn secondary small" disabled={busy} onClick={() => run(() =>
          api(`/api/complaints/${c.complaint_id}/not-duplicate`, { method: "POST" }), t("doneNotDup"))}>{t("notDupBtn")}</button>}
      </div>
      {err && <div className="error">{err}</div>}
    </div>
  );
}
