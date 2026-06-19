import React, { useEffect, useState } from "react";
import api from "@/lib/api";
import { MapPin, Sparkles, Users, Mail } from "lucide-react";

export default function ConsoleTerritory() {
  const [data, setData] = useState(null);
  useEffect(() => {
    api.get("/public/territories").then(({ data }) => setData(data));
  }, []);

  if (!data) return <div className="font-serif italic text-[var(--bloom-ink-muted)]">Loading…</div>;

  const total = data.regions.reduce((acc, r) => ({
    growers: acc.growers + r.growers,
    active: acc.active + r.active,
    waitlist: acc.waitlist + r.waitlist,
  }), { growers: 0, active: 0, waitlist: 0 });

  return (
    <div data-testid="console-territory">
      <div className="mb-8">
        <div className="text-[10px] tracking-[0.3em] uppercase text-[var(--bloom-ink-muted)] mb-1">Heritage Bloom Club</div>
        <h1 className="font-serif text-5xl md:text-6xl leading-none">Territory</h1>
        <p className="font-serif italic text-lg text-[var(--bloom-ink-soft)] mt-3">A living atlas of demand and supply, region by region.</p>
      </div>

      <div className="grid grid-cols-3 gap-4 mb-10">
        <Tile label="Regions covered" value={data.regions.filter((r) => r.growers > 0).length} />
        <Tile label="Active growers" value={total.active} accent />
        <Tile label="Waiting subscribers" value={total.waitlist} />
      </div>

      {data.regions.length === 0 ? (
        <div className="bloom-card p-14 text-center font-serif italic text-[var(--bloom-ink-muted)]">No regions live yet.</div>
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-5" data-testid="territory-region-grid">
          {data.regions.map((r) => {
            const supplyDemand = r.waitlist > 0 && r.active === 0 ? "demand" : r.active > 0 ? "live" : "quiet";
            return (
              <div key={r.region} className="bloom-card p-6 relative overflow-hidden" data-testid={`territory-region-${r.region.replace(/\s/g, "_")}`}>
                <div className="flex items-start justify-between mb-3">
                  <div>
                    <div className="flex items-center gap-2 text-[10px] tracking-[0.25em] uppercase text-[var(--bloom-ink-muted)] mb-1">
                      <MapPin size={11} /> Region
                    </div>
                    <h3 className="font-serif text-3xl">{r.region}</h3>
                  </div>
                  <StatusFlag tone={supplyDemand} />
                </div>
                <div className="grid grid-cols-3 gap-3 mt-4">
                  <Cell icon={Sparkles} label="Active" value={r.active} accent={r.active > 0} />
                  <Cell icon={Users} label="Growers" value={r.growers} />
                  <Cell icon={Mail} label="Waitlist" value={r.waitlist} />
                </div>
                {r.waitlist > 0 && r.active === 0 && (
                  <div className="mt-4 text-xs italic font-serif text-[var(--bloom-warning)] border-t border-[var(--bloom-border)] pt-3">
                    ✦ {r.waitlist} subscriber{r.waitlist !== 1 ? "s" : ""} waiting — recruit a grower here.
                  </div>
                )}
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}

function Tile({ label, value, accent }) {
  return (
    <div className="bloom-card p-5">
      <div className="bloom-label mb-2">{label}</div>
      <div className={`font-serif text-4xl ${accent ? "text-[var(--bloom-ink)]" : ""}`}>{value}</div>
    </div>
  );
}

function Cell({ icon: Icon, label, value, accent }) {
  return (
    <div className="border-t border-[var(--bloom-border)] pt-2">
      <div className="flex items-center gap-1 text-[10px] tracking-[0.2em] uppercase text-[var(--bloom-ink-muted)]">
        <Icon size={10} /> {label}
      </div>
      <div className={`font-serif text-2xl ${accent ? "text-[var(--bloom-ink)]" : ""}`}>{value}</div>
    </div>
  );
}

function StatusFlag({ tone }) {
  const map = {
    live: { label: "Live", color: "border-[var(--bloom-ink)] text-[var(--bloom-ink)]" },
    demand: { label: "Demand", color: "border-[var(--bloom-warning)] text-[var(--bloom-warning)]" },
    quiet: { label: "Quiet", color: "border-[var(--bloom-border)] text-[var(--bloom-ink-muted)]" },
  };
  const m = map[tone] || map.quiet;
  return <span className={`text-[9px] tracking-[0.2em] uppercase border px-2 py-1 ${m.color}`}>{m.label}</span>;
}
