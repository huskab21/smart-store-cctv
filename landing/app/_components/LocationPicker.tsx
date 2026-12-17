"use client";

import { useEffect, useRef, useState } from "react";
import type { CircleMarker, Map as LeafletMap } from "leaflet";
import "leaflet/dist/leaflet.css";

export type LatLng = { lat: number; lng: number };

const ULAANBAATAR: [number, number] = [47.9185, 106.9176];

// Tap the map (or use «Миний байршил») to pin the shop. OpenStreetMap tiles, no API key.
export default function LocationPicker({ value, onChange }: { value: LatLng | null; onChange: (p: LatLng) => void }) {
  const boxRef = useRef<HTMLDivElement>(null);
  const mapRef = useRef<LeafletMap | null>(null);
  const pinRef = useRef<CircleMarker | null>(null);
  const onChangeRef = useRef(onChange);
  const [geoError, setGeoError] = useState("");

  useEffect(() => {
    onChangeRef.current = onChange;
  }, [onChange]);

  useEffect(() => {
    let isCancelled = false;
    void import("leaflet").then((L) => {
      if (isCancelled || !boxRef.current || mapRef.current) return;
      const map = L.map(boxRef.current).setView(ULAANBAATAR, 12);
      L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
        maxZoom: 19,
        attribution: "© OpenStreetMap",
      }).addTo(map);
      map.on("click", (e) => onChangeRef.current({ lat: e.latlng.lat, lng: e.latlng.lng }));
      mapRef.current = map;
    });
    return () => {
      isCancelled = true;
      mapRef.current?.remove();
      mapRef.current = null;
      pinRef.current = null;
    };
  }, []);

  useEffect(() => {
    const map = mapRef.current;
    if (!map || !value) return;
    void import("leaflet").then((L) => {
      if (pinRef.current) pinRef.current.setLatLng(value);
      else pinRef.current = L.circleMarker(value, { radius: 9, color: "#F5B301", fillOpacity: 0.9 }).addTo(map);
    });
  }, [value]);

  const useMyLocation = () => {
    setGeoError("");
    navigator.geolocation.getCurrentPosition(
      (pos) => {
        const point = { lat: pos.coords.latitude, lng: pos.coords.longitude };
        onChange(point);
        mapRef.current?.setView(point, 16);
      },
      () => setGeoError("Байршил авч чадсангүй. Газрын зураг дээр дарж тэмдэглэнэ үү."),
    );
  };

  return (
    <div className="location-picker">
      <div ref={boxRef} className="location-map" />
      <button type="button" className="btn line sm" onClick={useMyLocation}>
        Миний байршил
      </button>
      <span className="location-note">
        {value ? `Тэмдэглэсэн: ${value.lat.toFixed(5)}, ${value.lng.toFixed(5)}` : "Газрын зураг дээр дэлгүүрээ дарж тэмдэглэнэ үү."}
        {geoError && ` ${geoError}`}
      </span>
    </div>
  );
}
