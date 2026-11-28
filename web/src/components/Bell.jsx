import { useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { api, useAuth } from "../api.js";
import { useLang } from "../i18n.jsx";
import { fmtDate } from "./ui.jsx";

// Notification bell with unread count; checks for new alerts every 30 s.
export default function Bell() {
  const { t } = useLang();
  const { user } = useAuth();
  const [data, setData] = useState({ unread: 0, items: [] });
  const [open, setOpen] = useState(false);
  const ref = useRef(null);
  const load = () => api("/api/me/notifications").then(setData).catch(() => {});

  useEffect(() => { load(); const h = setInterval(load, 30000); return () => clearInterval(h); }, []);
  useEffect(() => {
    if (!open) return undefined;
    const onDown = (e) => { if (ref.current && !ref.current.contains(e.target)) setOpen(false); };
    const onKey = (e) => { if (e.key === "Escape") setOpen(false); };
    document.addEventListener("mousedown", onDown);
    document.addEventListener("keydown", onKey);
    return () => { document.removeEventListener("mousedown", onDown); document.removeEventListener("keydown", onKey); };
  }, [open]);

  const toggle = async () => {
    const next = !open;
    setOpen(next);
    if (next && data.unread) { await api("/api/me/notifications/read", { method: "POST" }).catch(() => {}); }
    if (!next) load();
  };
  const linkFor = (cid) => (user.role === "citizen" ? `/c/complaint/${cid}` : `/s/complaints?id=${cid}`);

  return (
    <div className="menu-wrap" ref={ref}>
      <button className="bell" aria-label={`${t("notifications")}${data.unread ? ` (${data.unread} ${t("unread")})` : ""}`}
        aria-haspopup="true" aria-expanded={open} onClick={toggle}>
        <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
          <path d="M6 8a6 6 0 0 1 12 0c0 7 3 9 3 9H3s3-2 3-9" /><path d="M10.3 21a1.94 1.94 0 0 0 3.4 0" /></svg>
        {data.unread > 0 && <span className="badge">{data.unread > 9 ? "9+" : data.unread}</span>}
      </button>
      {open && (
        <div className="menu" style={{ width: 340, maxHeight: 420, overflowY: "auto" }}>
          <div style={{ fontWeight: 700, padding: "6px 10px" }}>{t("notifications")}</div>
          {data.items.length === 0 && <div className="muted" style={{ padding: 10 }}>{t("noNotifications")}</div>}
          {data.items.map((n) => (
            <Link key={n.id} to={n.complaint_id ? linkFor(n.complaint_id) : "#"} onClick={() => setOpen(false)}
              className={`notif-item${n.read_at ? "" : " unread"}`} style={{ display: "block", height: "auto", color: "inherit", textDecoration: "none" }}>
              <div>{n.message}</div>
              <div className="muted" style={{ fontSize: 11, marginTop: 4 }}>{fmtDate(n.created_at)}{n.telegram === "sent" ? " · Telegram ✓" : ""}</div>
            </Link>
          ))}
        </div>
      )}
    </div>
  );
}
