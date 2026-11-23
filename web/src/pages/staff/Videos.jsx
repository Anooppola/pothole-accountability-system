import { useState } from "react";
import { api, useData } from "../../api.js";
import { fmtDate } from "../../components/ui.jsx";
import { useLang } from "../../i18n.jsx";

export default function Videos() {
  const { t } = useLang();
  const [list, err, reload] = useData("/api/videos");
  const [video, setVideo] = useState(null);
  const [gps, setGps] = useState(null);
  const [offset, setOffset] = useState("0");
  const [msg, setMsg] = useState("");
  const [busy, setBusy] = useState(false);

  const submit = async (e) => {
    e.preventDefault(); setMsg(""); setBusy(true);
    const form = new FormData();
    form.append("video", video);
    if (gps) form.append("gps", gps);
    form.append("gps_offset_s", offset || "0");
    try { await api("/api/videos", { method: "POST", form }); setMsg(t("queued")); e.target.reset(); setVideo(null); setGps(null); setTimeout(reload, 1500); }
    catch (e2) { setMsg(e2.message); } finally { setBusy(false); }
  };

  return (<>
    <h1 style={{ fontSize: 22 }}>{t("videos")}</h1>
    <form className="card stack" onSubmit={submit} style={{ maxWidth: 640 }}>
      <b>{t("uploadVideo")}</b>
      <div className="field"><label htmlFor="v">{t("videoFile")}</label>
        <input id="v" className="input" style={{ paddingTop: 10 }} type="file" accept="video/*" onChange={(e) => setVideo(e.target.files?.[0] || null)} required /></div>
      <div className="row" style={{ alignItems: "flex-end" }}>
        <div className="field" style={{ flex: 3, minWidth: 220 }}><label htmlFor="g">{t("gpsFile")}</label>
          <input id="g" className="input" style={{ paddingTop: 10 }} type="file" accept=".gpx,.csv" onChange={(e) => setGps(e.target.files?.[0] || null)} /></div>
        <div className="field" style={{ flex: 1, minWidth: 120 }}><label htmlFor="o">{t("gpsOffset")}</label>
          <input id="o" className="input" type="number" step="0.1" value={offset} onChange={(e) => setOffset(e.target.value)} /></div>
      </div>
      {msg && <div className="notice" role="status">{msg}</div>}
      <button className="btn" disabled={busy || !video}>{busy ? t("uploading") : t("upload")}</button>
    </form>

    <div className="card">
      <div className="spread" style={{ marginBottom: 8 }}><b>{t("videos")}</b><button className="btn secondary small" onClick={reload}>{t("refresh")}</button></div>
      {err && <div className="error">{err}</div>}
      <div className="table-wrap"><table>
        <thead><tr><th>#</th><th>File</th><th>{t("status")}</th><th>{t("potholes")}</th><th>{t("duration")}</th><th>GPS</th><th>{t("uploaded")}</th></tr></thead>
        <tbody>
          {list?.map((v) => (
            <tr key={v.id}><td>{v.id}</td><td>{v.filename}</td>
              <td><span className={`chip ${v.status === "done" ? "ok" : v.status === "failed" ? "Critical" : "neutral"}`}>{v.status}</span>
                {v.error && <div className="muted">{v.error}</div>}</td>
              <td>{v.pothole_count}</td><td>{v.duration_s ? `${v.duration_s}s` : ""}</td><td>{v.gps_source || "—"}</td><td>{fmtDate(v.uploaded_at)}</td></tr>
          ))}
          {list?.length === 0 && <tr><td colSpan="7" className="muted">{t("nothing")}</td></tr>}
        </tbody>
      </table></div>
    </div>
  </>);
}
