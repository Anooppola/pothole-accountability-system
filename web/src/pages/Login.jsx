import { useState } from "react";
import { api, useAuth } from "../api.js";
import PasswordInput from "../components/PasswordInput.jsx";
import { LangToggle, Logo } from "../components/ui.jsx";
import { useLang } from "../i18n.jsx";

export default function Login() {
  const { t } = useLang();
  const [tab, setTab] = useState("citizen");
  return (
    <div className="login">
      <div className="login-hero">
        <div className="spread"><Logo /><LangToggle onDark /></div>
        <div className="title">{t("tagline1")}<br />{t("tagline2")}</div>
        <div className="sub">{t("portal")}</div>
      </div>
      <div className="login-card">
        <div className="tabs" role="tablist" aria-label="Sign in as">
          <button role="tab" aria-selected={tab === "citizen"} onClick={() => setTab("citizen")}>{t("citizen")}</button>
          <button role="tab" aria-selected={tab === "staff"} onClick={() => setTab("staff")}>{t("staff")}</button>
        </div>
        {tab === "citizen" ? <CitizenLogin /> : <StaffLogin />}
      </div>
      <div className="foot"><a href="/public">{t("viewPublic")} →</a><br />{t("university")}</div>
    </div>
  );
}

function CitizenLogin() {
  const { t } = useLang();
  const { login } = useAuth();
  const [phone, setPhone] = useState("");
  const [name, setName] = useState("");
  const [otp, setOtp] = useState("");
  const [sent, setSent] = useState(false);
  const [demo, setDemo] = useState(null);
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);

  const request = async (e) => {
    e.preventDefault(); setErr(""); setBusy(true);
    try { const r = await api("/api/auth/otp/request", { method: "POST", body: { phone } }); setSent(true); setDemo(r.demo_otp); }
    catch (e2) { setErr(e2.message); } finally { setBusy(false); }
  };
  const verify = async (e) => {
    e.preventDefault(); setErr(""); setBusy(true);
    try { login(await api("/api/auth/otp/verify", { method: "POST", body: { phone, otp, name } })); }
    catch (e2) { setErr(e2.message); } finally { setBusy(false); }
  };

  if (!sent) return (
    <form className="stack" onSubmit={request}>
      <div className="field">
        <label htmlFor="phone">{t("mobile")}</label>
        <div className="row" style={{ flexWrap: "nowrap" }}>
          <div className="input" style={{ width: "auto", display: "flex", alignItems: "center" }}>+91</div>
          <input id="phone" className="input" type="tel" inputMode="numeric" autoComplete="tel" placeholder="98765 43210"
            value={phone} onChange={(e) => setPhone(e.target.value)} required />
        </div>
      </div>
      {err && <div className="error" role="alert">{err}</div>}
      <button className="btn block" disabled={busy}>{t("sendOtp")}</button>
      <div className="muted">{t("otpNote")}</div>
    </form>
  );
  return (
    <form className="stack" onSubmit={verify}>
      {demo && <div className="notice">{t("demoOtp")} <b>{demo}</b></div>}
      <div className="field">
        <label htmlFor="otp">{t("otp")}</label>
        <input id="otp" className="input" inputMode="numeric" autoComplete="one-time-code" maxLength={6}
          value={otp} onChange={(e) => setOtp(e.target.value)} required />
      </div>
      <div className="field">
        <label htmlFor="name">{t("yourName")}</label>
        <input id="name" className="input" autoComplete="name" value={name} onChange={(e) => setName(e.target.value)} />
      </div>
      {err && <div className="error" role="alert">{err}</div>}
      <button className="btn block" disabled={busy}>{t("verify")}</button>
      <button type="button" className="btn secondary block" onClick={() => { setSent(false); setOtp(""); }}>{t("changeNumber")}</button>
    </form>
  );
}

function StaffLogin() {
  const { t } = useLang();
  const { login } = useAuth();
  const [emp, setEmp] = useState("");
  const [pw, setPw] = useState("");
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);
  const submit = async (e) => {
    e.preventDefault(); setErr(""); setBusy(true);
    try { login(await api("/api/auth/staff/login", { method: "POST", body: { employee_id: emp.trim(), password: pw.trim() } })); }
    catch (e2) { setErr(e2.message); } finally { setBusy(false); }
  };
  return (
    <form className="stack" onSubmit={submit}>
      <div className="field">
        <label htmlFor="emp">{t("employeeId")}</label>
        <input id="emp" className="input" autoComplete="username" placeholder="BBMP-WE-0421" value={emp} onChange={(e) => setEmp(e.target.value)} required />
      </div>
      <div className="field">
        <label htmlFor="pw">{t("password")}</label>
        <PasswordInput id="pw" value={pw} onChange={(e) => setPw(e.target.value)} required />
      </div>
      {err && <div className="error" role="alert">{err}</div>}
      <button className="btn block" disabled={busy}>{t("signIn")}</button>
      <div className="muted">{t("staffNote")}</div>
    </form>
  );
}
