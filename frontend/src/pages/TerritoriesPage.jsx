import React, { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import api from "@/lib/api";
import PublicHeader from "@/components/PublicHeader";
import PublicFooter from "@/components/PublicFooter";
import NZTerritoryMap from "@/components/NZTerritoryMap";
import { MapPin } from "lucide-react";
import { useSiteContent } from "@/context/SiteContentContext";

export default function TerritoriesPage() {
  const [data, setData] = useState({ regions: [], total_growers: 0, total_waitlist: 0 });
  const [activeRegion, setActiveRegion] = useState(null);
  const { t } = useSiteContent();
  useEffect(() => {
    api.get("/public/territories").then(({ data }) => setData(data));
  }, []);
  const pins = data.regions.map((r) => ({ region: r.region, count: r.growers }));
  return (
    <div className="club-theme min-h-screen" data-testid="territories-page">
      <PublicHeader />
      <section className="max-w-7xl mx-auto px-6 md:px-12 pt-20 pb-12">
        <div className="bloom-divider mb-6">✦ {t("territories.eyebrow", "Chapter III · Aotearoa")} ✦</div>
        <h1 className="font-serif text-5xl md:text-7xl leading-[0.95] max-w-3xl">{t("territories.headline", "Our corners of the country.")}</h1>
        <p className="font-serif italic text-xl text-[var(--bloom-ink-soft)] mt-6 max-w-2xl">
          {t("territories.sub", "The Bloom Club grows region by region. Each territory has its own grower, its own season, and its own rhythm.")}
        </p>
        <div className="mt-10 flex flex-wrap items-end gap-x-10 gap-y-4">
          <Stat n={data.total_growers} l="growers in network" />
          <Stat n={data.regions.length} l="regions" />
          <Stat n={data.total_waitlist} l="on the waitlist" />
        </div>
      </section>

      {/* NZ Map */}
      <section className="max-w-5xl mx-auto px-6 md:px-12 pb-14">
        <NZTerritoryMap
          pins={pins}
          activeRegion={activeRegion}
          onRegionClick={setActiveRegion}
          size="large"
        />
        {activeRegion && (
          <div className="text-center mt-4 font-serif italic text-[var(--bloom-ink-soft)]">
            Showing {activeRegion}. <button onClick={() => setActiveRegion(null)} className="underline">Clear filter</button>
          </div>
        )}
      </section>

      <section className="max-w-7xl mx-auto px-6 md:px-12 pb-24">
        {data.regions.length === 0 ? (
          <div className="bloom-card p-14 text-center font-serif italic text-[var(--bloom-ink-soft)]">
            No regions live yet. The map will fill in as growers join.
          </div>
        ) : (
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6" data-testid="territory-grid">
            {data.regions
              .filter((r) => !activeRegion || r.region === activeRegion)
              .map((r) => (
                <div key={r.region} className="bloom-card p-6" data-testid={`region-${r.region}`}>
                  <div className="flex items-center gap-2 text-[10px] tracking-[0.25em] uppercase text-[var(--bloom-ink-muted)] mb-3">
                    <MapPin size={11} /> Region
                  </div>
                  <h3 className="font-serif text-3xl mb-4">{r.region}</h3>
                  <div className="grid grid-cols-3 gap-3 text-sm">
                    <Cell label="Growers" value={r.growers} accent={r.growers > 0} />
                    <Cell label="Active" value={r.active} accent={r.active > 0} />
                    <Cell label="Waitlist" value={r.waitlist} />
                  </div>
                </div>
              ))}
          </div>
        )}
        <div className="mt-14 text-center">
          <Link to="/waitlist" className="bloom-btn bloom-btn-primary">Add your region to the map</Link>
        </div>
      </section>
      <PublicFooter />
    </div>
  );
}

function Stat({ n, l }) {
  return (
    <div className="border-l-2 border-[var(--bloom-brand)] pl-4">
      <div className="font-serif text-4xl">{n || "0"}</div>
      <div className="text-[10px] tracking-[0.25em] uppercase text-[var(--bloom-ink-muted)] mt-1">{l}</div>
    </div>
  );
}
function Cell({ label, value, accent }) {
  return (
    <div className="border-t border-[var(--bloom-border)] pt-2">
      <div className="text-[10px] tracking-[0.2em] uppercase text-[var(--bloom-ink-muted)]">{label}</div>
      <div className={`font-serif text-2xl ${accent ? "text-[var(--bloom-brand)]" : ""}`}>{value}</div>
    </div>
  );
}
