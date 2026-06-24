import React, { useEffect, useMemo, useState } from "react";
import api, { formatApiError } from "@/lib/api";
import { Droplets, AlertCircle, Save, X, ArrowRight, Calculator, Users } from "lucide-react";

const STATUS_FLOW = [
  { v: "not_assessed", label: "Not Assessed" },
  { v: "calculated", label: "Quantity Calculated" },
  { v: "approved", label: "Approved For Production" },
  { v: "sent_to_etchery", label: "Sent To The Etchery" },
  { v: "in_production", label: "In Production" },
  { v: "ready_for_dispatch", label: "Ready For Dispatch" },
  { v: "sent_to_grower", label: "Sent To Grower" },
  { v: "received_by_grower", label: "Received By Grower" },
];
const ALT_STATUS = { v: "replacements_required", label: "Replacements Required" };
const ALL_STATUSES = [...STATUS_FLOW, ALT_STATUS];
const FREQS = [{ v: "weekly", label: "Weekly" }, { v: "fortnightly", label: "Fortnightly" }, { v: "monthly", label: "Monthly" }];

export default function WateringBlocksPanel({ view = "program" }) {
  const [profiles, setProfiles] = useState([]);
  const [rollup, setRollup] = useState({});
  const [loading, setLoading] = useState(true);
  const [statusFilter, setStatusFilter] = useState("");
  const [editing, setEditing] = useState(null);

  const load = async () => {
    setLoading(true);
    const { data } = await api.get(`/admin/etchery/watering-blocks${statusFilter ? `?status=${statusFilter}` : ""}`);
    setProfiles(data.profiles || []);
    setRollup(data.rollup || {});
    setLoading(false);
  };
  useEffect(() => { load(); }, [statusFilter]);

  const setStatus = async (id, status) => {
    await api.post(`/admin/etchery/watering-blocks/${id}/status`, { status });
    if (editing && editing.id === id) {
      const { data } = await api.get(`/admin/etchery/watering-blocks/${id}`);
      setEditing(data.profile);
    }
    load();
  };

  return (
    <div data-testid={`etchery-watering-${view}`}>
      {view === "program" ? (
        <>
          <h2 className="font-serif text-2xl mb-6">Watering Block Program</h2>
          <div className="grid grid-cols-2 md:grid-cols-4 gap-3 mb-8">
            <Tile label="Growers in program" v={rollup.growers_requiring || 0} accent />
            <Tile label="Blocks required" v={rollup.blocks_required || 0} />
            <Tile label="Produced" v={rollup.blocks_produced || 0} />
            <Tile label="Dispatched" v={rollup.blocks_dispatched || 0} />
            <Tile label="Received by growers" v={rollup.blocks_received || 0} />
            <Tile label="Outstanding" v={rollup.blocks_outstanding || 0} />
            <Tile label="Replacements due" v={rollup.replacements_outstanding || 0} />
            <Tile label="Growers in total" v={rollup.growers_total || 0} />
          </div>
          <div className="text-[10px] tracking-[0.25em] uppercase text-[var(--bloom-ink-muted)] mb-3">Status overview</div>
        </>
      ) : (
        <h2 className="font-serif text-2xl mb-6">Grower Watering Database</h2>
      )}

      <div className="flex items-center gap-3 mb-5">
        <select value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)} className="bloom-input max-w-xs" data-testid="blocks-status-filter">
          <option value="">All statuses</option>
          {ALL_STATUSES.map((s) => <option key={s.v} value={s.v}>{s.label}</option>)}
        </select>
        <div className="text-[10px] tracking-[0.2em] uppercase text-[var(--bloom-ink-muted)] ml-auto">{profiles.length} grower{profiles.length !== 1 ? "s" : ""}</div>
      </div>

      {loading ? <Empty msg="Loading…" /> : profiles.length === 0 ? (
        <Empty msg="No growers yet. Add growers via the Growers tab — profiles auto-seed on next visit." />
      ) : (
        <div className="space-y-2" data-testid="blocks-grower-list">
          {profiles.map((p) => <GrowerRow key={p.id} p={p} onOpen={() => setEditing(p)} onStatus={setStatus} />)}
        </div>
      )}

      {editing && <BlockEditor initial={editing} onClose={() => setEditing(null)} onSaved={() => { setEditing(null); load(); }} onStatus={setStatus} />}
    </div>
  );
}

