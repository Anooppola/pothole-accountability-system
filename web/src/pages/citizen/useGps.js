import { useCallback, useEffect, useState } from "react";

// Current phone location. Needs HTTPS or localhost, and the user's permission
// (on a Mac also: System Settings > Privacy & Security > Location Services > your browser).
export function useGps() {
  const [state, setState] = useState({ pos: null, error: null });
  const [attempt, setAttempt] = useState(0);
  useEffect(() => {
    if (!navigator.geolocation) { setState({ pos: null, error: "unsupported" }); return undefined; }
    setState((s) => ({ pos: s.pos, error: null }));
    const id = navigator.geolocation.watchPosition(
      (p) => setState({ pos: { lat: p.coords.latitude, lon: p.coords.longitude, acc: p.coords.accuracy }, error: null }),
      (e) => setState((s) => ({ pos: s.pos, error: e.code === 1 ? "denied" : e.message || "unavailable" })),
      { enableHighAccuracy: true, timeout: 15000, maximumAge: 10000 }
    );
    return () => navigator.geolocation.clearWatch(id);
  }, [attempt]);
  const retry = useCallback(() => setAttempt((a) => a + 1), []);
  return { ...state, retry };
}
