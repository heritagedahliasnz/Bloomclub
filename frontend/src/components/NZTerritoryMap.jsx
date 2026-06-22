/**
 * NZ Territory Map, lilac stained-glass version with region pins.
 *
 * Region coordinates are percentage-based against the saved image
 * (`/maps/nz-territory.webp`, 1254x1254 square crop) so the pins
 * scale correctly at any size.
 *
 * Usage:
 *   <NZTerritoryMap
 *     pins={[{region: "Hawke's Bay", count: 3}, ...]}
 *     activeRegion="Hawke's Bay"
 *     onRegionClick={(region) => ...}
 *   />
 */
import React from "react";

// Approximate centroid % positions (x, y) on the 1254x1254 NZ map image
export const NZ_REGIONS = {
  "Northland":          { x: 65, y: 13 },
  "Auckland":           { x: 67, y: 22 },
  "Waikato":            { x: 66, y: 28 },
  "Bay of Plenty":      { x: 73, y: 28 },
  "Gisborne":           { x: 80, y: 33 },
  "Taranaki":           { x: 58, y: 36 },
  "Manawatu-Whanganui": { x: 64, y: 41 },
  "Hawke's Bay":        { x: 75, y: 39 },
  "Wellington":         { x: 64, y: 50 },
  "Tasman":             { x: 47, y: 56 },
  "Nelson":             { x: 49, y: 54 },
  "Marlborough":        { x: 55, y: 56 },
  "West Coast":         { x: 39, y: 67 },
  "Canterbury":         { x: 47, y: 73 },
  "Otago":              { x: 38, y: 84 },
  "Southland":          { x: 30, y: 90 },
};

export default function NZTerritoryMap({
  pins = [],
  activeRegion = null,
  onRegionClick = null,
  className = "",
  showLegend = true,
  size = "default", // "compact" | "default" | "large"
}) {
  const heightClass =
    size === "compact" ? "max-h-[360px]" :
    size === "large"   ? "max-h-[720px]" :
                         "max-h-[560px]";

  // Build a lookup of count by region (matching loose names too)
  const countByRegion = {};
  for (const p of pins) {
    const key = normalise(p.region);
    countByRegion[key] = (countByRegion[key] || 0) + (p.count || 1);
  }

  return (
    <div className={`relative w-full ${className}`} data-testid="nz-territory-map">
      <div className={`relative mx-auto w-full ${heightClass} aspect-square`}>
        <img
          src="/maps/nz-territory.webp"
          alt="Heritage Bloom Club, New Zealand territory map"
          className="absolute inset-0 w-full h-full object-contain"
          draggable={false}
        />
        {/* Pins */}
        {Object.entries(NZ_REGIONS).map(([region, pos]) => {
          const count = countByRegion[normalise(region)] || 0;
          const isActive = activeRegion && normalise(activeRegion) === normalise(region);
          const isHot = count > 0;
          return (
            <button
              key={region}
              type="button"
              onClick={() => onRegionClick && onRegionClick(region)}
              className={`absolute group transition-all hover:z-20 ${onRegionClick ? "cursor-pointer" : "cursor-default"}`}
              style={{
                left: `${pos.x}%`,
                top: `${pos.y}%`,
                transform: "translate(-50%, -50%)",
              }}
              data-testid={`map-pin-${normalise(region)}`}
            >
              <span
                className={`block rounded-full border-2 transition-all ${
                  isActive
                    ? "w-7 h-7 bg-[var(--bloom-ink)] border-white shadow-lg shadow-[var(--bloom-ink)]/40"
                    : isHot
                    ? "w-5 h-5 bg-[var(--bloom-brand)] border-white shadow-md group-hover:scale-125"
                    : "w-3 h-3 bg-white/80 border-[var(--bloom-ink-soft)] group-hover:scale-150 group-hover:bg-[var(--bloom-accent)]"
                }`}
              />
              {(isActive || isHot) && (
                <span className="absolute left-1/2 -translate-x-1/2 mt-1 whitespace-nowrap font-serif text-[10px] tracking-[0.15em] uppercase text-[var(--bloom-ink)] bg-white/80 px-1.5 py-0.5 rounded">
                  {region}{count > 0 ? ` · ${count}` : ""}
                </span>
              )}
              {!isActive && !isHot && (
                <span className="absolute left-1/2 -translate-x-1/2 mt-1 whitespace-nowrap font-serif text-[10px] tracking-[0.15em] uppercase text-[var(--bloom-ink-muted)] opacity-0 group-hover:opacity-100 transition">
                  {region}
                </span>
              )}
            </button>
          );
        })}
      </div>

      {showLegend && (
        <div className="mt-4 flex items-center justify-center gap-6 font-serif italic text-xs text-[var(--bloom-ink-muted)] flex-wrap">
          <span className="flex items-center gap-2">
            <span className="w-3 h-3 rounded-full bg-[var(--bloom-brand)] border-2 border-white shadow-sm" />
            Growers in region
          </span>
          <span className="flex items-center gap-2">
            <span className="w-3 h-3 rounded-full bg-white/80 border-2 border-[var(--bloom-ink-soft)]" />
            Open territory
          </span>
          <span className="flex items-center gap-2">
            <span className="w-3.5 h-3.5 rounded-full bg-[var(--bloom-ink)] border-2 border-white" />
            Your region
          </span>
        </div>
      )}
    </div>
  );
}

function normalise(s) {
  return (s || "").toLowerCase().replace(/['']/g, "").replace(/[^a-z0-9]+/g, "");
}
