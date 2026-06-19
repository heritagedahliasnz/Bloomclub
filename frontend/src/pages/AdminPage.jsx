import React, { useEffect, useState } from "react";
import { useAuth } from "@/context/AuthContext";
import PortalHeader from "@/components/PortalHeader";
import AdminApplications from "@/components/AdminApplications";
import AdminWaitlist from "@/components/AdminWaitlist";
import api from "@/lib/api";
import { Check, ChevronRight, ChevronLeft } from "lucide-react";

export default function AdminPage() {
  const { user, logout } = useAuth();
  const [growers, setGrowers] = useState([]);
  const [selected, setSelected] = useState(null);
  const [detail, setDetail] = useState(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    (async () => {
      const { data } = await api.get("/admin/growers");
      setGrowers(data.growers);
      setLoading(false);
    })();
  }, []);

  const openDetail = async (userId) => {
    setSelected(userId);
    setDetail(null);
    const { data } = await api.get(`/admin/growers/${userId}`);
    setDetail(data);
  };

  const totalReadyForStage3 = growers.filter((g) => g.summary.stage3_unlocked).length;
  const totalKcPassed = growers.filter((g) => g.summary.knowledge_check_passed).length;

  return (
    <div className="min-h-screen">
      <PortalHeader user={user} onLogout={logout} />

      <div className="max-w-7xl mx-auto px-6 md:px-12 py-16" data-testid="admin-page">
        <div className="bloom-divider mb-6">✦ Administrator ✦</div>
        <h1 className="font-serif text-5xl md:text-6xl mb-3">Grower Pipeline</h1>
        <p className="font-serif italic text-lg text-[var(--bloom-ink-soft)] max-w-2xl mb-12">
          Every chapter read, document opened, and acknowledgement signed — recorded here.
        </p>

        {/* Stats */}
        <div className="grid grid-cols-2 md:grid-cols-4 gap-6 mb-16">
          <Stat label="Total Prospects" value={growers.length} testid="admin-stat-total" />
          <Stat label="Knowledge Check Passed" value={totalKcPassed} testid="admin-stat-kc" />
          <Stat label="Ready For Stage 3" value={totalReadyForStage3} accent testid="admin-stat-ready" />
          <Stat
            label="Founding Spots Remaining"
            value={Math.max(0, 25 - totalReadyForStage3)}
            testid="admin-stat-remaining"
          />
        </div>

        {/* Table */}
        {loading ? (
          <div className="text-center text-[var(--bloom-ink-muted)] py-24 font-serif italic">Loading…</div>
        ) : growers.length === 0 ? (
          <div className="text-center text-[var(--bloom-ink-muted)] py-24 font-serif italic" data-testid="admin-empty">
            No prospective growers yet. As soon as someone registers, they will appear here.
          </div>
        ) : (
          <div className="border border-[var(--bloom-border)] overflow-hidden" data-testid="admin-growers-table">
            <table className="w-full text-sm">
              <thead className="bg-[var(--bloom-surface)] text-left">
                <tr>
                  <Th>Grower</Th>
                  <Th>Region</Th>
                  <Th>Chapters</Th>
                  <Th>Docs</Th>
                  <Th>Time</Th>
                  <Th>KC Score</Th>
                  <Th>Stage 3</Th>
                  <Th>—</Th>
                </tr>
              </thead>
              <tbody>
                {growers.map((g) => {
                  const s = g.summary;
                  const isSelected = selected === g.user.id;
                  return (
                    <tr
                      key={g.user.id}
                      onClick={() => openDetail(g.user.id)}
                      className={`border-t border-[var(--bloom-border)] cursor-pointer transition ${isSelected ? "bg-[var(--bloom-surface)]" : "hover:bg-[var(--bloom-surface)]"}`}
                      data-testid={`admin-grower-row-${g.user.id}`}
                    >
                      <Td>
                        <div className="font-serif text-base">{g.user.name}</div>
                        <div className="text-xs text-[var(--bloom-ink-muted)]">{g.user.email}</div>
                        {g.user.farm_name && <div className="text-xs text-[var(--bloom-ink-muted)] italic">{g.user.farm_name}</div>}
                      </Td>
                      <Td>{g.user.region || <em className="text-[var(--bloom-ink-muted)]">—</em>}</Td>
                      <Td>
                        <ProgressBar value={s.chapters_completed} max={s.chapters_total} />
                        <div className="text-xs mt-1">{s.chapters_completed}/{s.chapters_total}</div>
                      </Td>
                      <Td>
                        <ProgressBar value={s.documents_read} max={s.documents_total} />
                        <div className="text-xs mt-1">{s.documents_read}/{s.documents_total}</div>
                      </Td>
                      <Td><span className="text-xs">{formatMins(s.time_seconds)}</span></Td>
                      <Td>
                        {s.knowledge_check_score == null ? (
                          <span className="text-xs text-[var(--bloom-ink-muted)]">—</span>
                        ) : (
                          <span className={`text-sm font-serif ${s.knowledge_check_passed ? "text-[var(--bloom-brand)]" : "text-[var(--bloom-accent)]"}`}>
                            {s.knowledge_check_score}%
                          </span>
                        )}
                      </Td>
                      <Td>
                        {s.stage3_unlocked ? (
                          <span className="inline-flex items-center gap-1 text-[var(--bloom-brand)] text-xs"><Check size={14} /> Ready</span>
                        ) : (
                          <span className="text-xs text-[var(--bloom-ink-muted)]">Pending</span>
                        )}
                      </Td>
                      <Td><ChevronRight size={16} className="text-[var(--bloom-ink-muted)]" /></Td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}

        {/* ========== Stage 3 Applications ========== */}
        <AdminApplications />

        {/* ========== Public Waitlist ========== */}
        <AdminWaitlist />
      </div>

      {/* Detail drawer */}
      {selected && (
        <div className="fixed inset-0 z-50 bg-[var(--bloom-ink)]/60 backdrop-blur-sm" onClick={() => setSelected(null)} data-testid="admin-detail-overlay">
          <div className="absolute right-0 top-0 bottom-0 w-full md:w-[560px] bg-[var(--bloom-bg)] overflow-y-auto" onClick={(e) => e.stopPropagation()}>
            <button onClick={() => setSelected(null)} className="bloom-btn bloom-btn-ghost m-4" data-testid="admin-detail-close">
              <ChevronLeft size={16} /> Back
            </button>
            {detail ? <GrowerDetail detail={detail} /> : <div className="p-8 font-serif italic">Loading…</div>}
          </div>
        </div>
      )}
    </div>
  );
}

function GrowerDetail({ detail }) {
  const { user, progress, summary } = detail;
  return (
    <div className="p-8 md:p-12" data-testid="admin-grower-detail">
      <div className="bloom-divider mb-4">✦ Grower Profile ✦</div>
      <h2 className="font-serif text-3xl">{user.name}</h2>
      <p className="text-sm text-[var(--bloom-ink-soft)]">{user.email}</p>
      {user.farm_name && <p className="font-serif italic mt-1">{user.farm_name} · {user.region}</p>}

      <div className="grid grid-cols-2 gap-4 mt-8">
        <DetailStat label="Chapters Read" value={`${summary.chapters_completed}/${summary.chapters_total}`} />
        <DetailStat label="Documents Read" value={`${summary.documents_read}/${summary.documents_total}`} />
        <DetailStat label="Time Spent" value={formatMins(summary.time_seconds)} />
        <DetailStat label="KC Score" value={summary.knowledge_check_score == null ? "—" : `${summary.knowledge_check_score}%`} />
      </div>

      <h3 className="font-serif text-xl mt-10 mb-3">Chapter activity</h3>
      <div className="border border-[var(--bloom-border)]">
        {Object.entries(progress.chapters || {}).length === 0 && (
          <div className="px-4 py-3 text-xs text-[var(--bloom-ink-muted)] italic">No chapters viewed yet.</div>
        )}
        {Object.entries(progress.chapters || {}).map(([id, c]) => (
          <div key={id} className="flex justify-between items-center px-4 py-2 border-b border-[var(--bloom-border)] last:border-b-0 text-xs">
            <span>{id.replace("ch-", "Chapter ")}</span>
            {c?.completed ? (
              <span className="flex items-center gap-1 text-[var(--bloom-brand)]"><Check size={12} /> Read · {formatMins(c.time_seconds)}</span>
            ) : (
              <span className="text-[var(--bloom-warning)]">Started · {formatMins(c.time_seconds)}</span>
            )}
          </div>
        ))}
      </div>

      {progress.acknowledgement?.submitted_at && (
        <div className="mt-10 p-5 bg-[var(--bloom-surface)] border border-[var(--bloom-border)]" data-testid="admin-ack-record">
          <div className="bloom-label mb-2">Acknowledgement on file</div>
          <div className="font-serif italic text-xl">{progress.acknowledgement.full_legal_name}</div>
          <div className="text-xs text-[var(--bloom-ink-muted)] mt-1">
            Signed {new Date(progress.acknowledgement.submitted_at).toLocaleString()}
          </div>
        </div>
      )}
    </div>
  );
}

function Stat({ label, value, accent, testid }) {
  return (
    <div className="border-l border-[var(--bloom-border)] pl-4" data-testid={testid}>
      <div className="bloom-label mb-2">{label}</div>
      <div className={`font-serif text-3xl md:text-4xl ${accent ? "text-[var(--bloom-brand)]" : ""}`}>{value}</div>
    </div>
  );
}

function DetailStat({ label, value }) {
  return (
    <div className="border-l border-[var(--bloom-border)] pl-3">
      <div className="bloom-label text-[9px] mb-1">{label}</div>
      <div className="font-serif text-xl">{value}</div>
    </div>
  );
}

function Th({ children }) {
  return <th className="px-4 py-3 text-[10px] tracking-[0.2em] uppercase text-[var(--bloom-ink-muted)] font-medium">{children}</th>;
}
function Td({ children }) {
  return <td className="px-4 py-3 align-top">{children}</td>;
}

function ProgressBar({ value, max }) {
  const pct = max ? Math.round((value / max) * 100) : 0;
  return (
    <div className="bloom-progress-track w-24">
      <div className="bloom-progress-fill" style={{ width: `${pct}%` }} />
    </div>
  );
}

function formatMins(s) {
  if (!s) return "0m";
  const m = Math.floor(s / 60);
  if (m < 60) return `${m}m`;
  const h = Math.floor(m / 60);
  return `${h}h ${m % 60}m`;
}
