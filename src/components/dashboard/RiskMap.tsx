"use client";

import { CircleMarker, MapContainer, Popup, TileLayer } from "react-leaflet";
import Link from "next/link";
import { REGIONS } from "@/lib/mock-data";
import { RISK_FILL, riskMeta } from "@/lib/risk";
import type { Region } from "@/lib/types";

const TURKEY_CENTER: [number, number] = [38.9637, 35.2433];

function markerRadius(region: Region): number {
  // Scale marker size roughly by monitored area, clamped to a legible range.
  const min = 8;
  const max = 22;
  const scaled = 8 + Math.sqrt(region.areaHa) / 40;
  return Math.max(min, Math.min(max, scaled));
}

export function RiskMap({
  selectedRegionId,
  height = 420,
  zoom = 6,
}: {
  selectedRegionId?: string;
  height?: number;
  zoom?: number;
}) {
  const selected = REGIONS.find((r) => r.id === selectedRegionId);
  const center: [number, number] = selected ? [selected.lat, selected.lng] : TURKEY_CENTER;

  return (
    <div style={{ height }} className="overflow-hidden rounded-lg">
      <MapContainer
        center={center}
        zoom={zoom}
        scrollWheelZoom={false}
        style={{ height: "100%", width: "100%" }}
      >
        <TileLayer
          attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'
          url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
        />
        {REGIONS.map((region) => {
          const isSelected = region.id === selectedRegionId;
          return (
            <CircleMarker
              key={region.id}
              center={[region.lat, region.lng]}
              radius={markerRadius(region)}
              pathOptions={{
                color: isSelected ? "#0c6d59" : "#ffffff",
                weight: isSelected ? 3 : 1.5,
                fillColor: RISK_FILL[region.riskLevel],
                fillOpacity: 0.85,
              }}
            >
              <Popup>
                <div className="min-w-[180px] text-sm">
                  <p className="font-semibold text-ink">{region.name}</p>
                  <p className="text-xs text-ink-muted">
                    {region.crop} · {region.district}
                  </p>
                  <p className="mt-1.5 text-xs">
                    Risk score{" "}
                    <span className="font-semibold" style={{ color: riskMeta(region.riskLevel).color }}>
                      {region.riskScore}/100 — {riskMeta(region.riskLevel).label}
                    </span>
                  </p>
                  <Link
                    href={`/regions/${region.id}`}
                    className="mt-2 inline-block text-xs font-medium text-brand-700 hover:underline"
                  >
                    View details →
                  </Link>
                </div>
              </Popup>
            </CircleMarker>
          );
        })}
      </MapContainer>
    </div>
  );
}
