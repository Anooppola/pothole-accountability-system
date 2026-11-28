import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { api } from "../api.js";
import { useLang } from "../i18n.jsx";
import { Sev } from "./ui.jsx";

// Open reports near a location, with a "Me too" button instead of filing a duplicate.
export default function Nearby({ lat, lon, radius = 300, title, compact = false }) {
  const { t } = useLang();
  const nav = useNavigate();
  const [items, setItems] = useState(null);
  const [msg, setMsg] = useState("");
  const [busy, setBusy] = useState(null);

  useEffect(() => {
    if (!Number.isFinite(lat) || !Number.isFinite(lon)) { setItems(null); return undefined; }
    const h = setTimeout(() => api(`/api/nearby?lat=${lat}&lon=${lon}&radius_m=${radius}`).then(setItems).catch(() => setItems([])), 300);
    return () => clearTimeout(h);
  }, [lat, lon, radius]);

  const metoo = async (id) => {
    setBusy(id); setMsg("");
    try { await api(`/api/complaints/${id}/metoo`, { method: "POST" }); nav(`/c/complaint/${id}`); }
    catch (e) { setMsg(e.message); } finally { setBusy(null); }
  };

  const complaints = (items || []).filter((i) => i.kind === "complaint");
  const ai = (items || []).filter((i) => i.kind === "ai");
  if (!items || (compact && items.length === 0)) return null;
  return (
    <div className="card stack" style={{ gap: 10 }}>
      <div><div className="section-title">{title || t("nearbyTitle")}</div><div className="muted">{t("nearbySub")}</div></div>
      {items.length === 0 && <div className="muted">{t("nothingNearby")}</div>}
      {complaints.map((c) => (
        <div key={c.id} className="spread" style={{ borderTop: "1px solid #F1F5F9", paddingTop: 10 }}>
          <div style={{ minWidth: 0 }}>
            <div className="row" style={{ gap: 8 }}><b style={{ fontSize: 14 }}>{c.id}</b><Sev level={c.severity} /></div>
            <div className="muted">{c.distance_m} m · {t(`st.${c.status}`)} · {c.reports} {t("peopleReported")}</div>
          </div>
          {c.following
            ? <span className="chip ok">{t("following")}</span>
            : <button className="btn small" disabled={busy === c.id} onClick={() => metoo(c.id)}>{t("meToo")}</button>}
        </div>
      ))}
      {ai.length > 0 && <div className="muted">{ai.length} {t("aiNearby")}</div>}
      {msg && <div className="error">{msg}</div>}
    </div>
  );
}
