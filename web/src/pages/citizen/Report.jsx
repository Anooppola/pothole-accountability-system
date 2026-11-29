import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { api } from "../../api.js";
import MapPicker from "../../components/MapPicker.jsx";
import DuplicateCheck from "../../components/DuplicateCheck.jsx";
import Nearby from "../../components/Nearby.jsx";
import { Icon } from "../../components/ui.jsx";
import { useLang } from "../../i18n.jsx";
import { CitizenShell } from "./Home.jsx";
import { useGps } from "./useGps.js";

const num = (s) => (String(s).trim() === "" ? NaN : Number(s));

export default function Report() {
  const { t } = useLang();
  const nav = useNavigate();
  const gps = useGps();
  const [file, setFile] = useState(null);
  const [preview, setPreview] = useState("");
  const [severity, setSeverity] = useState("Moderate");
  const [label, setLabel] = useState("");
  const [lat, setLat] = useState("");
  const [lon, setLon] = useState("");
  const [source, setSource] = useState(""); // "gps" | "map" | "typed"
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);
  const [done, setDone] = useState(null);

  // Fill in the phone's GPS position when it arrives, unless the user already chose a spot.
  useEffect(() => {
    if (gps.pos && (source === "" || source === "gps")) {
      setLat(gps.pos.lat.toFixed(6)); setLon(gps.pos.lon.toFixed(6)); setSource("gps");
    }
  }, [gps.pos, source]);

  const la = num(lat), lo = num(lon);
  const latOk = Number.isFinite(la) && la >= -90 && la <= 90;
  const lonOk = Number.isFinite(lo) && lo >= -180 && lo <= 180;
  const haveLoc = latOk && lonOk;
  const typedBad = (lat !== "" && !latOk) || (lon !== "" && !lonOk);

  const pick = (e) => {
    const f = e.target.files?.[0];
    setFile(f || null);
    setPreview(f && f.type.startsWith("image/") ? URL.createObjectURL(f) : "");
  };
  const fromMap = (a, b) => { setLat(a.toFixed(6)); setLon(b.toFixed(6)); setSource("map"); };

  const submit = async (e) => {
    e.preventDefault(); setErr("");
    if (!file) { setErr(t("needFile")); return; }
    if (typedBad) { setErr(t("badCoords")); return; }
    setBusy(true);
    const form = new FormData();
    form.append("photo", file);
    if (haveLoc) { form.append("latitude", String(la)); form.append("longitude", String(lo)); }
    form.append("severity", severity);
    form.append("location_label", label);
    try { setDone(await api("/api/complaints", { method: "POST", form })); }
    catch (e2) { setErr(e2.message); } finally { setBusy(false); }
  };

  if (done) return (
    <CitizenShell>
      <Toast done={done} />
      <div className="narrow stack">
        {done.duplicate ? (
          <div className="dup-warn strong" role="alert">
            <div className="dup-title">⚠ {t("dupDetected")}</div>
            <div>{t("dupAddedTo")} <b>{done.complaint_id}</b>{done.duplicate_reason ? ` (${done.duplicate_reason})` : ""}.</div>
            <div>{t("duplicateMsg")}</div>
          </div>
        ) : <div className="success" role="status"><b>{t("submitted")}: {done.complaint_id}</b></div>}
        {done.possible_duplicate_of && (
          <div className="dup-warn" role="status">
            <div className="dup-title">⚠ {t("dupMaybe")}</div>
            <div>{t("dupPossibleText")} <b>{done.possible_duplicate_of}</b> ({done.possible_reason}). {t("dupStaffCheck")}</div>
          </div>
        )}
        <button className="btn" onClick={() => nav(`/c/complaint/${done.complaint_id}`)}>{t("timeline")}</button>
        <button className="btn secondary" onClick={() => nav("/c")}>{t("home")}</button>
      </div>
    </CitizenShell>
  );

  const gpsText = gps.pos
    ? `${t("gpsOn")} (±${Math.round(gps.pos.acc)} m)`
    : gps.error === "denied" ? t("gpsDenied") : gps.error ? t("gpsOff") : t("gpsWait");

  return (
    <CitizenShell>
      <button className="btn secondary small" style={{ alignSelf: "flex-start" }} onClick={() => nav(-1)}><Icon.back width="16" height="16" />{t("back")}</button>
      <h1 style={{ fontSize: 22 }}>{t("reportPothole")}</h1>
      <form className="stack narrow" onSubmit={submit} noValidate>
        <div className="field">
          <label htmlFor="photo">{t("photo")}</label>
          <input id="photo" className="input" style={{ paddingTop: 10 }} type="file" accept="image/*,video/*" capture="environment" onChange={pick} />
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

        <fieldset className="card stack" style={{ margin: 0 }}>
          <legend style={{ fontSize: 13, fontWeight: 600, color: "var(--text-2)", padding: "0 4px" }}>{t("location")}</legend>
          <div className="spread">
            <div className="row" style={{ gap: 8, fontSize: 13, color: "var(--text-2)" }}>
              <Icon.pin width="16" height="16" style={{ color: gps.pos ? "#15803D" : "#B54708" }} />{gpsText}
            </div>
            {!gps.pos && <button type="button" className="btn secondary small" onClick={gps.retry}>{t("retryGps")}</button>}
          </div>
          {gps.error === "denied" && <div className="muted">{t("gpsHelp")}</div>}
          <div className="muted">{t("tapMap")}</div>
          <MapPicker value={haveLoc ? { lat: la, lon: lo } : null} onPick={fromMap} label={t("tapMap")} />
          <div className="row" style={{ flexWrap: "nowrap" }}>
            <div className="field" style={{ flex: 1 }}>
              <label htmlFor="lat">{t("latitude")}</label>
              <input id="lat" className="input" inputMode="decimal" placeholder="e.g. 12.9716" value={lat}
                aria-invalid={lat !== "" && !latOk} onChange={(e) => { setLat(e.target.value); setSource("typed"); }} />
            </div>
            <div className="field" style={{ flex: 1 }}>
              <label htmlFor="lon">{t("longitude")}</label>
              <input id="lon" className="input" inputMode="decimal" placeholder="e.g. 77.5946" value={lon}
                aria-invalid={lon !== "" && !lonOk} onChange={(e) => { setLon(e.target.value); setSource("typed"); }} />
            </div>
          </div>
          {haveLoc ? <div className="success" style={{ fontSize: 13 }}>{t("locSet")}: {la.toFixed(5)}, {lo.toFixed(5)}</div>
            : <div className="muted">{t("locFromFile")}</div>}
        </fieldset>

        <DuplicateCheck file={file} lat={haveLoc ? la : NaN} lon={haveLoc ? lo : NaN} />
        {haveLoc && <Nearby lat={la} lon={lo} radius={100} title={t("alreadyReported")} compact />}
        <div className="field">
          <label htmlFor="label">{t("locationLabel")}</label>
          <input id="label" className="input" value={label} onChange={(e) => setLabel(e.target.value)} />
        </div>
        {err && <div className="error" role="alert">{err}</div>}
        <button className="btn block" disabled={busy}>{busy ? t("submitting") : t("submit")}</button>
      </form>
    </CitizenShell>
  );
}


function Toast({ done }) {
  const { t } = useLang();
  const [show, setShow] = useState(true);
  useEffect(() => { const h = setTimeout(() => setShow(false), 7000); return () => clearTimeout(h); }, []);
  if (!show) return null;
  const warn = done.duplicate || done.possible_duplicate_of;
  return (
    <div className={`toast${warn ? " warn" : ""}`} role="status" aria-live="polite">
      <span>{done.duplicate ? `⚠ ${t("dupDetected")} – ${t("dupAddedTo")} ${done.complaint_id}`
        : done.possible_duplicate_of ? `⚠ ${t("submitted")}: ${done.complaint_id} – ${t("dupMaybe")} (${done.possible_duplicate_of})`
        : `✓ ${t("submitted")}: ${done.complaint_id}`}</span>
      <button onClick={() => setShow(false)} aria-label={t("close")}>×</button>
    </div>
  );
}
