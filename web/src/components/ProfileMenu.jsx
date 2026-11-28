import { useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { useAuth } from "../api.js";
import { useLang } from "../i18n.jsx";
import { Icon } from "./ui.jsx";

export const initials = (name = "") =>
  name.trim().split(/\s+/).filter(Boolean).slice(0, 2).map((w) => w[0].toUpperCase()).join("") || "?";

export const maskPhone = (p) => (p ? `+91 ${p.slice(0, 5)} ${p.slice(5)}` : "");

// Round avatar in the top-right corner; opens a small account menu.
export default function ProfileMenu({ profilePath = "/c/profile" }) {
  const { t } = useLang();
  const { user, logout } = useAuth();
  const [open, setOpen] = useState(false);
  const ref = useRef(null);

  useEffect(() => {
    if (!open) return undefined;
    const onDown = (e) => { if (ref.current && !ref.current.contains(e.target)) setOpen(false); };
    const onKey = (e) => { if (e.key === "Escape") setOpen(false); };
    document.addEventListener("mousedown", onDown);
    document.addEventListener("keydown", onKey);
    return () => { document.removeEventListener("mousedown", onDown); document.removeEventListener("keydown", onKey); };
  }, [open]);

  if (!user) return null;
  return (
    <div className="menu-wrap" ref={ref}>
      <button className="avatar" aria-label={t("account")} aria-haspopup="menu" aria-expanded={open} onClick={() => setOpen(!open)}>
        {initials(user.name)}
      </button>
      {open && (
        <div className="menu" role="menu">
          <div className="menu-head">
            <span className="avatar" aria-hidden="true" style={{ cursor: "default" }}>{initials(user.name)}</span>
            <div style={{ minWidth: 0 }}>
              <div className="n">{user.name}</div>
              <div className="muted">{user.phone ? maskPhone(user.phone) : user.employee_id}</div>
            </div>
          </div>
          <Link role="menuitem" to={profilePath} onClick={() => setOpen(false)}>
            <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><circle cx="12" cy="8" r="4" /><path d="M4 21a8 8 0 0 1 16 0" /></svg>
            {t("myProfile")}
          </Link>
          <button role="menuitem" className="item danger" onClick={logout}><Icon.out width="18" height="18" />{t("signOut")}</button>
        </div>
      )}
    </div>
  );
}
