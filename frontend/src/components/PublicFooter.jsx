import React from "react";
import { Link } from "react-router-dom";
import { Instagram, Mail } from "lucide-react";
import { BRAND_ASSETS } from "@/lib/brandAssets";

export default function PublicFooter() {
  return (
    <footer className="bg-[var(--bloom-ink)] text-[var(--bloom-bg)] mt-32" data-testid="public-footer">
      <div className="max-w-7xl mx-auto px-6 md:px-12 py-20 grid grid-cols-1 md:grid-cols-12 gap-12">
        <div className="md:col-span-5">
          <div className="text-[10px] tracking-[0.3em] uppercase text-[var(--bloom-bg)]/60 mb-3">
            ✦ Aotearoa New Zealand ✦
          </div>
          <div className="flex items-start gap-6">
            <img src={BRAND_ASSETS.logo_circle} alt="Heritage Bloom Club" className="w-24 h-24 object-contain flex-shrink-0" />
            <div>
              <h3 className="font-serif text-4xl md:text-5xl leading-[0.95]">
                An <em>heirloom</em><br/>flower society.
              </h3>
            </div>
          </div>
          <p className="font-serif italic text-lg text-[var(--bloom-bg)]/70 mt-6 max-w-md">
            Local flowers. Local farms. A small, considered way to bring the season home — built quietly, season after season.
          </p>
          <div className="mt-8 flex items-center gap-3">
            <a href="https://heritagedahlias.co.nz" target="_blank" rel="noreferrer" className="text-[10px] tracking-[0.25em] uppercase text-[var(--bloom-bg)]/60 hover:text-[var(--bloom-bg)]">
              ← Heritage Dahlias
            </a>
          </div>
        </div>

        <FooterCol title="The Club" links={[
          { to: "/how-it-works", label: "How it works" },
          { to: "/waitlist", label: "Join the waitlist" },
          { to: "/about", label: "Our manifesto" },
        ]} />

        <FooterCol title="Network" links={[
          { to: "/growers", label: "Meet the growers" },
          { to: "/territories", label: "Territory map" },
          { to: "/become-a-grower", label: "Become a grower" },
        ]} />

        <FooterCol title="Sign In" links={[
          { to: "/login", label: "Grower portal" },
          { to: "/register", label: "Begin application" },
        ]} contact={true} />
      </div>

      <div className="border-t border-[var(--bloom-bg)]/10">
        <div className="max-w-7xl mx-auto px-6 md:px-12 py-6 flex flex-col md:flex-row md:items-center justify-between gap-4">
          <div className="text-[10px] tracking-[0.25em] uppercase text-[var(--bloom-bg)]/40">
            © 2026 Heritage Dahlias NZ Ltd · Heritage Bloom Club
          </div>
          <div className="text-[10px] tracking-[0.25em] uppercase text-[var(--bloom-bg)]/40">
            Built with care in Aotearoa
          </div>
        </div>
      </div>
    </footer>
  );
}

function FooterCol({ title, links, contact }) {
  return (
    <div className="md:col-span-2">
      <div className="text-[10px] tracking-[0.25em] uppercase text-[var(--bloom-bg)]/40 mb-4">{title}</div>
      <ul className="space-y-2.5">
        {links.map((l) => (
          <li key={l.to}>
            <Link to={l.to} className="font-serif italic text-base hover:text-[var(--bloom-bg)]/70 transition">{l.label}</Link>
          </li>
        ))}
        {contact && (
          <li className="pt-4 flex items-center gap-3">
            <a href="mailto:hello@heritagedahlias.co.nz" className="text-[var(--bloom-bg)]/60 hover:text-[var(--bloom-bg)]"><Mail size={16} /></a>
            <a href="https://instagram.com/heritagedahlias" target="_blank" rel="noreferrer" className="text-[var(--bloom-bg)]/60 hover:text-[var(--bloom-bg)]"><Instagram size={16} /></a>
          </li>
        )}
      </ul>
    </div>
  );
}
