import "leaflet/dist/leaflet.css";
import { useEffect } from "react";
import { CircleMarker, MapContainer, TileLayer, useMap, useMapEvents } from "react-leaflet";

const BENGALURU = [12.9716, 77.5946];

function ClickToPick({ onPick }) {
  useMapEvents({ click: (e) => onPick(e.latlng.lat, e.latlng.lng) });
  return null;
}

function Follow({ value }) {
  const map = useMap();
  useEffect(() => { if (value) map.panTo([value.lat, value.lon]); }, [value?.lat, value?.lon]); // eslint-disable-line react-hooks/exhaustive-deps
  return null;
}

// Tap / click the map to choose the pothole's location.
export default function MapPicker({ value, onPick, height = 260, label }) {
  return (
    <div className="map" style={{ height }} role="application" aria-label={label}>
      <MapContainer center={value ? [value.lat, value.lon] : BENGALURU} zoom={value ? 17 : 12} style={{ height: "100%", width: "100%" }}>
        <TileLayer attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'
          url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png" />
        <ClickToPick onPick={onPick} />
        <Follow value={value} />
        {value && <CircleMarker center={[value.lat, value.lon]} radius={10}
          pathOptions={{ color: "#fff", weight: 3, fillColor: "#B42318", fillOpacity: 1 }} />}
      </MapContainer>
    </div>
  );
}
