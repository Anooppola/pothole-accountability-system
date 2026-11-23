import { useEffect, useState } from "react";

// Current phone location (needs HTTPS or localhost, and the user's permission).
export function useGps() {
  const [state, setState] = useState({ pos: null, error: null });
  useEffect(() => {
    if (!navigator.geolocation) { setState({ pos: null, error: "unsupported" }); return; }
    const id = navigator.geolocation.watchPosition(
      (p) => setState({ pos: { lat: p.coords.latitude, lon: p.coords.longitude, acc: p.coords.accuracy }, error: null }),
      (e) => setState((s) => ({ pos: s.pos, error: e.message })),
      { enableHighAccuracy: true, timeout: 15000, maximumAge: 10000 }
    );
    return () => navigator.geolocation.clearWatch(id);
  }, []);
  return state;
}
