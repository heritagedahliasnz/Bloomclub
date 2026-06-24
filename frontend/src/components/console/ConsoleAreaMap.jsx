import React, { useEffect, useMemo, useState } from "react";
import api, { formatApiError } from "@/lib/api";
import NZTerritoryMap from "@/components/NZTerritoryMap";
import { MapPin, Plus, Trash2, Save, AlertCircle, Search, X, RefreshCw } from "lucide-react";

const STATUS_OPTIONS = [
  { v: "open",    label: "Open",        pill: "bg-[var(--bloom-brand)] text-white" },
  { v: "pending", label: "Coming soon", pill: "bg-[#C9A14A] text-white" },
  { v: "looking", label: "Looking",     pill: "bg-white border border-[var(--bloom-ink-soft)] text-[var(--bloom-ink-soft)]" },
];

const EMPTY_AREA = {
  region: "",
  city: "",
  status: "looking",
  waitlist_teaser: 0,
  grower_id: "",
  notes: "",
};

export default function ConsoleAreaMap() {
  const [areas, setAreas] = useState([]);
  const [nzRegions, setNzRegions] = useState([]);
  const [growers, setGrowers] = useState([]);
  const [q, setQ] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [activeKey, setActiveKey] = useState(null);
  const [selected, setSelected] = useState(null);
  const [showNew, setShowNew] = useState(false);
  const [loading, setLoading] = useState(true);
  const [savingId, setSavingId] = useState(null);
  const [err, setErr] = useState("");

  const load = async () => {
    setLoading(true);
    try {
      const { data } = await api.get("/admin/area-map");
      setAreas(data.areas || []);
      setNzRegions(data.nz_regions || []);
      setGrowers(data.growers || []);
    } catch (e) {
      setErr(formatApiError(e.response?.data?.detail));
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => { load(); }, []);

  const filtered = useMemo(() => {
    const needle = q.trim().toLowerCase();
    return areas.filter((a) => {
      if (statusFilter && a.status !== statusFilter) return false;
      if (!needle) return true;
      return (
        (a.region || "").toLowerCase().includes(needle) ||
        (a.city || "").toLowerCase().includes(needle)
      );
    });
  }, [areas, q, statusFilter]);

  const grouped = useMemo(() => ({
    open:    filtered.filter((a) => a.status === "open"),
    pending: filtered.filter((a) => a.status === "pending"),
    looking: filtered.filter((a) => a.status === "looking"),
  }), [filtered]);

  const quickStatus = async (a, status) => {
    setSavingId(a.id); setErr("");
    try {
      const { data } = await api.patch(`/admin/area-map/${a.id}`, { status });
      setAreas((rows) => rows.map((r) => (r.id === a.id ? data.area : r)));
    } catch (e) {
      setErr(formatApiError(e.response?.data?.detail));
    } finally {
      setSavingId(null);
    }
  };

  const quickTeaser = async (a, n) => {
    setSavingId(a.id); setErr("");
    try {
      const { data } = await api.patch(`/admin/area-map/${a.id}`, { waitlist_teaser: Math.max(0, Math.min(999, Number(n) || 0)) });
      setAreas((rows) => rows.map((r) => (r.id === a.id ? data.area : r)));
    } catch (e) {
      setErr(formatApiError(e.response?.data?.detail));
    } finally {
      setSavingId(null);
    }
  };

  const remove = async (a) => {
    if (!window.confirm(`Remove ${a.label} from the map?`)) return;
    try {
      await api.delete(`/admin/area-map/${a.id}`);
      setAreas((rows) => rows.filter((r) => r.id !== a.id));
    } catch (e) {
      alert(formatApiError(e.response?.data?.detail));
    }
  };

  const reseed = async () => {
    if (!window.confirm("Wipe and reseed the map with default areas? Any custom changes will be lost.")) return;
    await api.post("/admin/area-map/reseed");
    load();
  };

  return (
    <div data-testid="console-area-map">
      <div className="mb-6">
        <div className="text-[10px] tracking-[0.3em] uppercase text-[var(--bloom-ink-muted)] mb-1">Heritage Bloom Club</div>
        <h1 className="font-serif text-5xl md:text-6xl leading-none">Map</h1>
        <p className="font-serif italic text-lg text-[var(--bloom-ink-soft)] mt-3">
          Flip each area between Open, Coming soon, and Looking for a grower. Tune the waitlist tease number per pin.
        </p>
      </div>

      {/* Tiles */}
      <div className="grid grid-cols-2 md:grid-cols-4 gap-3 mb-8" data-testid="area-totals">
        <Tile label="Open" value={grouped.open.length} accent />
        <Tile label="Coming soon" value={grouped.pending.length} />
        <Tile label="Looking" value={grouped.looking.length} />
        <Tile label="Total on waitlist" value={areas.reduce((s, a) => s + (a.waitlist_teaser || 0), 0)} />
      </div>

      {/* Toolbar */}
      <div className="flex flex-wrap items-center gap-2 mb-6">
        <div className="relative">
          <Search size={14} className="absolute left-3 top-1/2 -translate-y-1/2 text-[var(--bloom-ink-muted)]" />
          <input
            type="text"
            placeholder="Search city or region"
            value={q}
            onChange={(e) => setQ(e.target.value)}
            className="bloom-input pl-9 min-w-[260px]"
            data-testid="area-search"
          />
        </div>
        <select value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)} className="bloom-input max-w-[170px]" data-testid="area-status-filter">
          <option value="">Any status</option>
          {STATUS_OPTIONS.map((s) => <option key={s.v} value={s.v}>{s.label}</option>)}
        </select>
        <div className="ml-auto flex items-center gap-2">
          <button onClick={reseed} className="bloom-btn bloom-btn-ghost text-sm" data-testid="area-reseed">
            <RefreshCw size={13} /> Reseed defaults
          </button>
          <button onClick={() => setShowNew(true)} className="bloom-btn bloom-btn-primary" data-testid="area-new-btn">
            <Plus size={14} /> Add pin
          </button>
        </div>
      </div>

      {err && (
        <div className="mb-5 flex items-center gap-2 text-sm text-[var(--bloom-accent)] font-serif italic" data-testid="area-error">
          <AlertCircle size={14} /> {err}
        </div>
      )}

      {/* Map + List */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
        <div className="lg:col-span-5 bloom-card p-4">
          <div className="text-[10px] tracking-[0.25em] uppercase text-[var(--bloom-ink-muted)] mb-2">
            Click a pin to edit
          </div>
          <NZTerritoryMap
            areas={areas}
            activeKey={activeKey}
            onPinClick={(a) => {
              setActiveKey(`${a.region}__${a.city || ""}`);
              setSelected(a);
            }}
            size="default"
            showLegend
          />
        </div>

        <div className="lg:col-span-7 space-y-6" data-testid="area-list">
          {loading ? (
            <Empty msg="Loading map…" />
          ) : filtered.length === 0 ? (
            <Empty msg="No areas match those filters." />
          ) : (
            ["open", "pending", "looking"].map((status) => {
              const list = grouped[status];
              if (list.length === 0) return null;
              const meta = STATUS_OPTIONS.find((s) => s.v === status);
              return (
                <div key={status} data-testid={`area-group-${status}`}>
                  <div className="flex items-center gap-2 mb-3">
                    <span className={`text-[9px] tracking-[0.2em] uppercase px-2 py-1 ${meta.pill}`}>{meta.label}</span>
                    <div className="flex-1 h-px bg-[var(--bloom-border)]" />
                    <span className="text-[10px] tracking-[0.15em] uppercase text-[var(--bloom-ink-muted)]">{list.length}</span>
                  </div>
                  <div className="space-y-2">
                    {list.map((a) => (
                      <AreaRow
                        key={a.id}
                        a={a}
                        saving={savingId === a.id}
                        onStatus={(s) => quickStatus(a, s)}
                        onTeaser={(n) => quickTeaser(a, n)}
                        onEdit={() => setSelected(a)}
                        onRemove={() => remove(a)}
                      />
                    ))}
                  </div>
                </div>
              );
            })
          )}
        </div>
      </div>

      {selected && (
        <AreaEditor
          area={selected}
          nzRegions={nzRegions}
          growers={growers}
          onClose={() => setSelected(null)}
          onSaved={() => { load(); setSelected(null); }}
        />
      )}

      {showNew && (
        <AreaEditor
          area={null}
          nzRegions={nzRegions}
          growers={growers}
          onClose={() => setShowNew(false)}
          onSaved={() => { load(); setShowNew(false); }}
        />
      )}
    </div>
  );
}

