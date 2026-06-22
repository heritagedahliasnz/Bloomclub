/**
 * Admin Grower Profile Editor.
 * Edits the public-facing grower profile and toggles publish state.
 */
import React, { useEffect, useState } from "react";
import api, { formatApiError } from "@/lib/api";
import { X, Save, Eye, EyeOff, AlertCircle, Check, Plus, Trash2, ImagePlus } from "lucide-react";
import NZTerritoryMap from "@/components/NZTerritoryMap";

const NZ_REGIONS = [
  "Northland", "Auckland", "Waikato", "Bay of Plenty", "Gisborne",
  "Taranaki", "Manawatu-Whanganui", "Hawke's Bay", "Wellington",
  "Tasman", "Nelson", "Marlborough", "West Coast", "Canterbury",
  "Otago", "Southland",
];

export default function GrowerProfileEditor({ growerId, onClose }) {
  const [profile, setProfile] = useState(null);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [err, setErr] = useState("");
  const [msg, setMsg] = useState("");
  const [varietyDraft, setVarietyDraft] = useState("");
  const [galleryDraft, setGalleryDraft] = useState("");

  useEffect(() => {
    (async () => {
      try {
        const { data } = await api.get(`/admin/growers/${growerId}/profile`);
        setProfile(data.profile);
      } catch (e) {
        setErr(formatApiError(e.response?.data?.detail));
      } finally {
        setLoading(false);
      }
    })();
  }, [growerId]);

  const set = (k, v) => setProfile((p) => ({ ...p, [k]: v }));

  const save = async () => {
    setSaving(true); setErr(""); setMsg("");
    try {
      const body = { ...profile };
      delete body.id; delete body.grower_id; delete body.user_id;
      delete body.published_at; delete body.created_at; delete body.updated_at;
      const { data } = await api.patch(`/admin/growers/${growerId}/profile`, body);
      setProfile(data.profile);
      setMsg("Profile saved.");
      setTimeout(() => setMsg(""), 2500);
    } catch (e) {
      setErr(formatApiError(e.response?.data?.detail));
    } finally {
      setSaving(false);
    }
  };

  const togglePublish = async () => {
    if (!profile) return;
    setSaving(true); setErr(""); setMsg("");
    try {
      const url = profile.show_on_public_site ? "unpublish" : "publish";
      await api.post(`/admin/growers/${growerId}/${url}`);
      const { data } = await api.get(`/admin/growers/${growerId}/profile`);
      setProfile(data.profile);
      setMsg(profile.show_on_public_site ? "Removed from public site." : "Published live on the public site.");
      setTimeout(() => setMsg(""), 2500);
    } catch (e) {
      setErr(formatApiError(e.response?.data?.detail));
    } finally {
      setSaving(false);
    }
  };

  const addVariety = () => {
    if (!varietyDraft.trim()) return;
    setProfile((p) => ({ ...p, varieties: [...(p.varieties || []), varietyDraft.trim()] }));
    setVarietyDraft("");
  };
  const removeVariety = (idx) => setProfile((p) => ({ ...p, varieties: (p.varieties || []).filter((_, i) => i !== idx) }));

  const addGallery = () => {
    if (!galleryDraft.trim()) return;
    setProfile((p) => ({ ...p, gallery_urls: [...(p.gallery_urls || []), galleryDraft.trim()] }));
    setGalleryDraft("");
  };
  const removeGallery = (idx) => setProfile((p) => ({ ...p, gallery_urls: (p.gallery_urls || []).filter((_, i) => i !== idx) }));

  if (loading) {
    return (
      <Overlay onClose={onClose}>
        <div className="font-serif italic text-[var(--bloom-ink-muted)] text-center py-20">Loading profile...</div>
      </Overlay>
    );
  }
  if (!profile) {
    return (
      <Overlay onClose={onClose}>
        <div className="font-serif italic text-[var(--bloom-accent)] text-center py-20">{err || "Could not load profile"}</div>
      </Overlay>
    );
  }

  const published = profile.show_on_public_site;

  return (
    <Overlay onClose={onClose}>
      <div className="sticky top-0 z-10 flex items-center justify-between p-4 border-b border-[var(--bloom-border)] bg-[var(--bloom-bg)]">
        <button onClick={onClose} className="bloom-btn bloom-btn-outline !text-xs" data-testid="profile-editor-close">
          <X size={14} className="mr-1.5 inline" /> Close
        </button>
        <div className="flex items-center gap-2">
          <button
            onClick={togglePublish}
            disabled={saving}
            className={`bloom-btn !text-xs ${published ? "bloom-btn-outline" : "bloom-btn-primary"}`}
            data-testid="profile-toggle-publish"
          >
            {published ? <><EyeOff size={12} className="mr-1.5 inline" /> Hide from site</> : <><Eye size={12} className="mr-1.5 inline" /> Publish to site</>}
          </button>
          <button onClick={save} disabled={saving} className="bloom-btn bloom-btn-primary !text-xs" data-testid="profile-save">
            <Save size={12} className="mr-1.5 inline" /> {saving ? "Saving..." : "Save changes"}
          </button>
        </div>
      </div>

      <div className="p-6 md:p-10 max-w-3xl">
        <div className="bloom-divider mb-4 text-left">✦ Grower Profile Editor ✦</div>
        <h2 className="font-serif text-4xl mb-1">{profile.display_name || profile.farm_name || "Untitled grower"}</h2>
        <div className="font-serif italic text-sm text-[var(--bloom-ink-soft)] mb-6">
          {published ? <span className="inline-flex items-center gap-1.5 text-[var(--bloom-brand)]"><Check size={12} /> Live on the public site</span> : "Draft, hidden from the public site"}
        </div>

        {err && <div className="mb-4 p-3 border border-[var(--bloom-accent)] text-[var(--bloom-accent)] font-serif italic flex items-center gap-2"><AlertCircle size={14} /> {err}</div>}
        {msg && <div className="mb-4 p-3 border border-[var(--bloom-brand)] text-[var(--bloom-brand)] font-serif italic flex items-center gap-2"><Check size={14} /> {msg}</div>}

        <Section title="Identity">
          <div className="grid grid-cols-1 md:grid-cols-2 gap-5">
            <Field label="Display name"><input className="bloom-input" value={profile.display_name || ""} onChange={(e) => set("display_name", e.target.value)} data-testid="profile-display-name" /></Field>
            <Field label="Farm name"><input className="bloom-input" value={profile.farm_name || ""} onChange={(e) => set("farm_name", e.target.value)} /></Field>
            <Field label="Tagline (one line)"><input className="bloom-input" value={profile.tagline || ""} onChange={(e) => set("tagline", e.target.value)} placeholder="Heritage dahlias from the Hawkes Bay sun." /></Field>
            <Field label="Instagram handle"><input className="bloom-input" value={profile.instagram_handle || ""} onChange={(e) => set("instagram_handle", e.target.value)} placeholder="@heritagebloom" /></Field>
            <div className="md:col-span-2">
              <Field label="Website"><input className="bloom-input" value={profile.website_url || ""} onChange={(e) => set("website_url", e.target.value)} placeholder="https://" /></Field>
            </div>
          </div>
        </Section>

        <Section title="Territory">
          <div className="grid grid-cols-1 md:grid-cols-2 gap-5">
            <Field label="Region">
              <select className="bloom-input" value={profile.region || ""} onChange={(e) => set("region", e.target.value)} data-testid="profile-region">
                <option value="">Choose region</option>
                {NZ_REGIONS.map((r) => <option key={r} value={r}>{r}</option>)}
              </select>
            </Field>
            <Field label="Town / city"><input className="bloom-input" value={profile.town_city || ""} onChange={(e) => set("town_city", e.target.value)} placeholder="Havelock North" /></Field>
          </div>
          <div className="mt-4">
            <NZTerritoryMap pins={profile.region ? [{ region: profile.region, count: 1 }] : []} activeRegion={profile.region} size="compact" showLegend={false} />
          </div>
        </Section>

        <Section title="Story">
          <Field label="Vision / about (shown publicly)">
            <textarea rows={5} className="bloom-input" style={{ resize: "vertical" }} value={profile.story || ""} onChange={(e) => set("story", e.target.value)} />
          </Field>
        </Section>

        <Section title="Varieties grown">
          <div className="flex gap-2 mb-3">
            <input className="bloom-input" placeholder="e.g. Cafe au Lait" value={varietyDraft} onChange={(e) => setVarietyDraft(e.target.value)} onKeyDown={(e) => e.key === "Enter" && (e.preventDefault(), addVariety())} />
            <button onClick={addVariety} className="bloom-btn bloom-btn-outline !text-xs"><Plus size={12} className="mr-1 inline" /> Add</button>
          </div>
          <div className="flex flex-wrap gap-2">
            {(profile.varieties || []).map((v, i) => (
              <span key={`${v}-${i}`} className="inline-flex items-center gap-1.5 px-3 py-1.5 bg-[var(--bloom-surface)] text-[var(--bloom-ink)] text-xs font-serif italic" style={{ borderRadius: 999 }}>
                {v}
                <button onClick={() => removeVariety(i)} className="opacity-60 hover:opacity-100"><X size={10} /></button>
              </span>
            ))}
          </div>
        </Section>

        <Section title="Hero photo">
          <Field label="Hero image URL"><input className="bloom-input" value={profile.hero_photo_url || ""} onChange={(e) => set("hero_photo_url", e.target.value)} placeholder="https://..." /></Field>
          {profile.hero_photo_url && (
            <div className="mt-3 aspect-[16/9] overflow-hidden bg-[var(--bloom-surface)] border border-[var(--bloom-border)]">
              <img src={profile.hero_photo_url} alt="" className="w-full h-full object-cover" />
            </div>
          )}
        </Section>

        <Section title="Gallery">
          <div className="flex gap-2 mb-3">
            <input className="bloom-input" placeholder="https://image-url..." value={galleryDraft} onChange={(e) => setGalleryDraft(e.target.value)} onKeyDown={(e) => e.key === "Enter" && (e.preventDefault(), addGallery())} />
            <button onClick={addGallery} className="bloom-btn bloom-btn-outline !text-xs"><ImagePlus size={12} className="mr-1 inline" /> Add</button>
          </div>
          {(profile.gallery_urls || []).length > 0 && (
            <div className="grid grid-cols-2 md:grid-cols-3 gap-3">
              {profile.gallery_urls.map((u, i) => (
                <div key={`${u}-${i}`} className="relative aspect-square overflow-hidden bg-[var(--bloom-surface)] border border-[var(--bloom-border)]">
                  <img src={u} alt="" className="w-full h-full object-cover" />
                  <button onClick={() => removeGallery(i)} className="absolute top-1 right-1 p-1 bg-[var(--bloom-ink)]/80 text-white">
                    <Trash2 size={10} />
                  </button>
                </div>
              ))}
            </div>
          )}
        </Section>

        <Section title="Visibility toggles">
          <Toggle label="Show on public Meet the Growers page" checked={profile.show_on_public_site} onChange={(v) => set("show_on_public_site", v)} />
          <Toggle label="Show on public Territory map" checked={profile.show_in_territory_map} onChange={(v) => set("show_in_territory_map", v)} />
          <Toggle label="Available for subscriber matching" checked={profile.show_in_subscriber_match} onChange={(v) => set("show_in_subscriber_match", v)} />
        </Section>
      </div>
    </Overlay>
  );
}

function Overlay({ children, onClose }) {
  return (
    <div className="fixed inset-0 z-50 bg-[var(--bloom-ink)]/60 backdrop-blur-sm" onClick={onClose} data-testid="grower-profile-editor">
      <div className="absolute right-0 top-0 bottom-0 w-full md:w-[800px] bg-[var(--bloom-bg)] overflow-y-auto" onClick={(e) => e.stopPropagation()}>
        {children}
      </div>
    </div>
  );
}

function Section({ title, children }) {
  return (
    <div className="mt-8">
      <h3 className="text-[10px] tracking-[0.25em] uppercase text-[var(--bloom-ink-muted)] mb-3">{title}</h3>
      <div className="bloom-card p-5">{children}</div>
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

function Toggle({ label, checked, onChange }) {
  return (
    <label className="flex items-center justify-between py-2.5 cursor-pointer">
      <span className="font-serif text-base">{label}</span>
      <input
        type="checkbox"
        className="w-5 h-5"
        checked={!!checked}
        onChange={(e) => onChange(e.target.checked)}
      />
    </label>
  );
}
