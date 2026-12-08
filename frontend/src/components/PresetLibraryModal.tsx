import React, { useMemo, useState } from "react";
import { Box, Layers, Search, Sparkles, X } from "lucide-react";
import type { SpeakerPresetItem } from "../types/acoustic";

interface PresetLibraryModalProps {
  open: boolean;
  presets: SpeakerPresetItem[];
  activeDesignName: string;
  onSelectPreset: (presetId: string) => void;
  onClose: () => void;
}

const BAND_TABS: Array<{ id: string; label: string; range: string; color: string }> = [
  { id: "all", label: "All Designs", range: "18 Hz – 25 kHz", color: "#38bdf8" },
  { id: "sub_bass", label: "Sub-Bass", range: "18 – 80 Hz", color: "#f43f5e" },
  { id: "bass_midbass", label: "Bass / Mid-Bass", range: "35 – 300 Hz", color: "#f97316" },
  { id: "midrange", label: "Midrange", range: "200 Hz – 4 kHz", color: "#eab308" },
  { id: "high_tweeter", label: "High / Tweeter", range: "1.8 – 25 kHz", color: "#22d3ee" },
  { id: "full_range", label: "Full-Range 2/3-Way", range: "30 Hz – 20 kHz", color: "#4ade80" },
  { id: "organic_sculptural", label: "Organic / Sculptural", range: "3D Sound Tunnels", color: "#a78bfa" },
];

