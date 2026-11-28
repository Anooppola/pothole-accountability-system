// Small fetch wrapper: adds the session token and turns errors into readable messages.
import { createContext, useContext, useEffect, useState, createElement } from "react";

const KEY = "rw_token";
const getToken = () => { try { return localStorage.getItem(KEY) || ""; } catch { return ""; } };
const setToken = (t) => { try { t ? localStorage.setItem(KEY, t) : localStorage.removeItem(KEY); } catch { /* ignore */ } };

export async function api(path, { method = "GET", body, form } = {}) {
  const headers = {};
  const token = getToken();
  if (token) headers.Authorization = `Bearer ${token}`;
  let payload;
  if (form) payload = form;
  else if (body !== undefined) { headers["Content-Type"] = "application/json"; payload = JSON.stringify(body); }
  const res = await fetch(path, { method, headers, body: payload });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    const d = data.detail;
    const msg = typeof d === "string" ? d : Array.isArray(d) ? d.map((x) => x.msg).join(", ") : `Error ${res.status}`;
    const err = new Error(msg);
    err.status = res.status;
    throw err;
  }
  return data;
}

// Images are loaded by <img>, which cannot send headers, so the token goes in the URL.
export const mediaSrc = (url) => (url ? `${url}&t=${encodeURIComponent(getToken())}` : "");

const AuthCtx = createContext(null);

export function AuthProvider({ children }) {
  const [user, setUser] = useState(undefined); // undefined = still checking
  useEffect(() => {
    if (!getToken()) { setUser(null); return; }
    api("/api/me").then(setUser).catch(() => { setToken(""); setUser(null); });
  }, []);
  const login = ({ token, user }) => { setToken(token); setUser(user); };
  const logout = async () => { try { await api("/api/auth/logout", { method: "POST" }); } catch { /* ignore */ } setToken(""); setUser(null); };
  return createElement(AuthCtx.Provider, { value: { user, setUser, login, logout } }, children);
}

export const useAuth = () => useContext(AuthCtx);

// Load data on mount; returns [data, error, reload].
export function useData(path, deps = []) {
  const [state, setState] = useState({ data: null, error: null });
  const load = () => api(path).then((data) => setState({ data, error: null })).catch((e) => setState({ data: null, error: e.message }));
  useEffect(() => { load(); }, deps); // eslint-disable-line react-hooks/exhaustive-deps
  return [state.data, state.error, load];
}
