import "leaflet/dist/leaflet.css";
import { CircleMarker, MapContainer, Popup, TileLayer } from "react-leaflet";

const COLOR = { Critical: "#B42318", Moderate: "#F79009", Minor: "#60A5FA" };
const BENGALURU = [12.9716, 77.5946];

// points: [{ id, lat, lon, severity, label, kind: "pothole" | "complaint" }]
export default function MapView({ points = [], height = 420 }) {
  const center = points.length ? [points[0].lat, points[0].lon] : BENGALURU;
  return (
    <div className="map" style={{ height }}>
      <MapContainer center={center} zoom={points.length ? 15 : 12} style={{ height: "100%", width: "100%" }} scrollWheelZoom={false}>
        <TileLayer attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'
          url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png" />
        {points.map((p) => (
          <CircleMarker key={`${p.kind}-${p.id}`} center={[p.lat, p.lon]} radius={p.kind === "complaint" ? 6 : 9}
            pathOptions={{ color: "#fff", weight: 2, fillColor: COLOR[p.severity] || "#64748B", fillOpacity: p.kind === "complaint" ? 0.7 : 1, dashArray: p.kind === "complaint" ? "3" : null }}>
            <Popup><b>{p.id}</b><br />{p.label}</Popup>
          </CircleMarker>
        ))}
      </MapContainer>
    </div>
  );
}
