import { useLang } from "../i18n.jsx";

const svg = { fill: "none", stroke: "currentColor", strokeWidth: 2, strokeLinecap: "round", strokeLinejoin: "round", "aria-hidden": true };

export const Icon = {
  pin: (p) => (<svg width="20" height="20" viewBox="0 0 24 24" {...svg} {...p}><path d="M12 21s-7-6.2-7-11.5A7 7 0 0 1 19 9.5C19 14.8 12 21 12 21z" /><circle cx="12" cy="9.5" r="2.5" /></svg>),
  camera: (p) => (<svg width="26" height="26" viewBox="0 0 24 24" {...svg} {...p}><path d="M14.5 4h-5L7 7H4a2 2 0 0 0-2 2v9a2 2 0 0 0 2 2h16a2 2 0 0 0 2-2V9a2 2 0 0 0-2-2h-3z" /><circle cx="12" cy="13" r="3" /></svg>),
  home: (p) => (<svg width="20" height="20" viewBox="0 0 24 24" {...svg} {...p}><path d="M3 10l9-7 9 7v10a1 1 0 0 1-1 1h-5v-6h-6v6H4a1 1 0 0 1-1-1z" /></svg>),
  list: (p) => (<svg width="20" height="20" viewBox="0 0 24 24" {...svg} {...p}><path d="M8 6h13M8 12h13M8 18h13M3 6h.01M3 12h.01M3 18h.01" /></svg>),
  out: (p) => (<svg width="20" height="20" viewBox="0 0 24 24" {...svg} {...p}><path d="M9 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h4M16 17l5-5-5-5M21 12H9" /></svg>),
  back: (p) => (<svg width="20" height="20" viewBox="0 0 24 24" {...svg} {...p}><path d="M15 18l-6-6 6-6" /></svg>),
};

export function Logo({ dark = false, sub }) {
  return (
    <div className="logo">
      <div className="logo-mark" style={dark ? { background: "#1E3A8A", color: "#fff" } : { color: "#1E3A8A" }}><Icon.pin width="22" height="22" /></div>
      <div>RoadWatch{sub && <small>{sub}</small>}</div>
    </div>
  );
}

export function LangToggle({ onDark = false }) {
  const { lang, setLang } = useLang();
  return (
    <div className={`lang${onDark ? " on-dark" : ""}`} role="group" aria-label="Language">
      <button type="button" aria-pressed={lang === "en"} onClick={() => setLang("en")}>EN</button>
      <button type="button" aria-pressed={lang === "kn"} onClick={() => setLang("kn")} lang="kn">ಕನ್ನಡ</button>
    </div>
  );
}

export function Sev({ level }) {
  const { t } = useLang();
  if (!level) return null;
  return <span className={`chip ${level}`}>{t(level)}</span>;
}

export function Prio({ priority }) {
  if (!priority) return null;
  return <span className={`chip ${priority.slice(0, 2)}`}>{priority}</span>;
}

export function RepairChip({ status }) {
  const { t } = useLang();
  if (!status) return null;
  const cls = status === "Repaired" ? "ok" : status === "Not inspected" ? "neutral" : "Critical";
  return <span className={`chip ${cls}`}>{t(status)}</span>;
}

export function Progress({ step }) {
  const { t } = useLang();
  return (
    <div className="progress" aria-label={`${t(`step.${step}`)}`}>
      {[1, 2, 3, 4].map((i) => (
        <div key={i} className={i <= step ? "on" : ""}><div className="bar" /><div className="lbl">{t(`step.${i}`)}</div></div>
      ))}
    </div>
  );
}

export const fmtDate = (iso) => (iso ? new Date(iso).toLocaleString(undefined, { day: "2-digit", month: "short", hour: "2-digit", minute: "2-digit" }) : "");
