import React, { useState } from "react";
import { useAuth } from "@/context/AuthContext";
import { useNavigate } from "react-router-dom";
import { LayoutDashboard, Users, FileText, Mail, Map, Image, Settings, LogOut, ChevronRight, BadgeDollarSign, TestTube, Handshake } from "lucide-react";
import ConsoleOverview from "@/components/console/ConsoleOverview";
import ConsoleGrowers from "@/components/console/ConsoleGrowers";
import AdminApplications from "@/components/AdminApplications";
import ConsoleSubscribers from "@/components/console/ConsoleSubscribers";
import ConsoleSubscriptions from "@/components/console/ConsoleSubscriptions";
import ConsoleTerritory from "@/components/console/ConsoleTerritory";
import ConsoleMedia from "@/components/console/ConsoleMedia";
import ConsoleEmailOutbox from "@/components/console/ConsoleEmailOutbox";
import ConsoleEtchery from "@/components/console/ConsoleEtchery";
import ConsoleTesting from "@/components/console/ConsoleTesting";
import { BRAND_ASSETS } from "@/lib/brandAssets";

const SECTIONS = [
  { id: "overview", label: "Overview", icon: LayoutDashboard, component: ConsoleOverview },
  { id: "growers", label: "Growers", icon: Users, component: ConsoleGrowers },
  { id: "applications", label: "Applications", icon: FileText, component: AdminApplications },
  { id: "subscriptions", label: "Subscriptions", icon: BadgeDollarSign, component: ConsoleSubscriptions },
  { id: "subscribers", label: "Waitlist", icon: Mail, component: ConsoleSubscribers },
  { id: "territory", label: "Territory", icon: Map, component: ConsoleTerritory },
  { id: "etchery", label: "Etchery Partnership", icon: Handshake, component: ConsoleEtchery },
  { id: "media", label: "Media Library", icon: Image, component: ConsoleMedia },
  { id: "emails", label: "Email Outbox", icon: Mail, component: ConsoleEmailOutbox },
  { id: "testing", label: "Test Mode", icon: TestTube, component: ConsoleTesting },
];

export default function AdminPage() {
  const { user, logout } = useAuth();
  const navigate = useNavigate();
  const [active, setActive] = useState("overview");
  const Section = (SECTIONS.find((s) => s.id === active) || SECTIONS[0]).component;

  const onLogout = async () => {
    await logout();
    navigate("/");
  };

  return (
    <div className="club-theme min-h-screen flex" data-testid="club-console">
      {/* Sidebar */}
      <aside className="w-64 flex-shrink-0 border-r border-[var(--bloom-border)] bg-[var(--bloom-bg)] sticky top-0 self-start h-screen flex flex-col" data-testid="console-sidebar">
        <div className="p-6 border-b border-[var(--bloom-border)]">
          <button onClick={() => navigate("/")} className="flex items-center gap-3 w-full text-left" data-testid="console-home">
            <img src={BRAND_ASSETS.logo_circle} alt="" className="w-11 h-11 object-contain" />
            <div className="min-w-0">
              <div className="font-serif text-base leading-tight uppercase tracking-[0.04em]">The Club</div>
              <div className="font-serif italic text-sm leading-tight text-[var(--bloom-ink-soft)]">Console</div>
            </div>
          </button>
        </div>

        <nav className="flex-1 p-3" data-testid="console-nav">
          {SECTIONS.map((s) => {
            const Icon = s.icon;
            const isActive = s.id === active;
            return (
              <button
                key={s.id}
                onClick={() => setActive(s.id)}
                className={`w-full flex items-center justify-between gap-3 px-3 py-2.5 mb-1 transition ${
                  isActive
                    ? "bg-[var(--bloom-ink)] text-[#FAF4FA]"
                    : "text-[var(--bloom-ink-soft)] hover:bg-[var(--bloom-surface)] hover:text-[var(--bloom-ink)]"
                }`}
                style={{ borderRadius: 6 }}
                data-testid={`console-tab-${s.id}`}
              >
                <span className="flex items-center gap-3">
                  <Icon size={16} strokeWidth={1.5} />
                  <span className="font-serif text-base">{s.label}</span>
                </span>
                {isActive && <ChevronRight size={14} />}
              </button>
            );
          })}
        </nav>

        <div className="p-4 border-t border-[var(--bloom-border)]">
          <div className="px-2 mb-3">
            <div className="font-serif italic text-sm text-[var(--bloom-ink)]">{user?.name}</div>
            <div className="text-[10px] tracking-[0.2em] uppercase text-[var(--bloom-ink-muted)] mt-0.5">Administrator</div>
          </div>
          <button onClick={onLogout} className="w-full text-left flex items-center gap-2 px-3 py-2 text-sm text-[var(--bloom-ink-muted)] hover:text-[var(--bloom-ink)]" data-testid="console-logout">
            <LogOut size={14} /> Sign out
          </button>
        </div>
      </aside>

      {/* Main */}
      <main className="flex-1 min-w-0" data-testid="console-main">
        <div className="px-8 md:px-12 py-10">
          <Section />
        </div>
      </main>
    </div>
  );
}
