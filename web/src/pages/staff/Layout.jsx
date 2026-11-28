import { NavLink, Outlet } from "react-router-dom";
import { useAuth } from "../../api.js";
import Bell from "../../components/Bell.jsx";
import { LangToggle, Logo } from "../../components/ui.jsx";
import { useLang } from "../../i18n.jsx";

const ROLE = { engineer: "Ward Engineer", senior: "Senior Officer", admin: "Admin", contractor: "Contractor" };

export default function StaffLayout() {
  const { t } = useLang();
  const { user, logout } = useAuth();
  const official = user.role !== "contractor";
  const link = ({ isActive }) => (isActive ? "active" : "");
  return (
    <div className="staff">
      <aside className="side">
        <Logo sub={t("staff")} />
        <nav aria-label="Staff">
          {official && <NavLink to="/s" end className={link}>{t("dashboard")}</NavLink>}
          {official && <NavLink to="/s/videos" className={link}>{t("videos")}</NavLink>}
          {official && <NavLink to="/s/review" className={link}>{t("aiDetections")}</NavLink>}
          <NavLink to="/s/complaints" className={link}>{official ? t("complaints") : t("jobs")}</NavLink>
          {official && <NavLink to="/s/reinspect" className={link}>{t("reinspection")}</NavLink>}
          {official && <NavLink to="/s/analytics" className={link}>{t("analytics")}</NavLink>}
          <a href="/public" target="_blank" rel="noreferrer">{t("publicPage")} ↗</a>
        </nav>
        <div className="who">
          <div>{t("signedInAs")}<br /><b>{user.name} · {ROLE[user.role]}</b></div>
          <div className="row"><LangToggle onDark /><Bell /><button className="btn secondary small" onClick={logout}>{t("signOut")}</button></div>
        </div>
      </aside>
      <main className="main"><Outlet /></main>
    </div>
  );
}
