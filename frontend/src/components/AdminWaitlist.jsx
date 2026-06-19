import React, { useEffect, useState } from "react";
import api from "@/lib/api";
import { Download, Mail } from "lucide-react";

export default function AdminWaitlist() {
  const [entries, setEntries] = useState([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    (async () => {
      const { data } = await api.get("/admin/waitlist");
      setEntries(data.entries || []);
      setLoading(false);
    })();
  }, []);

  const exportCsv = () => {
    const url = `${api.defaults.baseURL}/admin/waitlist/export.csv`;
    window.open(url, "_blank");
  };

  return (
    <div className="mt-16" data-testid="admin-waitlist">
      <div className="flex items-end justify-between mb-8 flex-wrap gap-3">
        <div>
          <div className="bloom-label mb-2">Public Bloom Club</div>
          <h2 className="font-serif text-3xl">Subscriber Waitlist</h2>
          <p className="text-sm text-[var(--bloom-ink-muted)] font-serif italic mt-1">{entries.length} {entries.length === 1 ? "person" : "people"} waiting</p>
        </div>
        <button onClick={exportCsv} className="bloom-btn bloom-btn-outline" data-testid="export-waitlist-btn">
          <Download size={14} /> Export CSV
        </button>
      </div>
      {loading ? (
        <div className="text-center py-12 font-serif italic text-[var(--bloom-ink-muted)]">Loading…</div>
      ) : entries.length === 0 ? (
        <div className="bloom-card p-12 text-center font-serif italic text-[var(--bloom-ink-muted)]">No one on the waitlist yet.</div>
      ) : (
        <div className="border border-[var(--bloom-border)] overflow-x-auto" data-testid="admin-waitlist-table">
          <table className="w-full text-sm">
            <thead className="bg-[var(--bloom-surface)] text-left">
              <tr>
                <Th>Joined</Th><Th>Name</Th><Th>Email</Th><Th>Region</Th><Th>Box</Th><Th>Cadence</Th><Th>Notes</Th>
              </tr>
            </thead>
            <tbody>
              {entries.map((e) => (
                <tr key={e.id} className="border-t border-[var(--bloom-border)]">
                  <Td><span className="text-xs">{new Date(e.created_at).toLocaleDateString()}</span></Td>
                  <Td><div className="font-serif">{e.name}</div></Td>
                  <Td><a href={`mailto:${e.email}`} className="inline-flex items-center gap-1 underline"><Mail size={11} /> {e.email}</a></Td>
                  <Td>{e.region || <em className="text-[var(--bloom-ink-muted)]">—</em>}</Td>
                  <Td className="capitalize">{e.box_size || "—"}</Td>
                  <Td className="capitalize">{e.frequency || "—"}</Td>
                  <Td><span className="text-xs italic">{e.notes || ""}</span></Td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}

function Th({ children }) { return <th className="px-4 py-3 text-[10px] tracking-[0.2em] uppercase text-[var(--bloom-ink-muted)] font-medium">{children}</th>; }
function Td({ children, className = "" }) { return <td className={`px-4 py-3 align-top ${className}`}>{children}</td>; }