function GrowerRow({ p, onOpen, onStatus }) {
  const status = ALL_STATUSES.find((s) => s.v === p.status) || ALL_STATUSES[0];
  const required = p.blocks_required || p.calculated_blocks_required || 0;
  const received = p.blocks_received || 0;
  const pct = required > 0 ? Math.min(100, Math.round((received / required) * 100)) : 0;
  const nextIdx = STATUS_FLOW.findIndex((s) => s.v === p.status);
  const next = p.status !== "replacements_required" && nextIdx >= 0 && nextIdx < STATUS_FLOW.length - 1 ? STATUS_FLOW[nextIdx + 1] : null;
  return (
    <article className="bloom-card p-4" data-testid={`block-row-${p.id}`}>
      <div className="flex items-start gap-4 flex-wrap">
        <Droplets size={18} className="text-[var(--bloom-brand)] mt-1 shrink-0" strokeWidth={1.5} />
        <button onClick={onOpen} className="text-left flex-1 min-w-0 hover:opacity-80">
          <div className="font-serif text-lg leading-tight">{p.farm_name || p.grower_name}</div>
          <div className="text-xs text-[var(--bloom-ink-soft)] mt-0.5">
            {p.grower_name} · {p.region || "no region"} · {received}/{required} blocks · {p.active_subscribers || 0} active subs
          </div>
          {required > 0 && (
            <div className="mt-2 h-1 bg-[var(--bloom-surface)] rounded-full overflow-hidden max-w-md">
              <div className="h-full rounded-full bg-[var(--bloom-brand)]" style={{ width: `${pct}%` }} />
            </div>
          )}
        </button>
        <div className="flex items-center gap-2">
          <span className={`text-[10px] tracking-[0.2em] uppercase border px-2 py-1 ${p.status === "received_by_grower" ? "border-[var(--bloom-ink)] text-[var(--bloom-ink)]" : p.status === "replacements_required" ? "border-[var(--bloom-warning)] text-[var(--bloom-warning)]" : "border-[var(--bloom-border)] text-[var(--bloom-ink-soft)]"}`}>{status.label}</span>
          {next && (
            <button onClick={() => onStatus(p.id, next.v)} className="bloom-btn bloom-btn-outline text-xs" data-testid={`block-advance-${p.id}`} title={`Advance to ${next.label}`}>
              <ArrowRight size={12} /> {next.label}
            </button>
          )}
        </div>
      </div>
    </article>
  );
}

