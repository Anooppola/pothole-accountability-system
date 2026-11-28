import { Link, NavLink } from "react-router-dom";
import { useAuth, useData } from "../../api.js";
import Bell from "../../components/Bell.jsx";
import Nearby from "../../components/Nearby.jsx";
import ProfileMenu from "../../components/ProfileMenu.jsx";
import { Icon, LangToggle, Progress, Sev } from "../../components/ui.jsx";
import { useLang } from "../../i18n.jsx";
import { useGps } from "./useGps.js";

export function CitizenShell({ children }) {
  const { t } = useLang();
  const { user } = useAuth();
  return (
    <div className="mobile">
      <div className="topbar">
        <div><div className="muted">{t("hello")}</div><div style={{ fontSize: 20, fontWeight: 700 }}>{user?.name}</div></div>
        <div className="top-actions"><LangToggle /><Bell /><ProfileMenu /></div>
      </div>
      <div className="mobile-body">{children}</div>
      <nav className="bottom-nav" aria-label="Main">
        <NavLink to="/c" end className={({ isActive }) => (isActive ? "active" : "")}><Icon.home />{t("home")}</NavLink>
        <NavLink to="/c/report" className={({ isActive }) => (isActive ? "active" : "")}><Icon.camera width="20" height="20" />{t("report")}</NavLink>
        <NavLink to="/c/profile" className={({ isActive }) => (isActive ? "active" : "")}>
          <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><circle cx="12" cy="8" r="4" /><path d="M4 21a8 8 0 0 1 16 0" /></svg>
          {t("profile")}</NavLink>
      </nav>
    </div>
  );
}

export default function CitizenHome() {
  const { t } = useLang();
  const gps = useGps();
  const [list, err] = useData("/api/my/complaints");
  return (
    <CitizenShell>
      <Link to="/c/report" className="report-cta">
        <div className="ico"><Icon.camera /></div>
        <div><div style={{ fontSize: 17, fontWeight: 700 }}>{t("reportPothole")}</div>
          <div style={{ fontSize: 13, color: "#C7D2FE" }}>{t("reportSub")}</div></div>
      </Link>
      <div className="gps">
        <Icon.pin width="16" height="16" style={{ color: gps.pos ? "#15803D" : "#B54708" }} />
        {gps.pos ? `${t("gpsOn")} · ${gps.pos.lat.toFixed(5)}, ${gps.pos.lon.toFixed(5)}` : gps.error ? t("gpsOff") : t("gpsWait")}
      </div>
      {gps.pos && <Nearby lat={gps.pos.lat} lon={gps.pos.lon} radius={500} compact />}
      <div style={{ fontSize: 16, fontWeight: 700 }}>{t("myComplaints")}</div>
      {err && <div className="error">{err}</div>}
      {list && list.length === 0 && <div className="card muted">{t("noComplaints")}</div>}
      <div className="cards-grid">
      {list?.map((c) => (
        <Link key={c.complaint_id} to={`/c/complaint/${c.complaint_id}`} className="card complaint-card">
          <div className="spread"><span className="muted" style={{ fontWeight: 600 }}>{c.complaint_id}</span><Sev level={c.severity} /></div>
          <div style={{ fontSize: 15, fontWeight: 600 }}>{c.location_label || `${c.latitude?.toFixed(5)}, ${c.longitude?.toFixed(5)}`}</div>
          {c.status === "Resolved" && <div className="notice" style={{ fontSize: 13 }}>{t("isFixed")}</div>}
          <Progress step={c.step} />
        </Link>
      ))}
      </div>
    </CitizenShell>
  );
}
