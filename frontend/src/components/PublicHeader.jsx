import React, { useState } from "react";
import { Link, useLocation } from "react-router-dom";
import { Menu, X } from "lucide-react";
import { BRAND_ASSETS } from "@/lib/brandAssets";

const NAV = [
  { to: "/", label: "The Club" },
  { to: "/how-it-works", label: "How It Works" },
  { to: "/growers", label: "Meet the Growers" },
  { to: "/territories", label: "Territory Map" },
  { to: "/become-a-grower", label: "Become a Grower" },
  { to: "/about", label: "About" },
];

export default function PublicHeader() {
  const loc = useLocation();
  const [open, setOpen] = useState(false);

  return (
    <header className="border-b border-[var(--bloom-border)] bg-[var(--bloom-bg)] sticky top-0 z-40" data-testid="public-header">
      <div className="max-w-7xl mx-auto px-6 md:px-12 py-5 flex items-center justify-between gap-6">
        <Link to="/" className="flex items-center gap-3" data-testid="public-logo">
          <img src={BRAND_ASSETS.logo_circle} alt="Heritage Bloom Club" className="w-12 h-12 object-contain" />
          <div>
            <div className="font-serif text-lg leading-tight">Heritage Bloom Club</div>
            <div className="text-[9px] tracking-[0.3em] uppercase text-[var(--bloom-ink-muted)]">Founded by Heritage Dahlias · Est 2026</div>
          </div>
        </Link>

        <nav className="hidden lg:flex items-center gap-1" data-testid="public-nav">
          {NAV.map((n) => {
            const active = n.to === "/" ? loc.pathname === "/" : loc.pathname.startsWith(n.to);
            return (
              <Link
                key={n.to}
                to={n.to}
                className={`px-3 py-2 text-[11px] tracking-[0.18em] uppercase transition hover:text-[var(--bloom-ink)] ${
                  active ? "text-[var(--bloom-ink)] border-b border-[var(--bloom-brand)]" : "text-[var(--bloom-ink-muted)]"
                }`}
                data-testid={`nav-${n.to.replace("/", "") || "home"}`}
              >
                {n.label}
              </Link>
            );
          })}
        </nav>

        <div className="flex items-center gap-2">
          <Link to="/waitlist" className="bloom-btn bloom-btn-primary hidden sm:inline-flex" data-testid="header-waitlist-cta">
            Join the Waitlist
          </Link>
          <Link to="/login" className="bloom-btn bloom-btn-ghost hidden sm:inline-flex" data-testid="header-grower-signin">
            Grower Sign In
          </Link>
          <button className="lg:hidden bloom-btn bloom-btn-ghost" onClick={() => setOpen((v) => !v)} data-testid="mobile-menu-toggle">
            {open ? <X size={16} /> : <Menu size={16} />}
          </button>
        </div>
      </div>

      {open && (
        <div className="lg:hidden border-t border-[var(--bloom-border)] bg-[var(--bloom-bg)]" data-testid="mobile-nav">
          <div className="max-w-7xl mx-auto px-6 py-4 flex flex-col gap-1">
            {NAV.map((n) => (
              <Link
                key={n.to}
                to={n.to}
                onClick={() => setOpen(false)}
                className="px-2 py-2 text-sm tracking-[0.1em] uppercase text-[var(--bloom-ink)]"
              >
                {n.label}
              </Link>
            ))}
            <div className="flex gap-2 mt-3">
              <Link to="/waitlist" onClick={() => setOpen(false)} className="bloom-btn bloom-btn-primary flex-1 justify-center">Waitlist</Link>
              <Link to="/login" onClick={() => setOpen(false)} className="bloom-btn bloom-btn-outline flex-1 justify-center">Grower Sign In</Link>
            </div>
          </div>
        </div>
      )}
    </header>
  );
}
