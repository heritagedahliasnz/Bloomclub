import React, { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import api from "@/lib/api";
import PublicHeader from "@/components/PublicHeader";
import PublicFooter from "@/components/PublicFooter";
import WaitlistForm from "@/components/WaitlistForm";
import { ArrowRight, MapPin, Sparkles } from "lucide-react";

export default function HomePage() {
  const [growers, setGrowers] = useState([]);
  const [territories, setTerritories] = useState(null);

  useEffect(() => {
    api.get("/public/growers").then(({ data }) => setGrowers(data.growers || []));
    api.get("/public/territories").then(({ data }) => setTerritories(data));
  }, []);

  const featuredGrowers = growers.slice(0, 3);
  const totalGrowers = growers.length;
  const totalWaitlist = territories?.total_waitlist || 0;
  const totalRegions = territories?.regions?.length || 0;

  return (
    <div className="min-h-screen" data-testid="home-page">
      <PublicHeader />

      {/* ===== HERO ===== */}
      <section className="relative overflow-hidden" data-testid="hero-section">
        <div className="absolute inset-0 pointer-events-none opacity-[0.06]" style={{
          backgroundImage: "radial-gradient(circle at 20% 20%, var(--bloom-brand) 0, transparent 40%), radial-gradient(circle at 80% 60%, var(--bloom-accent) 0, transparent 40%)",
        }} />
        <div className="max-w-7xl mx-auto px-6 md:px-12 pt-20 md:pt-32 pb-24 grid grid-cols-1 lg:grid-cols-12 gap-12 relative">
          <div className="lg:col-span-7">
            <div className="text-[10px] tracking-[0.35em] uppercase text-[var(--bloom-ink-muted)] mb-6 flex items-center gap-3">
              ✦ Bloom Club · Membership ✦
            </div>
            <h1 className="font-serif text-5xl md:text-7xl lg:text-8xl leading-[0.92]">
              A different way<br/>to do <em>flowers</em>.
            </h1>
            <p className="font-serif italic text-xl md:text-2xl text-[var(--bloom-ink-soft)] mt-8 max-w-2xl leading-relaxed">
              A small, considered subscription for people who love seasonal flowers,
              dahlias and the slow craft of growing — picked by independent farms in your own region.
            </p>
            <div className="mt-10 flex flex-wrap items-center gap-4">
              <Link to="/waitlist" className="bloom-btn bloom-btn-primary" data-testid="hero-waitlist">
                Join the Waitlist <ArrowRight size={14} />
              </Link>
              <Link to="/become-a-grower" className="bloom-btn bloom-btn-outline" data-testid="hero-grower">
                Become a Grower
              </Link>
            </div>
            <div className="mt-12 flex flex-wrap items-end gap-x-10 gap-y-5">
              <Stat value={totalWaitlist || "—"} label="on the waitlist" />
              <Stat value={totalRegions || "—"} label={totalRegions === 1 ? "region" : "regions"} />
              <Stat value={totalGrowers || "—"} label="growers in network" />
            </div>
          </div>

          <div className="lg:col-span-5 relative">
            <div className="bloom-card p-6 lg:translate-y-8" data-testid="hero-card">
              <img src="https://customer-assets.emergentagent.com/job_component-ship/artifacts/vd6ntw1m_Bloomclubtile-HQ.png" alt="Heritage Bloom Club Est 2026 — Growing beauty, sharing heritage" className="w-full object-contain mb-6" style={{ maxHeight: 420 }} />
              <h3 className="font-serif text-2xl leading-tight mb-3 text-center">
                Local <em>to</em> local. Seasonal <em>and</em> honest.
              </h3>
              <p className="font-serif italic text-base text-[var(--bloom-ink-soft)] leading-relaxed text-center mb-6">
                Every box reflects what's actually blooming in your region right now —
                flat-laid and unarranged, so you make something beautiful yourself.
              </p>
              <div className="text-center">
                <Link to="/how-it-works" className="bloom-btn bloom-btn-outline" data-testid="hero-howitworks">How it works</Link>
              </div>
            </div>
          </div>
        </div>
      </section>

      {/* ===== CHAPTER I — Why we do this ===== */}
      <Chapter num="I" title="Why we do this." subtitle="A different way to do flowers." testid="chapter-why">
        <div className="grid grid-cols-1 md:grid-cols-3 gap-10 mt-12">
          <Pillar n="I" title="Local to local"
            body="Local flower farms service their own communities. No long-haul shipping, fresher blooms." />
          <Pillar n="II" title="Creative + connected"
            body="Flat-laid and unarranged. You make something beautiful yourself, the way it used to be." />
          <Pillar n="III" title="Seasonal + honest"
            body="Every box reflects what's actually blooming in your region right now." />
        </div>
      </Chapter>

      {/* ===== MANIFESTO ===== */}
      <section className="bg-[var(--bloom-surface)] py-24" data-testid="manifesto-section">
        <div className="max-w-4xl mx-auto px-6 md:px-12 text-center">
          <div className="bloom-divider mb-6">✦ The Manifesto ✦</div>
          <h2 className="font-serif text-4xl md:text-5xl leading-tight mb-10 italic">
            "The Heritage Bloom Club isn't just a flower subscription. It's a way of reconnecting people with local flower farms."
          </h2>
          <div className="space-y-6 font-serif text-lg text-[var(--bloom-ink-soft)] leading-[1.85] text-left max-w-3xl mx-auto">
            <p>
              Customers sign up to receive a seasonal bloom box filled with freshly picked dahlias and
              complementary flowers, all grown by farmers in their own region. The flowers arrive
              flat-laid and unarranged, allowing customers to create something beautiful themselves at home —
              part flower delivery, part creative experience, part connection to the seasons.
            </p>
            <p>
              What makes the idea unique is that it doesn't rely on flowers being shipped around the country.
              Local flower farms service their own communities. Heritage Dahlias handles the brand, customer
              experience and subscriptions, while participating growers harvest, pack and deliver from their own farms.
            </p>
            <p className="italic">
              Local flowers, grown by local people, delivered fresh, and enjoyed in a way that brings a little
              creativity and beauty into everyday life.
            </p>
          </div>
        </div>
      </section>

      {/* ===== GROWERS PREVIEW ===== */}
      {featuredGrowers.length > 0 && (
        <Chapter num="II" title="Our growers." subtitle="A small network of independent farms across Aotearoa." testid="chapter-growers">
          <div className="grid grid-cols-1 md:grid-cols-3 gap-8 mt-12">
            {featuredGrowers.map((g) => (
              <GrowerCardMini key={g.id} grower={g} />
            ))}
          </div>
          <div className="mt-12 text-center">
            <Link to="/growers" className="bloom-btn bloom-btn-outline" data-testid="see-all-growers">
              Meet all growers <ArrowRight size={14} />
            </Link>
          </div>
        </Chapter>
      )}

      {/* ===== WAITLIST ===== */}
      <Chapter num="III" title="Join the waitlist." subtitle="Summer 2027 subscriptions open soon." testid="chapter-waitlist">
        <p className="font-serif italic text-lg text-[var(--bloom-ink-soft)] mt-3 max-w-2xl">
          Pop your details below and we'll let you know the moment your area opens up. Boxes are limited per region.
        </p>
        <div className="mt-10">
          <WaitlistForm />
        </div>
      </Chapter>

      {/* ===== GROW WITH US ===== */}
      <section className="bg-[var(--bloom-ink)] text-[var(--bloom-bg)] py-24" data-testid="growers-cta-section">
        <div className="max-w-7xl mx-auto px-6 md:px-12 grid grid-cols-1 lg:grid-cols-12 gap-12">
          <div className="lg:col-span-5">
            <div className="text-[10px] tracking-[0.3em] uppercase text-[var(--bloom-bg)]/50 mb-4">
              ✦ Chapter IV · For growers ✦
            </div>
            <h2 className="font-serif text-5xl md:text-6xl leading-[0.95]">
              Grow <em>with</em> us.
            </h2>
            <p className="font-serif italic text-xl text-[var(--bloom-bg)]/70 mt-6 max-w-md leading-relaxed">
              Heritage handles the brand, customer experience and subscriptions. You harvest, pack and deliver
              in your own region — and get paid for it.
            </p>
            <div className="mt-8 flex flex-wrap gap-3">
              <Link to="/become-a-grower" className="bloom-btn bloom-btn-primary" data-testid="growers-cta-apply">
                Apply to become a grower <ArrowRight size={14} />
              </Link>
              <Link to="/login" className="bloom-btn bloom-btn-ghost text-[var(--bloom-bg)] border border-[var(--bloom-bg)]/30" data-testid="growers-cta-signin">
                Existing grower sign in
              </Link>
            </div>
          </div>

          <div className="lg:col-span-7 grid grid-cols-1 md:grid-cols-3 gap-6">
            <DarkPillar title="Starter package"
              body="Every approved grower receives a starter package with packaging, promotional materials for your farm, and our guide to how we do things." />
            <DarkPillar title="No buy-in. No scheme."
              body="This isn't franchising. You operate as an independent contractor — your income, your tax, your GST. We bring the customers and the brand." />
            <DarkPillar title="Run by you, your way"
              body="You set the area you service, your delivery days, and your prices. Your customers will choose you from the list." />
          </div>
        </div>
      </section>

      {/* ===== CLOSING ===== */}
      <section className="py-32 text-center" data-testid="closing-section">
        <div className="max-w-3xl mx-auto px-6 md:px-12">
          <Sparkles className="mx-auto mb-6 text-[var(--bloom-brand)]" strokeWidth={1.2} size={36} />
          <h2 className="font-serif text-4xl md:text-5xl leading-tight mb-6 italic">
            One season. One region. One bloom box at a time.
          </h2>
          <p className="font-serif italic text-lg text-[var(--bloom-ink-soft)] max-w-xl mx-auto">
            We're building this carefully — together, slowly, beautifully.
          </p>
        </div>
      </section>

      <PublicFooter />
    </div>
  );
}

// ---------- small atoms ----------
function Stat({ value, label }) {
  return (
    <div className="border-l-2 border-[var(--bloom-brand)] pl-4">
      <div className="font-serif text-4xl md:text-5xl">{value}</div>
      <div className="text-[10px] tracking-[0.25em] uppercase text-[var(--bloom-ink-muted)] mt-1">{label}</div>
    </div>
  );
}

function Chapter({ num, title, subtitle, children, testid }) {
  return (
    <section className="max-w-7xl mx-auto px-6 md:px-12 py-24 md:py-28" data-testid={testid}>
      <div className="bloom-divider mb-6">✦ Chapter {num} ✦</div>
      <h2 className="font-serif text-4xl md:text-6xl leading-[0.95] max-w-3xl">{title}</h2>
      {subtitle && <p className="font-serif italic text-xl text-[var(--bloom-ink-soft)] mt-5 max-w-2xl">{subtitle}</p>}
      {children}
    </section>
  );
}

function Pillar({ n, title, body }) {
  return (
    <div className="border-l-2 border-[var(--bloom-brand)] pl-6">
      <div className="font-serif italic text-2xl text-[var(--bloom-brand)] mb-3">{n}</div>
      <h3 className="font-serif text-2xl leading-tight mb-3">{title}</h3>
      <p className="font-serif text-base text-[var(--bloom-ink-soft)] leading-relaxed">{body}</p>
    </div>
  );
}

function DarkPillar({ title, body }) {
  return (
    <div className="border-l border-[var(--bloom-bg)]/20 pl-5">
      <h4 className="font-serif text-2xl leading-tight mb-3">{title}</h4>
      <p className="font-serif text-sm text-[var(--bloom-bg)]/70 leading-relaxed italic">{body}</p>
    </div>
  );
}

function GrowerCardMini({ grower }) {
  return (
    <Link to="/growers" className="block group" data-testid={`grower-mini-${grower.id}`}>
      <div className="aspect-[4/5] overflow-hidden bg-[var(--bloom-surface)] border border-[var(--bloom-border)]">
        {grower.photo ? (
          <img src={grower.photo} alt={grower.farm_name} className="w-full h-full object-cover group-hover:scale-[1.02] transition duration-500" />
        ) : (
          <div className="w-full h-full flex items-center justify-center text-[var(--bloom-ink-muted)] italic font-serif">{grower.farm_name}</div>
        )}
      </div>
      <div className="mt-4">
        <div className="flex items-center gap-2 text-[10px] tracking-[0.2em] uppercase text-[var(--bloom-ink-muted)] mb-1">
          <MapPin size={11} /> {grower.region || "—"}
        </div>
        <div className="font-serif text-2xl leading-tight">{grower.farm_name}</div>
        <div className="font-serif italic text-sm text-[var(--bloom-ink-soft)] mt-1">{grower.name}</div>
      </div>
    </Link>
  );
}
