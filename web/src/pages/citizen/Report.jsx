import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { api } from "../../api.js";
import { Icon } from "../../components/ui.jsx";
import { useLang } from "../../i18n.jsx";
import { CitizenShell } from "./Home.jsx";
import { useGps } from "./useGps.js";

export default function Report() {
  const { t } = useLang();
  const nav = useNavigate();
  const gps = useGps();
  const [file, setFile] = useState(null);
  const [preview, setPreview] = useState("");
  const [severity, setSeverity] = useState("Moderate");
  const [label, setLabel] = useState("");
  const [manual, setManual] = useState({ lat: "", lon: "" });
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);
  const [done, setDone] = useState(null);

  const lat = gps.pos?.lat ?? parseFloat(manual.lat);
  const lon = gps.pos?.lon ?? parseFloat(manual.lon);
  const haveLoc = Number.isFinite(lat) && Number.isFinite(lon);

  const pick = (e) => {
    const f = e.target.files?.[0];
    setFile(f || null);
    setPreview(f && f.type.startsWith("image/") ? URL.createObjectURL(f) : "");
  };

  const submit = async (e) => {
    e.preventDefault(); setErr("");
    if (!file || !haveLoc) return;
    setBusy(true);
    const form = new FormData();
    form.append("photo", file);
    form.append("latitude", String(lat));
    form.append("longitude", String(lon));
    form.append("severity", severity);
    form.append("location_label", label);
    try { setDone(await api("/api/complaints", { method: "POST", form })); }
    catch (e2) { setErr(e2.message); } finally { setBusy(false); }
  };

  if (done) return (
    <CitizenShell>
      <div className="success" role="status"><b>{t("submitted")}: {done.complaint_id}</b></div>
      {done.duplicate && <div className="notice">{t("duplicateMsg")}</div>}
      <button className="btn" onClick={() => nav(`/c/complaint/${done.complaint_id}`)}>{t("timeline")}</button>
      <button className="btn secondary" onClick={() => nav("/c")}>{t("home")}</button>
    </CitizenShell>
  );

  return (
    <CitizenShell>
      <button className="btn secondary small" style={{ alignSelf: "flex-start" }} onClick={() => nav(-1)}><Icon.back width="16" height="16" />{t("back")}</button>
      <h1 style={{ fontSize: 22 }}>{t("reportPothole")}</h1>
      <form className="stack narrow" onSubmit={submit}>
        <div className="field">
          <label htmlFor="photo">{t("photo")}</label>
          <input id="photo" className="input" style={{ paddingTop: 10 }} type="file" accept="image/*,video/*" capture="environment" onChange={pick} required />
          {preview && <img src={preview} alt="" className="photo" />}
        </div>
        <div className="field">
          <span style={{ fontSize: 13, fontWeight: 600, color: "var(--text-2)" }}>{t("severity")}</span>
          <div className="tabs" style={{ gridTemplateColumns: "repeat(3, 1fr)" }} role="radiogroup" aria-label={t("severity")}>
            {["Minor", "Moderate", "Critical"].map((s) => (
              <button type="button" key={s} role="radio" aria-checked={severity === s} aria-selected={severity === s} onClick={() => setSeverity(s)}>{t(s)}</button>
            ))}
          </div>
        </div>
        <div className="gps">
          <Icon.pin width="16" height="16" style={{ color: gps.pos ? "#15803D" : "#B54708" }} />
          {gps.pos ? `${t("gpsOn")} · ${gps.pos.lat.toFixed(5)}, ${gps.pos.lon.toFixed(5)} (±${Math.round(gps.pos.acc)} m)` : gps.error ? t("gpsOff") : t("gpsWait")}
        </div>
        {!gps.pos && gps.error && (
          <div className="row" style={{ flexWrap: "nowrap" }}>
            <input className="input" aria-label="Latitude" placeholder="Latitude 12.97" value={manual.lat} onChange={(e) => setManual({ ...manual, lat: e.target.value })} />
            <input className="input" aria-label="Longitude" placeholder="Longitude 77.59" value={manual.lon} onChange={(e) => setManual({ ...manual, lon: e.target.value })} />
          </div>
        )}
        <div className="field">
          <label htmlFor="label">{t("locationLabel")}</label>
          <input id="label" className="input" value={label} onChange={(e) => setLabel(e.target.value)} />
        </div>
        {err && <div className="error" role="alert">{err}</div>}
        <button className="btn block" disabled={busy || !file || !haveLoc}>{busy ? t("submitting") : t("submit")}</button>
      </form>
    </CitizenShell>
  );
}