function BlockEditor({ initial, onClose, onSaved, onStatus }) {
  const [form, setForm] = useState(initial);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  const set = (k, v) => setForm((f) => ({ ...f, [k]: v }));

  // Live calculator preview
  const calc = useMemo(() => {
    const active = Number(form.active_subscribers) || 0;
    const forecast = Number(form.forecast_subscribers) || 0;
    const s = Number(form.small_subscribers) || 0;
    const m = Number(form.medium_subscribers) || 0;
    const l = Number(form.large_subscribers) || 0;
    const sparePct = Number(form.spare_pct) || 0;
    const repl = Number(form.replacement_allowance) || 0;
    const sizeWeighted = (s + m + l) > 0 ? s + m * 2 + l * 3 : active;
    const base = sizeWeighted + forecast;
    const mult = { weekly: 1.5, fortnightly: 1.2, monthly: 1.0 }[form.delivery_frequency || "weekly"] || 1.0;
    const rotational = base * mult;
    const spare = Math.ceil((rotational * sparePct) / 100);
    const total = Math.ceil(rotational + spare + repl);
    return { sizeWeighted, base, mult, rotational: Math.round(rotational * 10) / 10, spare, total };
  }, [form]);

  const save = async (e) => {
    e?.preventDefault();
    setBusy(true); setErr("");
    try {
      const payload = {
        active_subscribers: Number(form.active_subscribers) || 0,
        forecast_subscribers: Number(form.forecast_subscribers) || 0,
        small_subscribers: Number(form.small_subscribers) || 0,
        medium_subscribers: Number(form.medium_subscribers) || 0,
        large_subscribers: Number(form.large_subscribers) || 0,
        delivery_frequency: form.delivery_frequency,
        spare_pct: Number(form.spare_pct) || 0,
        replacement_allowance: Number(form.replacement_allowance) || 0,
        blocks_required: Number(form.blocks_required) || 0,
        starter_allocation: Number(form.starter_allocation) || 0,
        blocks_produced: Number(form.blocks_produced) || 0,
        blocks_sent: Number(form.blocks_sent) || 0,
        blocks_received: Number(form.blocks_received) || 0,
        spare_blocks_held: Number(form.spare_blocks_held) || 0,
        delivery_method: form.delivery_method || "",
        tracking_number: form.tracking_number || "",
        dispatch_date: form.dispatch_date || "",
        receive_date: form.receive_date || "",
        internal_notes: form.internal_notes || "",
        grower_feedback: form.grower_feedback || "",
      };
      await api.patch(`/admin/etchery/watering-blocks/${initial.id}`, payload);
      onSaved?.();
    } catch (e2) { setErr(formatApiError(e2.response?.data?.detail)); } finally { setBusy(false); }
  };

  const useCalculated = () => set("blocks_required", calc.total);

  return (
    <div className="fixed inset-0 z-50 bg-[var(--bloom-ink)]/60 backdrop-blur-sm flex items-center justify-center p-4 overflow-y-auto" onClick={onClose} data-testid="block-editor-modal">
      <div className="bg-[var(--bloom-bg)] w-full max-w-3xl my-8" onClick={(e) => e.stopPropagation()}>
        <div className="flex items-center justify-between p-5 border-b border-[var(--bloom-border)]">
          <div className="flex items-center gap-3">
            <Users size={18} strokeWidth={1.5} />
            <div>
              <h2 className="font-serif text-2xl">{form.farm_name || form.grower_name}</h2>
              <div className="text-[10px] tracking-[0.2em] uppercase text-[var(--bloom-ink-muted)]">{form.region}</div>
            </div>
          </div>
          <button onClick={onClose} className="p-1.5 hover:bg-[var(--bloom-surface)]"><X size={16} /></button>
        </div>

        <form onSubmit={save} className="p-6 space-y-5">
          <Section>Subscription snapshot</Section>
          <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
            <NF label="Active subs" v={form.active_subscribers} on={(v) => set("active_subscribers", v)} t="block-active" />
            <NF label="Forecast subs" v={form.forecast_subscribers} on={(v) => set("forecast_subscribers", v)} t="block-forecast" />
            <Field label="Delivery frequency">
              <select value={form.delivery_frequency || "weekly"} onChange={(e) => set("delivery_frequency", e.target.value)} className="bloom-input" data-testid="block-freq">
                {FREQS.map((f) => <option key={f.v} value={f.v}>{f.label}</option>)}
              </select>
            </Field>
            <NF label="Spare %" v={form.spare_pct} on={(v) => set("spare_pct", v)} t="block-spare" />
            <NF label="Small subs" v={form.small_subscribers} on={(v) => set("small_subscribers", v)} t="block-small" />
            <NF label="Medium subs" v={form.medium_subscribers} on={(v) => set("medium_subscribers", v)} t="block-medium" />
            <NF label="Large subs" v={form.large_subscribers} on={(v) => set("large_subscribers", v)} t="block-large" />
            <NF label="Replacement allowance" v={form.replacement_allowance} on={(v) => set("replacement_allowance", v)} t="block-replacement" />
          </div>

          {/* Calculator preview */}
          <div className="bloom-card p-4 bg-[var(--bloom-surface)]" data-testid="block-calc-preview">
            <div className="flex items-center gap-2 mb-3"><Calculator size={14} /><div className="text-[10px] tracking-[0.25em] uppercase text-[var(--bloom-ink-muted)]">Calculator preview</div></div>
            <div className="grid grid-cols-2 md:grid-cols-6 gap-3 text-sm font-serif">
              <Cell label="Size-weighted" v={calc.sizeWeighted} />
              <Cell label="+ Forecast" v={calc.base} />
              <Cell label={`× ${calc.mult} (freq)`} v={calc.rotational} />
              <Cell label="+ Spare" v={calc.spare} />
              <Cell label="+ Replacement" v={form.replacement_allowance || 0} />
              <Cell label="= Total" v={calc.total} bold />
            </div>
            <button type="button" onClick={useCalculated} className="bloom-btn bloom-btn-outline text-xs mt-3" data-testid="block-apply-calc">
              Use {calc.total} as blocks required
            </button>
          </div>

          <Section>Blocks required &amp; production</Section>
          <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
            <NF label="Blocks required (override)" v={form.blocks_required} on={(v) => set("blocks_required", v)} t="block-required" />
            <NF label="Starter allocation" v={form.starter_allocation} on={(v) => set("starter_allocation", v)} />
            <NF label="Produced" v={form.blocks_produced} on={(v) => set("blocks_produced", v)} t="block-produced" />
            <NF label="Sent" v={form.blocks_sent} on={(v) => set("blocks_sent", v)} t="block-sent" />
            <NF label="Received" v={form.blocks_received} on={(v) => set("blocks_received", v)} t="block-received" />
            <NF label="Spare held by grower" v={form.spare_blocks_held} on={(v) => set("spare_blocks_held", v)} />
          </div>

          <Section>Logistics</Section>
          <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
            <Field label="Delivery method"><input value={form.delivery_method || ""} onChange={(e) => set("delivery_method", e.target.value)} className="bloom-input" /></Field>
            <Field label="Tracking number"><input value={form.tracking_number || ""} onChange={(e) => set("tracking_number", e.target.value)} className="bloom-input" /></Field>
            <Field label="Dispatch date"><input type="date" value={form.dispatch_date || ""} onChange={(e) => set("dispatch_date", e.target.value)} className="bloom-input" /></Field>
            <Field label="Receive date"><input type="date" value={form.receive_date || ""} onChange={(e) => set("receive_date", e.target.value)} className="bloom-input" /></Field>
          </div>

          <Section>Notes</Section>
          <Field label="Internal notes"><textarea rows={2} value={form.internal_notes || ""} onChange={(e) => set("internal_notes", e.target.value)} className="bloom-input" /></Field>
          <Field label="Grower feedback"><textarea rows={2} value={form.grower_feedback || ""} onChange={(e) => set("grower_feedback", e.target.value)} className="bloom-input" /></Field>

          <Section>Production status</Section>
          <div className="flex flex-wrap gap-2">
            {ALL_STATUSES.map((s) => (
              <button key={s.v} type="button" onClick={() => onStatus(initial.id, s.v)} disabled={form.status === s.v} className={`px-3 py-1.5 text-xs tracking-[0.15em] uppercase border ${form.status === s.v ? "border-[var(--bloom-ink)] bg-[var(--bloom-surface)]" : "border-[var(--bloom-border)] hover:border-[var(--bloom-ink-soft)]"} ${s.v === "replacements_required" ? "text-[var(--bloom-warning)]" : ""}`} data-testid={`block-status-${s.v}`}>{s.label}</button>
            ))}
          </div>

          {form.replacement_history?.length > 0 && (
            <>
              <Section>Replacement history</Section>
              <ol className="space-y-2 text-xs font-serif">
                {[...form.replacement_history].reverse().map((r, i) => (
                  <li key={`${r.at}-${i}`} className="border-l-2 border-[var(--bloom-warning)] pl-3">
                    <div className="text-[10px] tracking-[0.2em] uppercase text-[var(--bloom-ink-muted)]">{new Date(r.at).toLocaleDateString()} · {r.by_name}</div>
                    <div><strong>{r.count}</strong> replacement blocks — {r.reason}</div>
                  </li>
                ))}
              </ol>
            </>
          )}

          {err && <div className="flex items-center gap-2 text-sm text-[var(--bloom-accent)] font-serif italic"><AlertCircle size={14} /> {err}</div>}
          <div className="flex justify-end gap-2 pt-2">
            <button type="button" onClick={onClose} className="bloom-btn bloom-btn-ghost">Cancel</button>
            <button type="submit" disabled={busy} className="bloom-btn bloom-btn-primary" data-testid="block-save"><Save size={12} /> {busy ? "Saving…" : "Save"}</button>
          </div>
        </form>
      </div>
    </div>
  );
}

function Section({ children }) { return <div className="text-[10px] tracking-[0.25em] uppercase text-[var(--bloom-ink-muted)] pt-2">{children}</div>; }
function Field({ label, children }) { return <div><div className="bloom-label mb-1.5">{label}</div>{children}</div>; }
function NF({ label, v, on, t }) { return <Field label={label}><input type="number" min="0" value={v ?? 0} onChange={(e) => on(e.target.value)} className="bloom-input" data-testid={t} /></Field>; }
function Cell({ label, v, bold }) { return <div><div className="text-[9px] tracking-[0.2em] uppercase text-[var(--bloom-ink-muted)]">{label}</div><div className={`${bold ? "font-serif text-xl" : "font-serif text-base"} mt-0.5`}>{v}</div></div>; }
function Tile({ label, v, accent }) { return <div className="bloom-card p-4"><div className="bloom-label mb-2">{label}</div><div className={`font-serif text-2xl ${accent ? "text-[var(--bloom-brand)]" : ""}`}>{v}</div></div>; }
function Empty({ msg }) { return <div className="bloom-card p-14 text-center font-serif italic text-[var(--bloom-ink-muted)]">{msg}</div>; }