export const PresetLibraryModal: React.FC<PresetLibraryModalProps> = ({
  open,
  presets,
  activeDesignName,
  onSelectPreset,
  onClose,
}) => {
  const [band, setBand] = useState<string>("all");
  const [styleFilter, setStyleFilter] = useState<"all" | "ordinary" | "organic">("all");
  const [query, setQuery] = useState("");

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    const order = ["sub_bass", "bass_midbass", "midrange", "high_tweeter", "full_range", "organic_sculptural"];
    return [...presets]
      .sort((a, b) => order.indexOf(a.frequency_band ?? "full_range") - order.indexOf(b.frequency_band ?? "full_range"))
      .filter((p) => {
        if (band !== "all" && p.frequency_band !== band) return false;
        if (styleFilter === "ordinary" && p.is_organic) return false;
        if (styleFilter === "organic" && !p.is_organic) return false;
        if (q) {
          const hay = `${p.name} ${p.band_label ?? ""} ${p.approach ?? ""} ${p.summary ?? ""}`.toLowerCase();
          if (!hay.includes(q)) return false;
        }
        return true;
      });
  }, [presets, band, styleFilter, query]);

  if (!open) return null;

  return (
    <div
      style={{
        position: "fixed",
        inset: 0,
        background: "rgba(5, 9, 16, 0.78)",
        backdropFilter: "blur(6px)",
        zIndex: 100,
        display: "flex",
        alignItems: "center",
        justifyContent: "center",
        padding: 24,
      }}
      onClick={onClose}
    >
      <div
        style={{
          width: "min(1080px, 95vw)",
          maxHeight: "86vh",
          background: "#121926",
          border: "1px solid #30415c",
          borderRadius: 12,
          display: "flex",
          flexDirection: "column",
          overflow: "hidden",
          boxShadow: "0 24px 64px rgba(0,0,0,0.65)",
        }}
        onClick={(e) => e.stopPropagation()}
      >
        {/* Header */}
        <div
          style={{
            padding: "14px 18px",
            borderBottom: "1px solid #263144",
            display: "flex",
            alignItems: "center",
            justifyContent: "space-between",
            background: "#0e1522",
          }}
        >
          <div>
            <div style={{ fontSize: 15, fontWeight: 700, color: "#f8fafc", display: "flex", alignItems: "center", gap: 8 }}>
              <Layers size={17} color="#38bdf8" /> Real-World Speaker Design Presets ({presets.length})
            </div>
            <div style={{ fontSize: 11.5, color: "#8ea0ba", marginTop: 2 }}>
              Separated by Frequency Range — includes Ordinary Non-Organic Cabinets (Sealed, Vented, PR, Bandpass, Planar TL, Horn) &amp; Organic 3D Sound Tunnels
            </div>
          </div>
          <button type="button" className="icon-btn" onClick={onClose} title="Close">
            <X size={16} />
          </button>
        </div>

        {/* Frequency Range Filter Tabs */}
        <div
          style={{
            padding: "10px 18px",
            borderBottom: "1px solid #222d40",
            display: "flex",
            flexWrap: "wrap",
            gap: 6,
            background: "#101724",
          }}
        >
          {BAND_TABS.map((t) => {
            const count = t.id === "all" ? presets.length : presets.filter((p) => p.frequency_band === t.id).length;
            const active = band === t.id;
            return (
              <button
                key={t.id}
                type="button"
                onClick={() => setBand(t.id)}
                style={{
                  background: active ? "rgba(37, 99, 235, 0.28)" : "#172133",
                  border: `1px solid ${active ? t.color : "#29374f"}`,
                  borderRadius: 7,
                  padding: "6px 10px",
                  cursor: "pointer",
                  display: "flex",
                  flexDirection: "column",
                  alignItems: "flex-start",
                  gap: 1,
                }}
              >
                <span style={{ fontSize: 11.5, fontWeight: 600, color: active ? "#fff" : "#cbd5e1" }}>
                  {t.label} <span style={{ color: t.color, fontFamily: "var(--font-mono)" }}>({count})</span>
                </span>
                <span style={{ fontSize: 9.8, color: "#8ea0ba", fontFamily: "var(--font-mono)" }}>{t.range}</span>
              </button>
            );
          })}
        </div>

        {/* Approach Filter + Search */}
        <div
          style={{
            padding: "9px 18px",
            borderBottom: "1px solid #222d40",
            display: "flex",
            alignItems: "center",
            justifyContent: "space-between",
            gap: 12,
            flexWrap: "wrap",
          }}
        >
          <div style={{ display: "flex", gap: 6 }}>
            <button
              type="button"
              className={`pill-btn ${styleFilter === "all" ? "active" : ""}`}
              style={{ fontSize: 11, padding: "4px 10px" }}
              onClick={() => setStyleFilter("all")}
            >
              All Approaches
            </button>
            <button
              type="button"
              className={`pill-btn ${styleFilter === "ordinary" ? "active" : ""}`}
              style={{ fontSize: 11, padding: "4px 10px" }}
              onClick={() => setStyleFilter("ordinary")}
            >
              <Box size={12} /> Ordinary Non-Organic ({presets.filter((p) => !p.is_organic).length})
            </button>
            <button
              type="button"
              className={`pill-btn ${styleFilter === "organic" ? "active" : ""}`}
              style={{ fontSize: 11, padding: "4px 10px" }}
              onClick={() => setStyleFilter("organic")}
            >
              <Sparkles size={12} /> Organic Tunnels ({presets.filter((p) => p.is_organic).length})
            </button>
          </div>

          <div style={{ position: "relative", width: 250 }}>
            <Search size={13} color="#64748b" style={{ position: "absolute", left: 9, top: 8 }} />
            <input
              type="text"
              placeholder="Filter brand, driver, topology..."
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              className="onshape-input"
              style={{ paddingLeft: 28, fontSize: 11.5 }}
            />
          </div>
        </div>

        {/* Preset Cards Grid */}
        <div
          style={{
            padding: 16,
            overflowY: "auto",
            display: "grid",
            gridTemplateColumns: "repeat(auto-fill, minmax(305px, 1fr))",
            gap: 10,
          }}
        >
          {filtered.map((p) => {
            const isActive = p.name === activeDesignName;
            const bandMeta = BAND_TABS.find((t) => t.id === p.frequency_band) ?? BAND_TABS[0];
            const b = p.design.baffle;
            return (
              <div
                key={p.id}
                onClick={() => {
                  onSelectPreset(p.id);
                  onClose();
                }}
                style={{
                  background: isActive ? "rgba(37, 99, 235, 0.16)" : "#172031",
                  border: `1px solid ${isActive ? "#38bdf8" : "#27354d"}`,
                  borderRadius: 8,
                  padding: "10px 12px",
                  cursor: "pointer",
                  display: "flex",
                  flexDirection: "column",
                  gap: 6,
                  transition: "border-color 0.15s",
                }}
              >
                <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: 6 }}>
                  <span
                    style={{
                      fontSize: 9.8,
                      fontWeight: 700,
                      color: bandMeta.color,
                      background: "rgba(15, 23, 42, 0.85)",
                      border: `1px solid ${bandMeta.color}55`,
                      borderRadius: 4,
                      padding: "1px 6px",
                    }}
                  >
                    {p.band_label ?? p.category}
                  </span>
                  <span
                    style={{
                      fontSize: 9.8,
                      color: p.is_organic ? "#c4b5fd" : "#93c5fd",
                      background: p.is_organic ? "rgba(139, 92, 246, 0.18)" : "rgba(59, 130, 246, 0.15)",
                      borderRadius: 4,
                      padding: "1px 6px",
                      fontWeight: 600,
                    }}
                  >
                    {p.approach ?? "Cabinet"}
                  </span>
                </div>

                <div style={{ fontSize: 12.5, fontWeight: 700, color: "#f8fafc", lineHeight: 1.25 }}>
                  {p.name}
                </div>

                <div style={{ fontSize: 11, color: "#94a3b8", lineHeight: 1.35, flex: 1 }}>
                  {p.summary}
                </div>

                <div
                  style={{
                    display: "flex",
                    alignItems: "center",
                    justifyContent: "space-between",
                    fontSize: 10.3,
                    fontFamily: "var(--font-mono)",
                    color: "#cbd5e1",
                    paddingTop: 4,
                    borderTop: "1px solid #243146",
                  }}
                >
                  <span>
                    {b.width_mm}×{b.height_mm}×{b.depth_mm} mm • {p.design.drivers.length}-Way
                  </span>
                  <span style={{ color: "#38bdf8", fontWeight: 600 }}>Load →</span>
                </div>
              </div>
            );
          })}
        </div>
      </div>
    </div>
  );
};