function Tile({ label, value, accent }) {
  return (
    <div className="bloom-card p-4">
      <div className="bloom-label mb-2">{label}</div>
      <div className={`font-serif text-3xl ${accent ? "text-[var(--bloom-brand)]" : ""}`}>{value}</div>
    </div>
  );
}

function Empty({ msg }) {
  return <div className="bloom-card p-14 text-center font-serif italic text-[var(--bloom-ink-muted)]">{msg}</div>;
}

function AreaRow({ a, saving, onStatus, onTeaser, onEdit, onRemove }) {
  const [teaserLocal, setTeaserLocal] = useState(a.waitlist_teaser || 0);
  useEffect(() => { setTeaserLocal(a.waitlist_teaser || 0); }, [a.waitlist_teaser]);

  return (
    <div className="bloom-card p-3 flex flex-wrap items-center gap-3" data-testid={`area-row-${a.id}`}>
      <div className="flex-1 min-w-[140px]">
        <div className="flex items-center gap-2 text-[10px] tracking-[0.2em] uppercase text-[var(--bloom-ink-muted)]">
          <MapPin size={11} /> {a.region}
        </div>
        <div className="font-serif text-lg leading-tight" data-testid={`area-label-${a.id}`}>{a.label}</div>
        {a.grower_name && (
          <div className="text-xs font-serif italic text-[var(--bloom-ink-soft)] mt-0.5">✦ {a.grower_name}</div>
        )}
      </div>

      <select
        value={a.status}
        onChange={(e) => onStatus(e.target.value)}
        disabled={saving}
        className="bloom-input max-w-[150px] text-sm"
        data-testid={`area-status-${a.id}`}
      >
        {STATUS_OPTIONS.map((s) => <option key={s.v} value={s.v}>{s.label}</option>)}
      </select>

      <div className="flex items-center gap-1">
        <span className="text-[10px] tracking-[0.2em] uppercase text-[var(--bloom-ink-muted)]">waitlist</span>
        <input
          type="number"
          min="0"
          max="999"
          value={teaserLocal}
          onChange={(e) => setTeaserLocal(e.target.value)}
          onBlur={() => Number(teaserLocal) !== (a.waitlist_teaser || 0) && onTeaser(teaserLocal)}
          disabled={saving}
          className="bloom-input w-20 text-sm"
          data-testid={`area-teaser-${a.id}`}
        />
      </div>

      <button onClick={onEdit} className="bloom-btn bloom-btn-ghost text-xs" data-testid={`area-edit-${a.id}`}>
        Edit
      </button>
      <button onClick={onRemove} className="p-1.5 text-[var(--bloom-ink-muted)] hover:text-[var(--bloom-accent)]" aria-label="Remove" data-testid={`area-remove-${a.id}`}>
        <Trash2 size={14} />
      </button>
    </div>
  );
}

