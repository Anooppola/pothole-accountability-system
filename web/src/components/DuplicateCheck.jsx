import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { api } from "../api.js";
import { useLang } from "../i18n.jsx";

// Checks the chosen photo + location against open complaints BEFORE the citizen submits.
export default function DuplicateCheck({ file, lat, lon, onResult }) {
  const { t } = useLang();
  const nav = useNavigate();
  const [matches, setMatches] = useState(null);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");

  useEffect(() => {
    if (!file) { setMatches(null); onResult?.(null); return undefined; }
    let cancelled = false;
    const h = setTimeout(async () => {
      const form = new FormData();
      form.append("photo", file);
      if (Number.isFinite(lat) && Number.isFinite(lon)) { form.append("latitude", String(lat)); form.append("longitude", String(lon)); }
      try {
        const m = await api("/api/complaints/check", { method: "POST", form });
        if (!cancelled) { setMatches(m); onResult?.(m[0] || null); }
      } catch { if (!cancelled) setMatches(null); }
    }, 400);
    return () => { cancelled = true; clearTimeout(h); };
  }, [file, lat, lon]); // eslint-disable-line react-hooks/exhaustive-deps

  if (!matches || matches.length === 0) return null;
  const top = matches[0];
  const strong = top.level === "duplicate";
  const metoo = async () => {
    setBusy(true); setErr("");
    try { await api(`/api/complaints/${top.complaint_id}/metoo`, { method: "POST" }); nav(`/c/complaint/${top.complaint_id}`); }
    catch (e) { setErr(e.message); } finally { setBusy(false); }
  };
  return (
    <div className={`dup-warn ${strong ? "strong" : ""}`} role="alert">
      <div className="dup-title">⚠ {strong ? t("dupAlready") : t("dupMaybe")}</div>
      <div><b>{top.complaint_id}</b> · {t(`st.${top.status}`)} · {top.reason}</div>
      <div className="muted" style={{ color: "inherit", opacity: 0.85 }}>{strong ? t("dupWillMerge") : t("dupWillFlag")}</div>
      <div className="row">
        {top.following
          ? <button type="button" className="btn small" onClick={() => nav(`/c/complaint/${top.complaint_id}`)}>{t("openMine")}</button>
          : <button type="button" className="btn small" disabled={busy} onClick={metoo}>{t("meTooInstead")}</button>}
      </div>
      {err && <div className="error">{err}</div>}
    </div>
  );
}
