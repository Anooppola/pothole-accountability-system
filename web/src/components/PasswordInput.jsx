import { useState } from "react";
import { useLang } from "../i18n.jsx";

const eye = { width: 20, height: 20, viewBox: "0 0 24 24", fill: "none", stroke: "currentColor", strokeWidth: 2,
  strokeLinecap: "round", strokeLinejoin: "round", "aria-hidden": true };

// Password box with an eye button to show / hide what was typed.
export default function PasswordInput({ id, value, onChange, autoComplete = "current-password", required }) {
  const { t } = useLang();
  const [show, setShow] = useState(false);
  return (
    <div className="pw-wrap">
      <input id={id} className="input" type={show ? "text" : "password"} autoComplete={autoComplete}
        value={value} onChange={onChange} required={required} spellCheck={false} autoCapitalize="none" />
      <button type="button" className="pw-eye" onClick={() => setShow(!show)}
        aria-label={show ? t("hidePassword") : t("showPassword")} aria-pressed={show} aria-controls={id}>
        {show
          ? <svg {...eye}><path d="M17.94 17.94A10.07 10.07 0 0 1 12 20c-7 0-11-8-11-8a18.45 18.45 0 0 1 5.06-5.94" /><path d="M9.9 4.24A9.12 9.12 0 0 1 12 4c7 0 11 8 11 8a18.5 18.5 0 0 1-2.16 3.19" /><path d="M14.12 14.12a3 3 0 1 1-4.24-4.24" /><path d="M1 1l22 22" /></svg>
          : <svg {...eye}><path d="M1 12s4-8 11-8 11 8 11 8-4 8-11 8-11-8-11-8z" /><circle cx="12" cy="12" r="3" /></svg>}
      </button>
    </div>
  );
}
