import React, { useEffect, useMemo, useState } from "react";
import api, { formatApiError } from "@/lib/api";
import NZTerritoryMap from "@/components/NZTerritoryMap";
import {
  MapPin, Sparkles, Users, Plus, X, Trash2, Archive, ArchiveRestore,
  Save, AlertCircle, Search, GitMerge, Check,
} from "lucide-react";

// --- Sticker registry (keys come from backend StickerKey literal) ----------
const STICKERS = [
  { key: "bloom", label: "Bloom" },
  { key: "bud", label: "Bud" },
  { key: "petal", label: "Petal" },
  { key: "garden", label: "Garden" },
  { key: "leaf", label: "Leaf" },
  { key: "trophy", label: "Trophy" },
  { key: "ribbon", label: "Ribbon" },
  { key: "blossom", label: "Blossom" },
  { key: "delivery", label: "Delivery" },
  { key: "bouquet", label: "Bouquet" },
];

export function TerritorySticker({ k = "bloom", size = 44, className = "" }) {
  return (
    <img
      src={`/territory-stickers/${k}.webp`}
      alt=""
      width={size}
      height={size}
      className={`select-none ${className}`}
      draggable={false}
    />
  );
}

const STATUS_OPTIONS = [
  { v: "active", label: "Active", color: "border-[var(--bloom-ink)] text-[var(--bloom-ink)]" },
  { v: "waitlist", label: "Waitlist", color: "border-[var(--bloom-warning)] text-[var(--bloom-warning)]" },
  { v: "closed", label: "Closed", color: "border-[var(--bloom-border)] text-[var(--bloom-ink-muted)]" },
];

const DAYS = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"];

const EMPTY_TERR = {
  name: "", region: "", description: "", status: "active",
  color: "", sticker_key: "bloom",
  capacity_subscribers: 0, capacity_weekly: 0,
  capacity_fortnightly: 0, capacity_monthly: 0, seasonal_cap: 0,
  delivery_days: [], primary_grower_id: "", backup_grower_ids: [],
  notes: "",
};