function AreaEditor({ area, nzRegions, growers, onClose, onSaved }) {
  const isNew = !area;
  const [form, setForm] = useState({
    ...EMPTY_AREA,
    ...(area || {}),
    region: area?.region || nzRegions[0] || "",
    city: area?.city || "",
    grower_id: area?.grower_id || "",
  });
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  const set = (k, v) => setForm((f) => ({ ...f, [k]: v }));

  const save = async (e) => {
    e?.preventDefault();
    setBusy(true); setErr("");
    try {
      const payload = {
        region: form.region,
        city: form.city ? form.city.trim() : null,
        status: form.status,
        waitlist_teaser: Math.max(0, Math.min(999, Number(form.waitlist_teaser) || 0)),
        grower_id: form.grower_id || null,
        notes: form.notes || "",
      };
      if (isNew) await api.post("/admin/area-map", payload);
      else await api.patch(`/admin/area-map/${area.id}`, payload);
      onSaved?.();
    } catch (e2) {
      setErr(formatApiError(e2.response?.data?.detail));
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 bg-[var(--bloom-ink)]/60 backdrop-blur-sm flex items-center justify-center p-4 overflow-y-auto" onClick={onClose} data-testid="area-editor-modal">
      <div className="bg-[var(--bloom-bg)] w-full max-w-xl my-8" onClick={(e) => e.stopPropagation()}>
        <div className="flex items-center justify-between p-5 border-b border-[var(--bloom-border)]">
          <h2 className="font-serif text-2xl">{isNew ? "Add a pin" : `Edit ${area.label}`}</h2>
          <button onClick={onClose} className="p-1.5 hover:bg-[var(--bloom-surface)]" data-testid="area-editor-close"><X size={16} /></button>
        </div>
        <form onSubmit={save} className="p-6 space-y-5">
          <div className="grid grid-cols-2 gap-4">
            <Field label="NZ region *">
              <select value={form.region} onChange={(e) => set("region", e.target.value)} className="bloom-input" data-testid="area-editor-region">
                {nzRegions.map((r) => <option key={r} value={r}>{r}</option>)}
              </select>
            </Field>
            <Field label="City (optional)">
              <input
                value={form.city || ""}
                onChange={(e) => set("city", e.target.value)}
                placeholder="e.g. Queenstown"
                className="bloom-input"
                data-testid="area-editor-city"
              />
            </Field>
          </div>

          <div className="grid grid-cols-2 gap-4">
            <Field label="Status">
              <select value={form.status} onChange={(e) => set("status", e.target.value)} className="bloom-input" data-testid="area-editor-status">
                {STATUS_OPTIONS.map((s) => <option key={s.v} value={s.v}>{s.label}</option>)}
              </select>
            </Field>
            <Field label="Waitlist tease number">
              <input
                type="number"
                min="0"
                max="999"
                value={form.waitlist_teaser}
                onChange={(e) => set("waitlist_teaser", e.target.value)}
                className="bloom-input"
                data-testid="area-editor-teaser"
              />
            </Field>
          </div>

          <Field label="Assigned grower (optional)">
            <select value={form.grower_id || ""} onChange={(e) => set("grower_id", e.target.value)} className="bloom-input" data-testid="area-editor-grower">
              <option value="">Unassigned</option>
              {growers.map((g) => (
                <option key={g.id} value={g.id}>{g.name}{g.farm_name ? ` · ${g.farm_name}` : ""}</option>
              ))}
            </select>
          </Field>

          <Field label="Internal notes (optional)">
            <textarea rows={2} value={form.notes || ""} onChange={(e) => set("notes", e.target.value)} className="bloom-input" />
          </Field>

          {err && (
            <div className="flex items-center gap-2 text-sm text-[var(--bloom-accent)] font-serif italic">
              <AlertCircle size={14} /> {err}
            </div>
          )}

          <div className="flex justify-end gap-2 pt-2">
            <button type="button" onClick={onClose} className="bloom-btn bloom-btn-ghost">Cancel</button>
            <button type="submit" disabled={busy} className="bloom-btn bloom-btn-primary" data-testid="area-editor-save">
              <Save size={13} /> {busy ? "Saving…" : (isNew ? "Add pin" : "Save")}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}

function Field({ label, children }) {
  return (
    <div>
      <div className="bloom-label mb-2">{label}</div>
      {children}
    </div>
  );
}
