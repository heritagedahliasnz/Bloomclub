import React, { useEffect, useState } from "react";
import api from "@/lib/api";
import { Mail, AlertCircle, Inbox } from "lucide-react";

const TEMPLATE_LABELS = {
  subscriber_welcome: "Subscriber welcome",
  balance_paid: "Balance paid",
  subscription_cancelled_admin: "Cancellation alert (admin)",
};

export default function ConsoleEmailOutbox() {
  const [emails, setEmails] = useState([]);
  const [counts, setCounts] = useState({});
  const [loading, setLoading] = useState(true);
  const [statusFilter, setStatusFilter] = useState("");

  const load = async () => {
    setLoading(true);
    const { data } = await api.get(`/admin/email-outbox${statusFilter ? `?status=${statusFilter}` : ""}`);
    setEmails(data.emails || []);
    setCounts(data.counts || {});
    setLoading(false);
  };
  useEffect(() => { load(); }, [statusFilter]);

  return (
    <div data-testid="console-email-outbox">
      <div className="mb-8">
        <div className="bloom-divider mb-4 text-left">✦ Email Outbox ✦</div>
        <h1 className="font-serif text-5xl">Outgoing notifications</h1>
        <p className="font-serif italic text-[var(--bloom-ink-soft)] mt-2">
          Every transactional email queued for delivery. They&rsquo;ll send the moment we plug in a provider.
        </p>
      </div>

      <div className="bloom-card p-5 mb-6 border-l-4 border-[var(--bloom-warning)] flex items-start gap-3">
        <AlertCircle className="text-[var(--bloom-warning)] flex-shrink-0 mt-0.5" size={18} />
        <div>
          <div className="font-serif text-base">No email provider connected yet</div>
          <div className="font-serif italic text-sm text-[var(--bloom-ink-soft)] mt-1">
            Emails are queued safely in the database. When you&rsquo;re ready, drop a SendGrid API key into the backend env and these will all flush automatically.
          </div>
        </div>
      </div>

      <div className="flex items-center gap-3 mb-6 flex-wrap">
        {[
          ["", "All", emails.length],
          ["queued", "Queued", counts.queued || 0],
          ["sent", "Sent", counts.sent || 0],
          ["failed", "Failed", counts.failed || 0],
        ].map(([v, label, n]) => (
          <button
            key={label}
            onClick={() => setStatusFilter(v)}
            className={`px-4 py-2 text-[10px] tracking-[0.2em] uppercase transition border ${
              statusFilter === v
                ? "bg-[var(--bloom-ink)] text-[#FAF4FA] border-[var(--bloom-ink)]"
                : "bg-transparent text-[var(--bloom-ink-soft)] border-[var(--bloom-border)] hover:text-[var(--bloom-ink)]"
            }`}
            style={{ borderRadius: 999 }}
            data-testid={`outbox-filter-${v || "all"}`}
          >
            {label} ({n})
          </button>
        ))}
      </div>

      {loading ? (
        <div className="font-serif italic text-[var(--bloom-ink-muted)] py-20 text-center">Loading…</div>
      ) : emails.length === 0 ? (
        <div className="bloom-card p-12 text-center">
          <Inbox className="mx-auto text-[var(--bloom-ink-muted)] mb-3" size={32} strokeWidth={1.2} />
          <div className="font-serif text-xl">No emails yet.</div>
          <div className="font-serif italic text-sm text-[var(--bloom-ink-soft)] mt-1">Queued messages will appear here.</div>
        </div>
      ) : (
        <div className="bloom-card overflow-hidden">
          <table className="w-full">
            <thead className="border-b border-[var(--bloom-border)]">
              <tr className="text-left text-[10px] tracking-[0.18em] uppercase text-[var(--bloom-ink-muted)]">
                <th className="px-4 py-3">Date</th>
                <th className="px-4 py-3">To</th>
                <th className="px-4 py-3">Template</th>
                <th className="px-4 py-3">Status</th>
              </tr>
            </thead>
            <tbody>
              {emails.map((e) => (
                <tr key={e.id} className="border-b border-[var(--bloom-border)]/40" data-testid={`outbox-${e.id}`}>
                  <td className="px-4 py-3 font-serif text-sm">{new Date(e.created_at).toLocaleString("en-NZ")}</td>
                  <td className="px-4 py-3 font-serif text-sm">{e.to_email}</td>
                  <td className="px-4 py-3 font-serif text-sm">{TEMPLATE_LABELS[e.template] || e.template}</td>
                  <td className="px-4 py-3">
                    <span className={`inline-flex px-2.5 py-1 text-[9px] tracking-[0.2em] uppercase ${
                      e.status === "sent" ? "bg-[var(--bloom-ink)] text-[#FAF4FA]" :
                      e.status === "failed" ? "bg-[var(--bloom-accent)]/15 text-[var(--bloom-accent)]" :
                      "bg-[var(--bloom-surface)] text-[var(--bloom-ink-soft)]"
                    }`} style={{ borderRadius: 999 }}>
                      {e.status}
                    </span>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
