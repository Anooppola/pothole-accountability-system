import { useEffect, useState } from "react";
import { api, useAuth } from "../../api.js";
import { initials, maskPhone } from "../../components/ProfileMenu.jsx";
import { LangToggle } from "../../components/ui.jsx";
import { useLang } from "../../i18n.jsx";
import { CitizenShell } from "./Home.jsx";

export default function Profile() {
  const { t } = useLang();
  const { user, setUser, logout } = useAuth();
  const [form, setForm] = useState({ name: user.name || "", email: user.email || "", area: user.area || "" });
  const [msg, setMsg] = useState(null);
  const [busy, setBusy] = useState(false);
  const changed = form.name !== (user.name || "") || form.email !== (user.email || "") || form.area !== (user.area || "");

  const save = async (e) => {
    e.preventDefault(); setMsg(null); setBusy(true);
    try { setUser(await api("/api/me", { method: "PATCH", body: form })); setMsg({ ok: true, text: t("saved") }); }
    catch (e2) { setMsg({ ok: false, text: e2.message }); } finally { setBusy(false); }
  };
  const set = (k) => (e) => setForm({ ...form, [k]: e.target.value });

  return (
    <CitizenShell>
      <div className="narrow stack">
        <div className="card profile-head">
          <span className="avatar lg" aria-hidden="true">{initials(form.name || user.name)}</span>
          <div style={{ minWidth: 0 }}>
            <h1 style={{ fontSize: 22 }}>{user.name}</h1>
            <div className="muted">{maskPhone(user.phone)}</div>
            {user.created_at && <div className="muted">{t("memberSince")} {new Date(user.created_at).toLocaleDateString()}</div>}
          </div>
        </div>

        <form className="card stack" onSubmit={save}>
          <div className="section-title">{t("personalDetails")}</div>
          <div className="field"><label htmlFor="pf-name">{t("fullName")}</label>
            <input id="pf-name" className="input" autoComplete="name" value={form.name} onChange={set("name")} required minLength={2} maxLength={60} /></div>
          <div className="field"><label htmlFor="pf-email">{t("email")} <span className="muted">({t("optional")})</span></label>
            <input id="pf-email" className="input" type="email" autoComplete="email" value={form.email} onChange={set("email")} placeholder="name@example.com" /></div>
          <div className="field"><label htmlFor="pf-area">{t("area")} <span className="muted">({t("optional")})</span></label>
            <input id="pf-area" className="input" value={form.area} onChange={set("area")} placeholder="e.g. Jayanagar 4th Block" maxLength={80} /></div>
          {msg && <div className={msg.ok ? "success" : "error"} role="status">{msg.text}</div>}
          <button className="btn" disabled={busy || !changed}>{t("saveChanges")}</button>
        </form>

        <PhoneChange />

        <TelegramAlerts />

        <div className="card stack">
          <div className="section-title">{t("preferences")}</div>
          <div className="kv"><span>{t("language")}</span><LangToggle /></div>
        </div>

        <button className="btn secondary" style={{ color: "var(--crit)" }} onClick={logout}>{t("signOut")}</button>
      </div>
    </CitizenShell>
  );
}

function PhoneChange() {
  const { t } = useLang();
  const { user, setUser } = useAuth();
  const [step, setStep] = useState("view"); // view | enter | otp
  const [phone, setPhone] = useState("");
  const [otp, setOtp] = useState("");
  const [demo, setDemo] = useState(null);
  const [err, setErr] = useState("");
  const [ok, setOk] = useState("");
  const [busy, setBusy] = useState(false);

  const request = async (e) => {
    e.preventDefault(); setErr(""); setBusy(true);
    try { const r = await api("/api/me/phone/request", { method: "POST", body: { phone } }); setDemo(r.demo_otp); setStep("otp"); }
    catch (e2) { setErr(e2.message); } finally { setBusy(false); }
  };
  const verify = async (e) => {
    e.preventDefault(); setErr(""); setBusy(true);
    try { setUser(await api("/api/me/phone/verify", { method: "POST", body: { phone, otp } })); setOk(t("phoneChanged")); setStep("view"); setOtp(""); setPhone(""); }
    catch (e2) { setErr(e2.message); } finally { setBusy(false); }
  };
  const cancel = () => { setStep("view"); setErr(""); setOtp(""); setPhone(""); };

  return (
    <div className="card stack">
      <div className="section-title">{t("mobile")}</div>
      {step === "view" && (
        <div className="kv"><span>{maskPhone(user.phone)}</span>
          <button className="btn secondary small" onClick={() => { setOk(""); setStep("enter"); }}>{t("change")}</button></div>
      )}
      {step === "enter" && (
        <form className="stack" onSubmit={request}>
          <div className="field"><label htmlFor="pf-phone">{t("newNumber")}</label>
            <input id="pf-phone" className="input" type="tel" inputMode="numeric" autoComplete="tel" placeholder="98765 43210"
              value={phone} onChange={(e) => setPhone(e.target.value)} required /></div>
          <div className="row"><button className="btn" disabled={busy}>{t("sendOtp")}</button>
            <button type="button" className="btn secondary" onClick={cancel}>{t("cancel")}</button></div>
        </form>
      )}
      {step === "otp" && (
        <form className="stack" onSubmit={verify}>
          {demo && <div className="notice">{t("demoOtp")} <b>{demo}</b></div>}
          <div className="muted">{t("otpSentTo")} {maskPhone(phone.replace(/\D/g, "").slice(-10))}</div>
          <div className="field"><label htmlFor="pf-otp">{t("otp")}</label>
            <input id="pf-otp" className="input" inputMode="numeric" autoComplete="one-time-code" maxLength={6}
              value={otp} onChange={(e) => setOtp(e.target.value)} required /></div>
          <div className="row"><button className="btn" disabled={busy}>{t("verify")}</button>
            <button type="button" className="btn secondary" onClick={cancel}>{t("cancel")}</button></div>
        </form>
      )}
      {err && <div className="error" role="alert">{err}</div>}
      {ok && <div className="success" role="status">{ok}</div>}
    </div>
  );
}


function TelegramAlerts() {
  const { t } = useLang();
  const [st, setSt] = useState(null);
  const load = () => api("/api/me/telegram").then(setSt).catch(() => setSt({ configured: false }));
  useEffect(() => { load(); }, []);
  if (!st) return null;
  return (
    <div className="card stack">
      <div className="section-title">{t("telegramAlerts")}</div>
      <div className="muted">{t("telegramSub")}</div>
      {!st.configured && <div className="notice">{t("telegramNotSetUp")}</div>}
      {st.configured && st.linked && (
        <div className="kv"><span className="chip ok">{t("telegramOn")}</span>
          <button className="btn secondary small" onClick={() => api("/api/me/telegram", { method: "DELETE" }).then(setSt)}>{t("turnOff")}</button></div>)}
      {st.configured && !st.linked && st.link_url && (<>
        <a className="btn" href={st.link_url} target="_blank" rel="noreferrer">{t("connectTelegram")}</a>
        <div className="muted">{t("telegramSteps")}</div>
        <button className="btn secondary small" style={{ alignSelf: "flex-start" }} onClick={load}>{t("checkAgain")}</button>
      </>)}
    </div>
  );
}
