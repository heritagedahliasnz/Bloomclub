import React, { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import api from "@/lib/api";
import PublicHeader from "@/components/PublicHeader";
import PublicFooter from "@/components/PublicFooter";
import { MapPin, ArrowRight, Sparkles } from "lucide-react";

export default function GrowersPage() {
  const [growers, setGrowers] = useState([]);
  const [loading, setLoading] = useState(true);
  const [region, setRegion] = useState("");

  useEffect(() => {
    api.get("/public/growers").then(({ data }) => {
      setGrowers(data.growers || []);
      setLoading(false);
    });
  }, []);

  const regions = Array.from(new Set(growers.map((g) => g.region).filter(Boolean))).sort();
  const filtered = region ? growers.filter((g) => g.region === region) : growers;

  return (
    <div className="club-theme min-h-screen" data-testid="growers-page">
      <PublicHeader />
      <section className="max-w-7xl mx-auto px-6 md:px-12 pt-20 pb-12">
        <div className="bloom-divider mb-6">✦ Chapter II · The Network ✦</div>
        <h1 className="font-serif text-5xl md:text-7xl leading-[0.95] max-w-3xl">
          Meet our <em>growers</em>.
        </h1>
        <p className="font-serif italic text-xl text-[var(--bloom-ink-soft)] mt-6 max-w-2xl">
          A small, independent network of flower farms across Aotearoa. Each one shaping the Bloom Club from their own corner of the country.
        </p>
        {regions.length > 0 && (
          <div className="mt-10 flex items-center gap-3 flex-wrap" data-testid="growers-filter">
            <span className="bloom-label">Filter by region</span>
            <button onClick={() => setRegion("")} className={`px-3 py-1 text-xs tracking-[0.15em] uppercase border ${region === "" ? "border-[var(--bloom-brand)] bg-[var(--bloom-surface)]" : "border-[var(--bloom-border)]"}`}>All</button>
            {regions.map((r) => (
              <button key={r} onClick={() => setRegion(r)} className={`px-3 py-1 text-xs tracking-[0.15em] uppercase border ${region === r ? "border-[var(--bloom-brand)] bg-[var(--bloom-surface)]" : "border-[var(--bloom-border)]"}`}>{r}</button>
            ))}
          </div>
        )}
      </section>

      <section className="max-w-7xl mx-auto px-6 md:px-12 pb-24" data-testid="growers-grid-section">
        {loading ? (
          <div className="text-center py-24 font-serif italic text-[var(--bloom-ink-muted)]">Loading…</div>
        ) : filtered.length === 0 ? (
          <div className="bloom-card p-14 text-center" data-testid="growers-empty">
            <Sparkles className="mx-auto mb-3 text-[var(--bloom-ink-muted)]" strokeWidth={1.5} />
            <h3 className="font-serif text-2xl mb-2">No growers in this region yet.</h3>
            <p className="font-serif italic text-[var(--bloom-ink-soft)] max-w-md mx-auto mb-6">
              We're carefully accepting Founding Growers one region at a time. Perhaps your farm is next?
            </p>
            <Link to="/become-a-grower" className="bloom-btn bloom-btn-primary">Become a grower</Link>
          </div>
        ) : (
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-10">
            {filtered.map((g) => (
              <article key={g.id} className="group" data-testid={`grower-card-${g.id}`}>
                <div className="aspect-[4/5] overflow-hidden bg-[var(--bloom-surface)] border border-[var(--bloom-border)] mb-5">
                  {g.photo ? (
                    <img src={g.photo} alt={g.farm_name} className="w-full h-full object-cover transition duration-500 group-hover:scale-[1.02]" />
                  ) : (
                    <div className="w-full h-full flex items-center justify-center text-[var(--bloom-ink-muted)] italic font-serif p-6 text-center">{g.farm_name}</div>
                  )}
                </div>
                <div className="flex items-center gap-2 text-[10px] tracking-[0.25em] uppercase text-[var(--bloom-ink-muted)] mb-2">
                  <MapPin size={11} /> {g.town_city ? `${g.town_city}, ` : ""}{g.region || "Aotearoa"}
                  {g.is_active && <span className="ml-2 text-[var(--bloom-brand)]">✦ Active</span>}
                </div>
                <h3 className="font-serif text-3xl leading-tight mb-1">{g.farm_name || ""}</h3>
                <div className="font-serif italic text-base text-[var(--bloom-ink-soft)] mb-3">{g.name}</div>
                {g.vision && <p className="font-serif italic text-sm text-[var(--bloom-ink)] leading-relaxed">"{g.vision}"</p>}
                {g.crops && g.crops.length > 0 && (
                  <div className="mt-3 flex flex-wrap gap-2">
                    {g.crops.map((c, i) => (
                      <span key={`${c}-${i}`} className="text-[10px] tracking-[0.15em] uppercase border border-[var(--bloom-border)] px-2 py-0.5">{c}</span>
                    ))}
                  </div>
                )}
              </article>
            ))}
          </div>
        )}
      </section>
      <PublicFooter />
    </div>
  );
}