export default function ConsoleTerritory() {
  const [territories, setTerritories] = useState([]);
  const [totals, setTotals] = useState({});
  const [nzRegions, setNzRegions] = useState([]);
  const [growers, setGrowers] = useState([]);
  const [filter, setFilter] = useState({ region: "", status: "", q: "" });
  const [includeArchived, setIncludeArchived] = useState(false);
  const [selected, setSelected] = useState(null);
  const [showNew, setShowNew] = useState(false);
  const [mergeMode, setMergeMode] = useState(false);
  const [mergeSelection, setMergeSelection] = useState([]);
  const [loading, setLoading] = useState(true);

  const load = async () => {
    setLoading(true);
    const params = new URLSearchParams();
    if (filter.region) params.set("region", filter.region);
    if (filter.status) params.set("status", filter.status);
    if (includeArchived) params.set("include_archived", "true");
    const { data } = await api.get(`/admin/territories?${params.toString()}`);
    setTerritories(data.territories || []);
    setTotals(data.totals || {});
    setNzRegions(data.nz_regions || []);
    setLoading(false);
  };

  useEffect(() => { load(); }, [filter.region, filter.status, includeArchived]);

  useEffect(() => {
    api.get("/admin/growers").then(({ data }) => {
      const list = (data.growers || []).map((g) => g.user).filter(Boolean);
      setGrowers(list);
    }).catch(() => setGrowers([]));
  }, []);

  const filtered = useMemo(() => {
    const q = filter.q.trim().toLowerCase();
    if (!q) return territories;
    return territories.filter((t) =>
      t.name.toLowerCase().includes(q) ||
      t.region.toLowerCase().includes(q) ||
      (t.description || "").toLowerCase().includes(q)
    );
  }, [territories, filter.q]);

  const grouped = useMemo(() => {
    const m = {};
    for (const t of filtered) {
      (m[t.region] = m[t.region] || []).push(t);
    }
    return m;
  }, [filtered]);

  const toggleMergePick = (id) => {
    setMergeSelection((s) => s.includes(id) ? s.filter((x) => x !== id) : [...s, id]);
  };

  const onRegionMapClick = (region) => {
    setFilter((f) => ({ ...f, region: f.region === region ? "" : region }));
  };

  // Build pin counts for the map: growers count is approximated by territories-with-primary-grower
  const mapPins = useMemo(() => {
    const m = {};
    for (const t of territories) {
      m[t.region] = (m[t.region] || 0) + 1;
    }
    return Object.entries(m).map(([region, count]) => ({ region, count }));
  }, [territories]);

  return (
    <div data-testid="console-territory">
      <div className="mb-6">
        <div className="text-[10px] tracking-[0.3em] uppercase text-[var(--bloom-ink-muted)] mb-1">Heritage Bloom Club</div>
        <h1 className="font-serif text-5xl md:text-6xl leading-none">Territory</h1>
        <p className="font-serif italic text-lg text-[var(--bloom-ink-soft)] mt-3">Shape every region, region by region. Capacity, growers, delivery days, all yours.</p>
      </div>

      {/* Stats tiles */}
      <div className="grid grid-cols-2 md:grid-cols-5 gap-3 mb-8" data-testid="territory-totals">
        <Tile label="Territories" value={totals.territories || 0} />
        <Tile label="Active" value={totals.active || 0} accent />
        <Tile label="Waitlist" value={totals.waitlist || 0} />
        <Tile label="Subscribers" value={totals.subscribers || 0} />
        <Tile label="Revenue NZD" value={`$${Math.round(totals.revenue_nzd || 0).toLocaleString()}`} />
      </div>

      {/* Toolbar */}
      <div className="flex flex-wrap items-center gap-2 mb-6">
        <div className="relative">
          <Search size={14} className="absolute left-3 top-1/2 -translate-y-1/2 text-[var(--bloom-ink-muted)]" />
          <input
            type="text"
            placeholder="Search by name or region"
            value={filter.q}
            onChange={(e) => setFilter({ ...filter, q: e.target.value })}
            className="bloom-input pl-9 min-w-[260px]"
            data-testid="territory-search"
          />
        </div>
        <select value={filter.region} onChange={(e) => setFilter({ ...filter, region: e.target.value })} className="bloom-input max-w-[200px]" data-testid="territory-region-filter">
          <option value="">All regions</option>
          {nzRegions.map((r) => <option key={r} value={r}>{r}</option>)}
        </select>
        <select value={filter.status} onChange={(e) => setFilter({ ...filter, status: e.target.value })} className="bloom-input max-w-[170px]" data-testid="territory-status-filter">
          <option value="">Any status</option>
          {STATUS_OPTIONS.map((s) => <option key={s.v} value={s.v}>{s.label}</option>)}
        </select>
        <label className="inline-flex items-center gap-2 text-xs tracking-[0.15em] uppercase text-[var(--bloom-ink-muted)]">
          <input type="checkbox" checked={includeArchived} onChange={(e) => setIncludeArchived(e.target.checked)} />
          Include archived
        </label>
        <div className="ml-auto flex items-center gap-2">
          {mergeMode ? (
            <>
              <span className="text-xs italic font-serif text-[var(--bloom-ink-soft)]">
                {mergeSelection.length} selected
              </span>
              <button
                disabled={mergeSelection.length < 2}
                onClick={() => setShowNew({ mode: "merge", source_ids: mergeSelection })}
                className="bloom-btn bloom-btn-primary text-sm disabled:opacity-40"
                data-testid="territory-merge-confirm"
              >
                <GitMerge size={14} /> Merge {mergeSelection.length} →
              </button>
              <button onClick={() => { setMergeMode(false); setMergeSelection([]); }} className="bloom-btn bloom-btn-ghost text-sm">
                <X size={14} /> Cancel
              </button>
            </>
          ) : (
            <>
              <button onClick={() => setMergeMode(true)} className="bloom-btn bloom-btn-outline" data-testid="territory-merge-btn">
                <GitMerge size={14} /> Merge
              </button>
              <button onClick={() => setShowNew({ mode: "create" })} className="bloom-btn bloom-btn-primary" data-testid="territory-new-btn">
                <Plus size={14} /> New territory
              </button>
            </>
          )}
        </div>
      </div>

      {/* Map + List grid */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
        <div className="lg:col-span-5 bloom-card p-4">
          <div className="text-[10px] tracking-[0.25em] uppercase text-[var(--bloom-ink-muted)] mb-2">Click a region to filter</div>
          <NZTerritoryMap
            pins={mapPins}
            activeRegion={filter.region}
            onRegionClick={onRegionMapClick}
            size="default"
            showLegend={false}
          />
        </div>

        <div className="lg:col-span-7" data-testid="territory-list">
          {loading ? (
            <Empty msg="Loading territories…" />
          ) : Object.keys(grouped).length === 0 ? (
            <Empty msg="No territories match those filters." />
          ) : (
            <div className="space-y-6">
              {Object.entries(grouped).map(([region, list]) => (
                <div key={region}>
                  <div className="flex items-center gap-2 mb-3">
                    <MapPin size={12} className="text-[var(--bloom-ink-muted)]" />
                    <h3 className="text-[10px] tracking-[0.25em] uppercase text-[var(--bloom-ink-muted)]">{region}</h3>
                    <div className="flex-1 h-px bg-[var(--bloom-border)]" />
                    <span className="text-[10px] tracking-[0.15em] uppercase text-[var(--bloom-ink-muted)]">{list.length}</span>
                  </div>
                  <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                    {list.map((t) => (
                      <TerritoryCard
                        key={t.id}
                        t={t}
                        selected={selected?.id === t.id}
                        mergeMode={mergeMode}
                        merging={mergeSelection.includes(t.id)}
                        onClick={() => {
                          if (mergeMode) toggleMergePick(t.id);
                          else setSelected(t);
                        }}
                      />
                    ))}
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>

      {/* Editor modal */}
      {selected && (
        <TerritoryEditor
          territory={selected}
          growers={growers}
          nzRegions={nzRegions}
          onClose={() => setSelected(null)}
          onSaved={() => { load(); setSelected(null); }}
        />
      )}

      {/* New/Merge modal */}
      {showNew && (
        <NewTerritoryModal
          mode={showNew.mode}
          sourceIds={showNew.source_ids || []}
          territories={territories}
          nzRegions={nzRegions}
          onClose={() => { setShowNew(false); if (showNew.mode === "merge") { setMergeMode(false); setMergeSelection([]); } }}
          onCreated={() => { load(); setShowNew(false); setMergeMode(false); setMergeSelection([]); }}
        />
      )}
    </div>
  );
}

/* ============================== Card ================================= */
function TerritoryCard({ t, selected, mergeMode, merging, onClick }) {
  const cap = t.capacity_subscribers || 0;
  const usedPct = t.capacity_used_pct;
  const statusMeta = STATUS_OPTIONS.find((s) => s.v === t.status) || STATUS_OPTIONS[0];
  return (
    <button
      type="button"
      onClick={onClick}
      className={`text-left bloom-card p-4 transition-all hover:border-[var(--bloom-ink-soft)] ${selected ? "ring-2 ring-[var(--bloom-brand)]" : ""} ${merging ? "ring-2 ring-[var(--bloom-warning)]" : ""} ${t.archived ? "opacity-60" : ""}`}
      data-testid={`territory-card-${t.id}`}
    >
      <div className="flex items-start gap-3">
        <div
          className="w-14 h-14 flex items-center justify-center shrink-0 border"
          style={{ borderColor: t.color, background: `${t.color}15` }}
        >
          <TerritorySticker k={t.sticker_key} size={44} />
        </div>
        <div className="flex-1 min-w-0">
          <div className="flex items-center justify-between gap-2 mb-1">
            <div className="font-serif text-xl truncate" data-testid={`territory-name-${t.id}`}>{t.name}</div>
            <span className={`text-[9px] tracking-[0.2em] uppercase border px-1.5 py-0.5 ${statusMeta.color}`}>{statusMeta.label}</span>
          </div>
          <div className="text-[10px] tracking-[0.2em] uppercase text-[var(--bloom-ink-muted)] mb-2">{t.region}</div>
          <div className="flex flex-wrap gap-x-4 gap-y-1 text-xs font-serif text-[var(--bloom-ink-soft)]">
            <span className="inline-flex items-center gap-1"><Users size={11} /> {t.current_subscribers}{cap ? ` / ${cap}` : ""}</span>
            {t.waitlist_count > 0 && <span className="inline-flex items-center gap-1 text-[var(--bloom-warning)]"><Sparkles size={11} /> {t.waitlist_count} waiting</span>}
            {t.primary_grower_id && <span className="italic">✦ Primary grower set</span>}
          </div>
          {usedPct !== null && cap > 0 && (
            <div className="mt-3 h-1.5 bg-[var(--bloom-surface)] rounded-full overflow-hidden">
              <div
                className="h-full rounded-full transition-all"
                style={{
                  width: `${Math.min(100, usedPct)}%`,
                  background: usedPct >= 100 ? "var(--bloom-warning)" : t.color,
                }}
              />
            </div>
          )}
        </div>
        {mergeMode && (
          <div className={`w-5 h-5 border flex items-center justify-center ${merging ? "bg-[var(--bloom-warning)] border-[var(--bloom-warning)] text-white" : "border-[var(--bloom-border)]"}`}>
            {merging && <Check size={12} />}
          </div>
        )}
      </div>
    </button>
  );
}

function Tile({ label, value, accent }) {
  return (
    <div className="bloom-card p-4">
      <div className="bloom-label mb-2">{label}</div>
      <div className={`font-serif text-3xl ${accent ? "text-[var(--bloom-ink)]" : ""}`}>{value}</div>
    </div>
  );
}

function Empty({ msg }) {
  return <div className="bloom-card p-14 text-center font-serif italic text-[var(--bloom-ink-muted)]">{msg}</div>;
}

/* =========================== Editor Modal ============================ */
function TerritoryEditor({ territory, growers, nzRegions, onClose, onSaved }) {
  const [form, setForm] = useState({
    ...EMPTY_TERR,
    ...territory,
    primary_grower_id: territory.primary_grower_id || "",
    backup_grower_ids: territory.backup_grower_ids || [],
    delivery_days: territory.delivery_days || [],
  });
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");

  const set = (k, v) => setForm((f) => ({ ...f, [k]: v }));

  const save = async (e) => {
    e?.preventDefault();
    setBusy(true); setErr("");
    try {
      const patch = {
        name: form.name,
        region: form.region,
        description: form.description,
        status: form.status,
        color: form.color,
        sticker_key: form.sticker_key,
        capacity_subscribers: Number(form.capacity_subscribers) || 0,
        capacity_weekly: Number(form.capacity_weekly) || 0,
        capacity_fortnightly: Number(form.capacity_fortnightly) || 0,
        capacity_monthly: Number(form.capacity_monthly) || 0,
        seasonal_cap: Number(form.seasonal_cap) || 0,
        delivery_days: form.delivery_days,
        primary_grower_id: form.primary_grower_id || null,
        backup_grower_ids: form.backup_grower_ids,
        notes: form.notes,
      };
      await api.patch(`/admin/territories/${territory.id}`, patch);
      onSaved?.();
    } catch (e2) {
      setErr(formatApiError(e2.response?.data?.detail));
    } finally {
      setBusy(false);
    }
  };

  const archive = async () => {
    if (!window.confirm(`Archive "${form.name}"? Subscribers stay assigned but the territory closes.`)) return;
    await api.post(`/admin/territories/${territory.id}/archive`);
    onSaved?.();
  };
  const unarchive = async () => {
    await api.post(`/admin/territories/${territory.id}/unarchive`);
    onSaved?.();
  };
  const remove = async () => {
    if (!window.confirm(`Permanently DELETE "${form.name}"? This cannot be undone.`)) return;
    try {
      await api.delete(`/admin/territories/${territory.id}`);
      onSaved?.();
    } catch (e) {
      alert(formatApiError(e.response?.data?.detail));
    }
  };

  const toggleDay = (d) => {
    setForm((f) => ({
      ...f,
      delivery_days: f.delivery_days.includes(d) ? f.delivery_days.filter((x) => x !== d) : [...f.delivery_days, d],
    }));
  };

  const toggleBackup = (uid) => {
    setForm((f) => ({
      ...f,
      backup_grower_ids: f.backup_grower_ids.includes(uid)
        ? f.backup_grower_ids.filter((x) => x !== uid)
        : [...f.backup_grower_ids, uid],
    }));
  };

  return (
    <div className="fixed inset-0 z-50 bg-[var(--bloom-ink)]/60 backdrop-blur-sm flex items-center justify-center p-4 overflow-y-auto" onClick={onClose} data-testid="territory-editor-modal">
      <div className="bg-[var(--bloom-bg)] w-full max-w-3xl my-8" onClick={(e) => e.stopPropagation()}>
        <div className="flex items-center justify-between p-5 border-b border-[var(--bloom-border)]">
          <div className="flex items-center gap-3">
            <TerritorySticker k={form.sticker_key} size={42} />
            <div>
              <h2 className="font-serif text-2xl" data-testid="editor-title">{territory.name}</h2>
              <div className="text-[10px] tracking-[0.25em] uppercase text-[var(--bloom-ink-muted)]">{territory.region} · {territory.current_subscribers} subscriber{territory.current_subscribers !== 1 ? "s" : ""}</div>
            </div>
          </div>
          <button onClick={onClose} className="p-1.5 hover:bg-[var(--bloom-surface)]" data-testid="editor-close"><X size={16} /></button>
        </div>

        <form onSubmit={save} className="p-6">
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4 mb-5">
            <Field label="Name *"><input value={form.name} onChange={(e) => set("name", e.target.value)} className="bloom-input" data-testid="editor-name" /></Field>
            <Field label="Parent NZ region *">
              <select value={form.region} onChange={(e) => set("region", e.target.value)} className="bloom-input" data-testid="editor-region">
                {nzRegions.map((r) => <option key={r} value={r}>{r}</option>)}
              </select>
            </Field>
          </div>

          <Field label="Description"><textarea rows={2} value={form.description} onChange={(e) => set("description", e.target.value)} className="bloom-input" /></Field>

          <div className="grid grid-cols-1 md:grid-cols-3 gap-4 mt-5">
            <Field label="Status">
              <select value={form.status} onChange={(e) => set("status", e.target.value)} className="bloom-input" data-testid="editor-status">
                {STATUS_OPTIONS.map((s) => <option key={s.v} value={s.v}>{s.label}</option>)}
              </select>
            </Field>
            <Field label="Colour">
              <div className="flex items-center gap-2">
                <input type="color" value={form.color || "#8B5FBF"} onChange={(e) => set("color", e.target.value)} className="h-9 w-12 cursor-pointer border border-[var(--bloom-border)]" data-testid="editor-color" />
                <input type="text" value={form.color || ""} onChange={(e) => set("color", e.target.value)} className="bloom-input" placeholder="#8B5FBF" />
              </div>
            </Field>
            <Field label="Sticker">
              <StickerPicker value={form.sticker_key} onChange={(v) => set("sticker_key", v)} />
            </Field>
          </div>

          <div className="bloom-label mt-6 mb-2">Capacity controls</div>
          <div className="grid grid-cols-2 md:grid-cols-5 gap-3">
            <CapField label="Subscribers" v={form.capacity_subscribers} onChange={(v) => set("capacity_subscribers", v)} testId="cap-subs" />
            <CapField label="Weekly" v={form.capacity_weekly} onChange={(v) => set("capacity_weekly", v)} />
            <CapField label="Fortnightly" v={form.capacity_fortnightly} onChange={(v) => set("capacity_fortnightly", v)} />
            <CapField label="Monthly" v={form.capacity_monthly} onChange={(v) => set("capacity_monthly", v)} />
            <CapField label="Seasonal" v={form.seasonal_cap} onChange={(v) => set("seasonal_cap", v)} />
          </div>

          <div className="bloom-label mt-6 mb-2">Delivery days</div>
          <div className="flex flex-wrap gap-2" data-testid="editor-delivery-days">
            {DAYS.map((d) => (
              <button
                key={d}
                type="button"
                onClick={() => toggleDay(d)}
                className={`text-xs tracking-[0.15em] uppercase border px-3 py-1.5 ${form.delivery_days.includes(d) ? "border-[var(--bloom-ink)] bg-[var(--bloom-surface)]" : "border-[var(--bloom-border)] bg-white/40"}`}
              >
                {d}
              </button>
            ))}
          </div>

          <div className="bloom-label mt-6 mb-2">Grower assignment</div>
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <Field label="Primary grower">
              <select value={form.primary_grower_id} onChange={(e) => set("primary_grower_id", e.target.value)} className="bloom-input" data-testid="editor-primary-grower">
                <option value="">Unassigned</option>
                {growers.map((g) => {
                  const label = `${g.name} · ${g.farm_name || g.region || ""}`;
                  return <option key={g.id} value={g.id}>{label}</option>;
                })}
              </select>
            </Field>
            <Field label={`Backup growers (${form.backup_grower_ids.length})`}>
              <div className="bloom-input min-h-[42px] max-h-32 overflow-y-auto p-2 space-y-1">
                {growers.filter((g) => g.id !== form.primary_grower_id).map((g) => (
                  <label key={g.id} className="flex items-center gap-2 text-xs cursor-pointer">
                    <input type="checkbox" checked={form.backup_grower_ids.includes(g.id)} onChange={() => toggleBackup(g.id)} />
                    <span>{g.name}</span>
                  </label>
                ))}
                {growers.length === 0 && <span className="text-xs italic text-[var(--bloom-ink-muted)]">No growers yet.</span>}
              </div>
            </Field>
          </div>

          <Field label="Internal notes" className="mt-5">
            <textarea rows={2} value={form.notes} onChange={(e) => set("notes", e.target.value)} className="bloom-input" />
          </Field>

          {err && <div className="mt-4 flex items-center gap-2 text-sm text-[var(--bloom-accent)] font-serif italic" data-testid="editor-error"><AlertCircle size={14} /> {err}</div>}

          <div className="mt-6 flex flex-wrap justify-between items-center gap-2">
            <div className="flex gap-2">
              {!territory.archived ? (
                <button type="button" onClick={archive} className="bloom-btn bloom-btn-ghost text-sm" data-testid="editor-archive"><Archive size={13} /> Archive</button>
              ) : (
                <button type="button" onClick={unarchive} className="bloom-btn bloom-btn-ghost text-sm" data-testid="editor-unarchive"><ArchiveRestore size={13} /> Unarchive</button>
              )}
              <button type="button" onClick={remove} className="bloom-btn bloom-btn-ghost text-sm text-[var(--bloom-accent)]" data-testid="editor-delete"><Trash2 size={13} /> Delete</button>
            </div>
            <div className="flex gap-2">
              <button type="button" onClick={onClose} className="bloom-btn bloom-btn-ghost">Cancel</button>
              <button type="submit" disabled={busy} className="bloom-btn bloom-btn-primary" data-testid="editor-save"><Save size={13} /> {busy ? "Saving…" : "Save changes"}</button>
            </div>
          </div>
        </form>
      </div>
    </div>
  );
}

/* ======================= New / Merge Modal =========================== */
function NewTerritoryModal({ mode, sourceIds, territories, nzRegions, onClose, onCreated }) {
  const [form, setForm] = useState({
    ...EMPTY_TERR,
    region: nzRegions[0] || "",
    name: mode === "merge" ? "Merged Territory" : "",
  });
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  const sources = mode === "merge" ? territories.filter((t) => sourceIds.includes(t.id)) : [];

  const set = (k, v) => setForm((f) => ({ ...f, [k]: v }));

  const submit = async (e) => {
    e.preventDefault();
    setBusy(true); setErr("");
    try {
      if (mode === "merge") {
        await api.post("/admin/territories/merge", {
          source_ids: sourceIds,
          target_name: form.name,
          target_region: form.region,
        });
      } else {
        await api.post("/admin/territories", {
          ...form,
          capacity_subscribers: Number(form.capacity_subscribers) || 0,
          capacity_weekly: Number(form.capacity_weekly) || 0,
          capacity_fortnightly: Number(form.capacity_fortnightly) || 0,
          capacity_monthly: Number(form.capacity_monthly) || 0,
          seasonal_cap: Number(form.seasonal_cap) || 0,
        });
      }
      onCreated?.();
    } catch (e2) {
      setErr(formatApiError(e2.response?.data?.detail));
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 bg-[var(--bloom-ink)]/60 backdrop-blur-sm flex items-center justify-center p-4 overflow-y-auto" onClick={onClose} data-testid={mode === "merge" ? "territory-merge-modal" : "territory-new-modal"}>
      <div className="bg-[var(--bloom-bg)] w-full max-w-xl my-8" onClick={(e) => e.stopPropagation()}>
        <div className="flex items-center justify-between p-5 border-b border-[var(--bloom-border)]">
          <h2 className="font-serif text-2xl">{mode === "merge" ? `Merge ${sources.length} territories` : "New territory"}</h2>
          <button onClick={onClose} className="p-1.5 hover:bg-[var(--bloom-surface)]"><X size={16} /></button>
        </div>
        <form onSubmit={submit} className="p-6">
          {mode === "merge" && (
            <div className="mb-5 text-sm font-serif italic text-[var(--bloom-ink-soft)] border-l-2 border-[var(--bloom-warning)] pl-3">
              Merging will redirect all subscriptions &amp; waitlist rows from {sources.map((s) => `"${s.name}"`).join(", ")} into the new territory. Sources will be archived.
            </div>
          )}

          <Field label="Name *">
            <input value={form.name} onChange={(e) => set("name", e.target.value)} className="bloom-input" autoFocus data-testid="new-territory-name" />
          </Field>
          <div className="grid grid-cols-2 gap-4 mt-4">
            <Field label="Parent NZ region *">
              <select value={form.region} onChange={(e) => set("region", e.target.value)} className="bloom-input" data-testid="new-territory-region">
                {nzRegions.map((r) => <option key={r} value={r}>{r}</option>)}
              </select>
            </Field>
            <Field label="Status">
              <select value={form.status} onChange={(e) => set("status", e.target.value)} className="bloom-input">
                {STATUS_OPTIONS.map((s) => <option key={s.v} value={s.v}>{s.label}</option>)}
              </select>
            </Field>
          </div>

          {mode === "create" && (
            <>
              <Field label="Description" className="mt-4">
                <textarea rows={2} value={form.description} onChange={(e) => set("description", e.target.value)} className="bloom-input" />
              </Field>
              <div className="grid grid-cols-3 gap-3 mt-4">
                <Field label="Subscriber cap"><input type="number" min="0" value={form.capacity_subscribers} onChange={(e) => set("capacity_subscribers", e.target.value)} className="bloom-input" data-testid="new-territory-cap" /></Field>
                <Field label="Weekly cap"><input type="number" min="0" value={form.capacity_weekly} onChange={(e) => set("capacity_weekly", e.target.value)} className="bloom-input" /></Field>
                <Field label="Sticker">
                  <StickerPicker value={form.sticker_key} onChange={(v) => set("sticker_key", v)} />
                </Field>
              </div>
            </>
          )}

          {err && <div className="mt-4 flex items-center gap-2 text-sm text-[var(--bloom-accent)] font-serif italic"><AlertCircle size={14} /> {err}</div>}

          <div className="mt-6 flex justify-end gap-3">
            <button type="button" onClick={onClose} className="bloom-btn bloom-btn-ghost">Cancel</button>
            <button type="submit" disabled={busy} className="bloom-btn bloom-btn-primary" data-testid="new-territory-submit">
              {busy ? "Saving…" : mode === "merge" ? "Merge" : "Create"}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}

/* ============================ Small parts ============================ */
function Field({ label, children, className = "" }) {
  return (
    <div className={className}>
      <div className="bloom-label mb-2">{label}</div>
      {children}
    </div>
  );
}

function CapField({ label, v, onChange, testId }) {
  return (
    <Field label={label}>
      <input type="number" min="0" value={v} onChange={(e) => onChange(e.target.value)} className="bloom-input" data-testid={testId} />
    </Field>
  );
}

function StickerPicker({ value, onChange }) {
  return (
    <div className="flex flex-wrap gap-1" data-testid="sticker-picker">
      {STICKERS.map((s) => (
        <button
          key={s.key}
          type="button"
          onClick={() => onChange(s.key)}
          title={s.label}
          className={`w-9 h-9 border flex items-center justify-center transition ${value === s.key ? "border-[var(--bloom-ink)] bg-[var(--bloom-surface)]" : "border-[var(--bloom-border)] hover:border-[var(--bloom-ink-soft)]"}`}
          data-testid={`sticker-${s.key}`}
        >
          <TerritorySticker k={s.key} size={26} />
        </button>
      ))}
    </div>
  );
}
