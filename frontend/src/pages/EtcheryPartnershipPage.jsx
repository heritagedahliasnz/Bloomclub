import React from "react";
import { Link } from "react-router-dom";
import PublicHeader from "@/components/PublicHeader";
import PublicFooter from "@/components/PublicFooter";
import { ExternalLink, LogIn, Sparkles, Mail, Hammer, Lightbulb, Box } from "lucide-react";

const ETCHERY_URL = "https://theetcheryco.nz/";

export default function EtcheryPartnershipPage() {
  return (
    <div className="club-theme min-h-screen" data-testid="etchery-partnership-page">
      <PublicHeader />

      {/* HERO */}
      <section className="max-w-5xl mx-auto px-6 md:px-12 pt-20 pb-12 text-center" data-testid="etchery-hero">
        <div className="bloom-divider mb-6">✦ A Bloom Club Partnership ✦</div>
        <div className="flex justify-center mb-8">
          <img
            src="/etchery-logo.webp"
            alt="The Etchery & Co"
            className="w-56 md:w-72 object-contain"
            data-testid="etchery-logo"
          />
        </div>
        <h1 className="font-serif text-5xl md:text-7xl leading-[0.95] max-w-3xl mx-auto">
          A maker, a flower club, <em className="italic">and an idea.</em>
        </h1>
        <p className="font-serif italic text-xl text-[var(--bloom-ink-soft)] mt-6 max-w-2xl mx-auto">
          The Etchery &amp; Co is our trusted partner, hand-making every plant tag and watering block that goes out with the Heritage Bloom Club.
        </p>

        <div className="mt-10 flex flex-col sm:flex-row gap-3 justify-center">
          <a
            href={ETCHERY_URL}
            target="_blank"
            rel="noreferrer"
            className="bloom-btn bloom-btn-primary"
            data-testid="etchery-website-cta"
          >
            <ExternalLink size={14} /> Visit The Etchery &amp; Co
          </a>
          <Link to="/login" state={{ etchery: true }} className="bloom-btn bloom-btn-outline" data-testid="etchery-signin-cta">
            <LogIn size={14} /> Etchery sign in
          </Link>
        </div>
      </section>

      {/* DIVIDER */}
      <div className="flex justify-center mb-8" data-testid="etchery-divider">
        <div className="club-flower-divider max-w-sm"><span>✦</span></div>
      </div>

      {/* THE PARTNERSHIP */}
      <section className="max-w-4xl mx-auto px-6 md:px-12 py-12" data-testid="etchery-about">
        <div className="bloom-label mb-3 text-center">✦ The partnership ✦</div>
        <h2 className="font-serif italic text-3xl md:text-4xl text-center mb-10">Why we work together.</h2>

        <div className="space-y-6 font-serif text-lg text-[var(--bloom-ink-soft)] leading-[1.85]">
          <p>
            Every Heritage Bloom Club box leaves the farm with a small etched plant tag, a hand-built watering block, and a handful of other small, considered things. None of that happens without The Etchery &amp; Co.
          </p>
          <p>
            Hannah and her team don&rsquo;t just make products, they solve problems. From mechanical parts and workshop solutions to clever hacks that make everyday life easier, if it can be designed and made, they&rsquo;re keen to give it a go.
          </p>
          <p className="italic text-center text-[var(--bloom-ink)]">
            Useful, well-made items at affordable prices, made right here in Aotearoa.
          </p>
        </div>
      </section>

      {/* WHAT THEY DO */}
      <section className="max-w-6xl mx-auto px-6 md:px-12 py-12" data-testid="etchery-what">
        <div className="text-center mb-12">
          <div className="bloom-label mb-3">✦ What they do ✦</div>
          <h2 className="font-serif italic text-3xl md:text-4xl">Got an idea? That&rsquo;s their favourite starting point.</h2>
        </div>
        <div className="grid grid-cols-1 md:grid-cols-3 gap-8">
          <Pillar icon={Lightbulb} title="From a sketch or a photo" body="A rough idea, a Pinterest find, a broken part you need replaced. They start where you start." />
          <Pillar icon={Hammer} title="From workshop to home" body="Mechanical parts, custom fixtures, workshop solutions and small batch production for makers and small brands." />
          <Pillar icon={Box} title="Coming soon" body="Laser cutting and engraving, opening the door to even more materials, finishes and personalised creations." />
        </div>
      </section>

      {/* QUOTE STRIP */}
      <section className="py-16" data-testid="etchery-quote">
        <div className="max-w-3xl mx-auto px-6 md:px-12 text-center">
          <Sparkles className="mx-auto mb-6 text-[var(--bloom-accent)]" strokeWidth={1.2} size={28} />
          <blockquote className="font-serif italic text-2xl md:text-3xl leading-[1.3] text-[var(--bloom-ink)]">
            &ldquo;We&rsquo;re always open to new projects and love a challenge. So don&rsquo;t overthink it. Send us a message and let&rsquo;s see what we can create together.&rdquo;
          </blockquote>
          <div className="mt-6 text-[10px] tracking-[0.3em] uppercase text-[var(--bloom-ink-muted)]">
            ✦ The Etchery &amp; Co ✦
          </div>
        </div>
      </section>

      {/* CTAs */}
      <section className="max-w-5xl mx-auto px-6 md:px-12 pb-24" data-testid="etchery-ctas">
        <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
          <div className="bloom-card p-8 flex flex-col">
            <div className="bloom-label mb-3">For customers</div>
            <h3 className="font-serif text-3xl mb-3">Visit the shop</h3>
            <p className="font-serif italic text-base text-[var(--bloom-ink-soft)] mb-6 flex-1">
              Browse what The Etchery has already brought to life, or send them your own idea. From image to real life, they&rsquo;ll work with you to make it happen.
            </p>
            <a href={ETCHERY_URL} target="_blank" rel="noreferrer" className="bloom-btn bloom-btn-primary justify-center" data-testid="etchery-shop-cta">
              <ExternalLink size={14} /> theetcheryco.nz
            </a>
          </div>

          <div className="bloom-card p-8 flex flex-col">
            <div className="bloom-label mb-3">For Hannah</div>
            <h3 className="font-serif text-3xl mb-3">Etchery sign in</h3>
            <p className="font-serif italic text-base text-[var(--bloom-ink-soft)] mb-6 flex-1">
              The partnership console, with tag products, orders, watering block development and shared notes. Everything we&rsquo;re building together, in one place.
            </p>
            <Link to="/login" state={{ etchery: true }} className="bloom-btn bloom-btn-outline justify-center" data-testid="etchery-portal-cta">
              <LogIn size={14} /> Sign in to the partnership console
            </Link>
            <div className="mt-4 text-xs text-[var(--bloom-ink-muted)] font-serif italic flex items-center gap-2">
              <Mail size={12} /> Lost your password? Email heritagebloomclub@gmail.com
            </div>
          </div>
        </div>
      </section>

      <PublicFooter />
    </div>
  );
}

function Pillar({ icon: Icon, title, body }) {
  return (
    <div className="text-center md:text-left">
      <Icon size={24} strokeWidth={1.4} className="mb-4 text-[var(--bloom-brand)] mx-auto md:mx-0" />
      <h3 className="font-serif text-2xl leading-tight mb-3">{title}</h3>
      <p className="font-serif text-base text-[var(--bloom-ink-soft)] leading-relaxed italic">{body}</p>
    </div>
  );
}
