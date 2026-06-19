import React, { useMemo, useState } from "react";
import { Sprout, TrendingUp, Award } from "lucide-react";

const PER_BOX = 45;
const FORTNIGHTS_PER_YEAR = 26;

const BONUS_TIERS = [
  { subs: 25, bonus: 1500 },
  { subs: 50, bonus: 3500 },
  { subs: 75, bonus: 6000 },
  { subs: 100, bonus: 10000 },
];

export default function RevenueCalculator() {
  const [subs, setSubs] = useState(25);
  const [year, setYear] = useState(1);

  const split = year === 1 ? 0.6 : 0.7;

  const numbers = useMemo(() => {
    const grossPerFortnight = subs * PER_BOX;
    const growerPerFortnight = grossPerFortnight * split;
    const growerPerYear = growerPerFortnight * FORTNIGHTS_PER_YEAR;
    const heritagePerYear = grossPerFortnight * (1 - split) * FORTNIGHTS_PER_YEAR;
    // bonus = highest tier reached
    const bonus = BONUS_TIERS.reduce((acc, t) => (subs >= t.subs ? t.bonus : acc), 0);
    return {
      grossPerFortnight,
      growerPerFortnight,
      growerPerYear,
      heritagePerYear,
      bonus,
      totalWithBonus: growerPerYear + bonus,
    };
  }, [subs, split]);

  const fmt = (n) => `$${n.toLocaleString("en-NZ", { maximumFractionDigits: 0 })}`;

  return (
    <div className="bloom-card p-8 md:p-10" data-testid="revenue-calculator">
      <div className="flex items-center gap-3 mb-8">
        <Sprout className="text-[var(--bloom-brand)]" strokeWidth={1.5} />
        <h3 className="font-serif text-2xl">Revenue Calculator</h3>
      </div>
      <p className="text-sm text-[var(--bloom-ink-soft)] mb-10 max-w-xl">
        Estimate what the Bloom Club could mean for your farm. Drag the slider to model
        different subscriber volumes — and toggle between your Year One split (60/40) and
        the enhanced Founding Grower split from Year Two onwards (70/30). Performance
        bonuses are included automatically.
      </p>

      <div className="grid md:grid-cols-2 gap-12">
        {/* Inputs */}
        <div>
          <div className="mb-8">
            <div className="flex items-baseline justify-between mb-3">
              <span className="bloom-label">Subscribers</span>
              <span className="font-serif text-4xl" data-testid="calc-sub-count">{subs}</span>
            </div>
            <input
              type="range"
              min="10"
              max="100"
              step="5"
              value={subs}
              onChange={(e) => setSubs(parseInt(e.target.value, 10))}
              className="bloom-slider"
              data-testid="calc-sub-slider"
            />
            <div className="flex justify-between text-[10px] tracking-[0.2em] uppercase text-[var(--bloom-ink-muted)] mt-2">
              <span>10</span><span>25</span><span>50</span><span>75</span><span>100</span>
            </div>
          </div>

          <div>
            <span className="bloom-label block mb-2">Revenue Year</span>
            <div className="inline-flex border border-[var(--bloom-border)]">
              <button
                onClick={() => setYear(1)}
                className={`px-4 py-2 text-xs tracking-[0.15em] uppercase transition ${year === 1 ? "bg-[var(--bloom-ink)] text-[var(--bloom-bg)]" : "text-[var(--bloom-ink-soft)]"}`}
                data-testid="calc-year-1-btn"
              >
                Year 1 · 60/40
              </button>
              <button
                onClick={() => setYear(2)}
                className={`px-4 py-2 text-xs tracking-[0.15em] uppercase border-l border-[var(--bloom-border)] transition ${year === 2 ? "bg-[var(--bloom-ink)] text-[var(--bloom-bg)]" : "text-[var(--bloom-ink-soft)]"}`}
                data-testid="calc-year-2-btn"
              >
                Year 2+ · 70/30
              </button>
            </div>
          </div>

          {/* Bonus tiers */}
          <div className="mt-10">
            <span className="bloom-label block mb-3">Performance Bonus Tiers</span>
            <div className="space-y-1.5 text-xs">
              {BONUS_TIERS.map((t) => {
                const hit = subs >= t.subs;
                return (
                  <div key={t.subs} className={`flex items-center gap-3 ${hit ? "text-[var(--bloom-brand)]" : "text-[var(--bloom-ink-muted)]"}`}>
                    <Award size={12} strokeWidth={1.5} className={hit ? "" : "opacity-40"} />
                    <span className="flex-1">{t.subs}+ active subscribers</span>
                    <span className="font-serif text-base">{fmt(t.bonus)}</span>
                  </div>
                );
              })}
            </div>
          </div>
        </div>

        {/* Output */}
        <div className="space-y-6">
          <Row label="Gross per fortnight" value={fmt(numbers.grossPerFortnight)} subtle />
          <Row label="Your share per fortnight" value={fmt(numbers.growerPerFortnight)} />
          <Row label="Subscription revenue / year" value={fmt(numbers.growerPerYear)} />
          <Row label="Performance bonus" value={numbers.bonus > 0 ? `+ ${fmt(numbers.bonus)}` : "—"} subtle={numbers.bonus === 0} />
          <div className="border-t border-[var(--bloom-border)] pt-6">
            <Row label="Estimated annual total" value={fmt(numbers.totalWithBonus)} hero testid="calc-annual-revenue" />
          </div>
          <div className="flex items-center gap-2 text-xs text-[var(--bloom-ink-muted)] mt-4">
            <TrendingUp size={12} />
            Heritage retains {fmt(numbers.heritagePerYear)}/yr (marketing, platform, subscriber acquisition).
          </div>
        </div>
      </div>

      <p className="text-[11px] text-[var(--bloom-ink-muted)] mt-8 italic font-serif">
        Estimate only. Assumes $45 per Bloom Box, 26 fortnightly deliveries per year.
        Actual revenue depends on retention, quality scores and seasonal availability.
        Bonus paid in cash at season end against active subscriber count.
      </p>
    </div>
  );
}

function Row({ label, value, hero, subtle, testid }) {
  return (
    <div className="flex items-baseline justify-between" data-testid={testid}>
      <span className={`bloom-label ${subtle ? "opacity-70" : ""}`}>{label}</span>
      <span className={`font-serif ${hero ? "text-4xl text-[var(--bloom-brand)]" : "text-2xl text-[var(--bloom-ink)]"} ${subtle ? "opacity-70" : ""}`}>
        {value}
      </span>
    </div>
  );
}
