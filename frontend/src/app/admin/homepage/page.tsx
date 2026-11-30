"use client";

import { useState } from "react";

import { useAction, useStaffData } from "@/components/admin/hooks";
import { Notice } from "@/components/admin/stock/shared";
import type { Banner, HomeSection, HomepageAdmin, InstagramPost } from "@/components/admin/stock/types";
import { Button, Card, Empty, ErrorNote, Field, PageTitle, Spinner, StatusBadge } from "@/components/admin/ui";
import { ApiError, mediaUrl } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { dateTime } from "@/lib/format";

function move<T>(list: T[], i: number, by: -1 | 1): T[] {
  const j = i + by;
  if (j < 0 || j >= list.length) return list;
  const next = [...list];
  [next[i], next[j]] = [next[j], next[i]];
  return next;
}

/** Keep keyboard focus on the arrow the user pressed after the row moves. */
function refocus(id: string) {
  requestAnimationFrame(() => document.getElementById(id)?.focus());
}

function fieldErrors(error: unknown): Record<string, string> {
  return error instanceof ApiError ? Object.fromEntries(error.fieldErrors.map((d) => [d.field, d.message.replace(/^Value error, /, "")])) : {};
}

function MoveButtons({ id, index, count, label, onMove, disabled }: {
  id: string; index: number; count: number; label: string; onMove: (by: -1 | 1) => void; disabled?: boolean;
}) {
  return (
    <span className="inline-flex gap-1">
      <Button id={`${id}-up`} variant="secondary" className="min-h-11 min-w-11" aria-label={`Move ${label} up`} disabled={disabled || index === 0}
        onClick={() => { onMove(-1); refocus(index - 1 === 0 ? `${id}-down` : `${id}-up`); }}>↑</Button>
      <Button id={`${id}-down`} variant="secondary" className="min-h-11 min-w-11" aria-label={`Move ${label} down`} disabled={disabled || index === count - 1}
        onClick={() => { onMove(1); refocus(index + 1 === count - 1 ? `${id}-up` : `${id}-down`); }}>↓</Button>
    </span>
  );
}

// ---------------- sections ----------------
function Sections({ initial, onSaved }: { initial: HomeSection[]; onSaved: (s: HomeSection[]) => void }) {
  const { call } = useAuth();
  const { busy, error, run } = useAction();
  const [list, setList] = useState(initial);
  const [saved, setSaved] = useState(false);
  const dirty = JSON.stringify(list.map(({ key, is_visible, title }) => [key, is_visible, title ?? ""]))
    !== JSON.stringify(initial.map(({ key, is_visible, title }) => [key, is_visible, title ?? ""]));
  const set = (i: number, p: Partial<HomeSection>) => { setList(list.map((s, n) => (n === i ? { ...s, ...p } : s))); setSaved(false); };
  const fe = fieldErrors(error);
  return (
    <Card title="Sections (top to bottom)" actions={
      <div className="flex gap-2">
        {dirty && <Button variant="ghost" onClick={() => setList(initial)}>Undo</Button>}
        <Button disabled={!dirty || busy} onClick={() => run(async () => {
          const r = await call<HomeSection[]>("/admin/homepage/sections", {
            method: "PUT", body: { sections: list.map((s) => ({ key: s.key, is_visible: s.is_visible, title: s.title?.trim() || null })) },
          });
          setList(r);
          setSaved(true);
          onSaved(r);
        })}>{busy ? "Saving…" : "Save sections"}</Button>
      </div>
    }>
      <ol className="space-y-2">
        {list.map((s, i) => (
          <li key={s.key} className={`grid gap-2 rounded border border-line p-2 sm:grid-cols-[auto_1fr_1fr_auto] sm:items-center ${s.is_visible ? "" : "opacity-60"}`}>
            <MoveButtons id={`sec-${s.key}`} index={i} count={list.length} label={s.label} onMove={(by) => { setList(move(list, i, by)); setSaved(false); }} />
            <span className="font-medium">{i + 1}. {s.label}</span>
            <span>
              <input className={`field-input ${fe[`sections.${i}.title`] ? "!border-rani" : ""}`} maxLength={80} placeholder="Heading (leave empty for the default)"
                aria-label={`Heading for ${s.label}`} value={s.title ?? ""} onChange={(e) => set(i, { title: e.target.value })} />
              {fe[`sections.${i}.title`] && <span className="text-xs text-rani">{fe[`sections.${i}.title`]}</span>}
            </span>
            <label className="flex min-h-11 items-center gap-2 text-sm">
              <input type="checkbox" className="h-5 w-5" checked={s.is_visible} onChange={(e) => set(i, { is_visible: e.target.checked })} />
              Shown
            </label>
          </li>
        ))}
      </ol>
      <div className="mt-3 space-y-2">
        <ErrorNote error={error} />
        {saved && !dirty && <Notice>Homepage sections saved.</Notice>}
      </div>
    </Card>
  );
}

// ---------------- banners ----------------
function toLocal(iso: string | null): string {
  if (!iso) return "";
  const d = new Date(iso);
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`;
}
const fromLocal = (v: string) => (v ? new Date(v).toISOString() : null);

type BannerForm = { title: string; subtitle: string; link_path: string; link_label: string; image_alt: string; starts_at: string; ends_at: string; is_active: boolean };
const blankBanner: BannerForm = { title: "", subtitle: "", link_path: "", link_label: "", image_alt: "", starts_at: "", ends_at: "", is_active: true };

function BannerEditor({ banner, onDone, onCancel }: { banner?: Banner; onDone: () => void; onCancel: () => void }) {
  const { call } = useAuth();
  const { busy, error, run } = useAction();
  const [f, setF] = useState<BannerForm>(banner ? {
    title: banner.title, subtitle: banner.subtitle ?? "", link_path: banner.link_path ?? "", link_label: banner.link_label ?? "",
    image_alt: banner.image_alt ?? "", starts_at: toLocal(banner.starts_at), ends_at: toLocal(banner.ends_at), is_active: banner.is_active,
  } : blankBanner);
  const [file, setFile] = useState<File | null>(null);
  // Once created, retries update the same banner (e.g. if only the image upload failed).
  const [id, setId] = useState<number | undefined>(banner?.id);
  const fe = fieldErrors(error);
  const text = (k: keyof BannerForm, props: React.InputHTMLAttributes<HTMLInputElement> = {}) => (
    <input className="field-input" value={f[k] as string} onChange={(e) => setF({ ...f, [k]: e.target.value })} {...props} />
  );
  return (
    <form className="space-y-3 rounded border border-line bg-mist p-3" onSubmit={(e) => {
      e.preventDefault();
      void run(async () => {
        const body = {
          title: f.title.trim(), subtitle: f.subtitle || null, link_path: f.link_path || null, link_label: f.link_label || null,
          image_alt: f.image_alt || null, starts_at: fromLocal(f.starts_at), ends_at: fromLocal(f.ends_at), is_active: f.is_active,
        };
        const saved = await call<Banner>(id ? `/admin/homepage/banners/${id}` : "/admin/homepage/banners", { method: id ? "PUT" : "POST", body });
        setId(saved.id);
        if (file) {
          const form = new FormData();
          form.append("file", file);
          await call<Banner>(`/admin/homepage/banners/${saved.id}/image`, { form });
        }
        onDone();
      });
    }}>
      <div className="grid gap-3 sm:grid-cols-2">
        <Field label="Title" error={fe.title}>{text("title", { required: true, minLength: 2, maxLength: 120 })}</Field>
        <Field label="Subtitle (optional)" error={fe.subtitle}>{text("subtitle", { maxLength: 300 })}</Field>
        <Field label="Button opens page (optional)" hint="A page on this site, e.g. /collections/banarasi" error={fe.link_path}>{text("link_path", { maxLength: 300, placeholder: "/sarees?occasion=Wedding" })}</Field>
        <Field label="Button text (optional)" error={fe.link_label}>{text("link_label", { maxLength: 40 })}</Field>
        <Field label="Show from (optional)" error={fe.starts_at}>{text("starts_at", { type: "datetime-local" })}</Field>
        <Field label="Show until (optional)" error={fe.ends_at}>{text("ends_at", { type: "datetime-local" })}</Field>
        <Field label={banner?.image_url ? "Replace image (optional)" : "Image (optional)"} hint="JPEG, PNG or WebP">
          <input className="field-input" type="file" accept="image/jpeg,image/png,image/webp" onChange={(e) => setFile(e.target.files?.[0] ?? null)} />
        </Field>
        <Field label="Image description for screen readers" error={fe.image_alt}>{text("image_alt", { maxLength: 200 })}</Field>
      </div>
      <label className="flex min-h-11 items-center gap-2 text-sm">
        <input type="checkbox" className="h-5 w-5" checked={f.is_active} onChange={(e) => setF({ ...f, is_active: e.target.checked })} /> Active (shown during its dates)
      </label>
      <ErrorNote error={error} />
      <div className="flex gap-2">
        <Button type="submit" disabled={busy}>{busy ? "Saving…" : banner ? "Save banner" : "Add banner"}</Button>
        <Button variant="ghost" onClick={onCancel}>Cancel</Button>
      </div>
    </form>
  );
}

const BANNER_TONE = { live: "published", scheduled: "submitted", ended: "archived", hidden: "draft" } as const;

function Banners({ banners, onChange }: { banners: Banner[]; onChange: (h?: HomepageAdmin) => void }) {
  const { call } = useAuth();
  const { busy, error, run } = useAction();
  const [editing, setEditing] = useState<number | "new" | null>(null);
  const reorder = (i: number, by: -1 | 1) => run(async () => {
    const ids = move(banners, i, by).map((b) => b.id);
    onChange(await call<HomepageAdmin>("/admin/homepage/banners/order", { method: "PUT", body: { ids } }));
  });
  return (
    <Card title="Promotional banners" actions={editing === null && <Button onClick={() => setEditing("new")}>Add banner</Button>}>
      {editing === "new" && <div className="mb-3"><BannerEditor onDone={() => { setEditing(null); onChange(); }} onCancel={() => { setEditing(null); onChange(); }} /></div>}
      {banners.length === 0 && editing !== "new" ? <Empty title="No banners">Banners appear in the &ldquo;Promotional banners&rdquo; section.</Empty> : (
        <ol className="space-y-2">
          {banners.map((b, i) => (
            <li key={b.id} className="rounded border border-line p-3">
              {editing === b.id ? <BannerEditor banner={b} onDone={() => { setEditing(null); onChange(); }} onCancel={() => { setEditing(null); onChange(); }} /> : (
                <div className="flex flex-wrap items-start gap-3">
                  <MoveButtons id={`ban-${b.id}`} index={i} count={banners.length} label={b.title} disabled={busy} onMove={(by) => reorder(i, by)} />
                  {b.thumb_url ? (
                    // eslint-disable-next-line @next/next/no-img-element
                    <img src={mediaUrl(b.thumb_url) ?? ""} alt={b.image_alt ?? ""} className="h-16 w-28 rounded object-cover" />
                  ) : <span className="grid h-16 w-28 place-items-center rounded bg-mist text-xs text-muted">No image</span>}
                  <div className="min-w-0 flex-1">
                    <p className="font-semibold">{b.title} <StatusBadge status={BANNER_TONE[b.status]} label={b.status} /></p>
                    {b.subtitle && <p className="text-sm text-muted">{b.subtitle}</p>}
                    <p className="text-xs text-muted">
                      {b.link_path && <>Button: {b.link_label || "Open"} → {b.link_path}. </>}
                      {b.starts_at && <>From {dateTime(b.starts_at)}. </>}{b.ends_at && <>Until {dateTime(b.ends_at)}.</>}
                    </p>
                  </div>
                  <div className="flex flex-wrap gap-1">
                    <Button variant="secondary" onClick={() => setEditing(b.id)}>Edit</Button>
                    {b.image_url && <Button variant="ghost" disabled={busy} onClick={() => confirm(`Remove the image from "${b.title}"?`) && run(async () => {
                      await call(`/admin/homepage/banners/${b.id}/image`, { method: "DELETE" });
                      onChange();
                    })}>Remove image</Button>}
                    <Button variant="ghost" className="!text-rani" disabled={busy} onClick={() => confirm(`Delete banner "${b.title}"?`) && run(async () => {
                      await call(`/admin/homepage/banners/${b.id}`, { method: "DELETE" });
                      onChange();
                    })}>Delete</Button>
                  </div>
                </div>
              )}
            </li>
          ))}
        </ol>
      )}
      <div className="mt-3"><ErrorNote error={error} /></div>
    </Card>
  );
}

// ---------------- Instagram ----------------
function InstagramEditor({ post, onDone, onCancel }: { post?: InstagramPost; onDone: () => void; onCancel: () => void }) {
  const { call } = useAuth();
  const { busy, error, run } = useAction();
  const [url, setUrl] = useState(post?.url ?? "");
  const [caption, setCaption] = useState(post?.caption ?? "");
  const [active, setActive] = useState(post?.is_active ?? true);
  const [file, setFile] = useState<File | null>(null);
  const [id, setId] = useState<number | undefined>(post?.id);
  const fe = fieldErrors(error);
  return (
    <form className="space-y-3 rounded border border-line bg-mist p-3" onSubmit={(e) => {
      e.preventDefault();
      void run(async () => {
        const saved = await call<InstagramPost>(id ? `/admin/homepage/instagram/${id}` : "/admin/homepage/instagram",
          { method: id ? "PUT" : "POST", body: { url: url.trim(), caption: caption || null, is_active: active } });
        setId(saved.id);
        if (file) {
          const form = new FormData();
          form.append("file", file);
          await call(`/admin/homepage/instagram/${saved.id}/image`, { form });
        }
        onDone();
      });
    }}>
      <div className="grid gap-3 sm:grid-cols-2">
        <Field label="Post or reel link" hint="e.g. https://www.instagram.com/reel/ABC123/" error={fe.url}>
          <input className="field-input" type="url" required maxLength={300} value={url} onChange={(e) => setUrl(e.target.value)} />
        </Field>
        <Field label="Caption (optional)" error={fe.caption}><input className="field-input" maxLength={200} value={caption} onChange={(e) => setCaption(e.target.value)} /></Field>
        <Field label={post?.thumb_url ? "Replace thumbnail (optional)" : "Thumbnail (optional)"}>
          <input className="field-input" type="file" accept="image/jpeg,image/png,image/webp" onChange={(e) => setFile(e.target.files?.[0] ?? null)} />
        </Field>
        <label className="flex min-h-11 items-center gap-2 text-sm sm:mt-6">
          <input type="checkbox" className="h-5 w-5" checked={active} onChange={(e) => setActive(e.target.checked)} /> Shown on the homepage
        </label>
      </div>
      <ErrorNote error={error} />
      <div className="flex gap-2">
        <Button type="submit" disabled={busy}>{busy ? "Saving…" : post ? "Save" : "Add post"}</Button>
        <Button variant="ghost" onClick={onCancel}>Cancel</Button>
      </div>
    </form>
  );
}

function Instagram({ posts, onChange }: { posts: InstagramPost[]; onChange: (h?: HomepageAdmin) => void }) {
  const { call } = useAuth();
  const { busy, error, run } = useAction();
  const [editing, setEditing] = useState<number | "new" | null>(null);
  const reorder = (i: number, by: -1 | 1) => run(async () => {
    onChange(await call<HomepageAdmin>("/admin/homepage/instagram/order", { method: "PUT", body: { ids: move(posts, i, by).map((p) => p.id) } }));
  });
  return (
    <Card title="Instagram posts and reels" actions={editing === null && <Button onClick={() => setEditing("new")}>Add post</Button>}>
      {editing === "new" && <div className="mb-3"><InstagramEditor onDone={() => { setEditing(null); onChange(); }} onCancel={() => { setEditing(null); onChange(); }} /></div>}
      {posts.length === 0 && editing !== "new" ? <Empty title="No Instagram posts" /> : (
        <ol className="space-y-2">
          {posts.map((p, i) => (
            <li key={p.id} className="rounded border border-line p-3">
              {editing === p.id ? <InstagramEditor post={p} onDone={() => { setEditing(null); onChange(); }} onCancel={() => { setEditing(null); onChange(); }} /> : (
                <div className="flex flex-wrap items-center gap-3">
                  <MoveButtons id={`ig-${p.id}`} index={i} count={posts.length} label={p.caption || p.url} disabled={busy} onMove={(by) => reorder(i, by)} />
                  {p.thumb_url ? (
                    // eslint-disable-next-line @next/next/no-img-element
                    <img src={mediaUrl(p.thumb_url) ?? ""} alt="" className="h-14 w-14 rounded object-cover" />
                  ) : <span className="grid h-14 w-14 place-items-center rounded bg-mist text-xs text-muted">No image</span>}
                  <div className="min-w-0 flex-1">
                    <a className="break-all text-sm text-neel underline" href={p.url} target="_blank" rel="noreferrer">{p.url}</a>
                    {p.caption && <p className="text-sm">{p.caption}</p>}
                    {!p.is_active && <StatusBadge status="draft" label="Hidden" />}
                  </div>
                  <div className="flex gap-1">
                    <Button variant="secondary" onClick={() => setEditing(p.id)}>Edit</Button>
                    <Button variant="ghost" className="!text-rani" disabled={busy} onClick={() => confirm("Delete this Instagram post from the homepage?") && run(async () => {
                      await call(`/admin/homepage/instagram/${p.id}`, { method: "DELETE" });
                      onChange();
                    })}>Delete</Button>
                  </div>
                </div>
              )}
            </li>
          ))}
        </ol>
      )}
      <div className="mt-3"><ErrorNote error={error} /></div>
    </Card>
  );
}

export default function HomepagePage() {
  const { data, setData, error, loading, reload } = useStaffData<HomepageAdmin>("/admin/homepage");
  const update = (h?: HomepageAdmin) => (h ? setData(h) : reload());
  return (
    <>
      <PageTitle title="Homepage" />
      <ErrorNote error={error} />
      {loading ? <Spinner /> : data && (
        <div className="space-y-6">
          <Sections initial={data.sections} onSaved={(sections) => setData({ ...data, sections })} />
          <Banners banners={data.banners} onChange={update} />
          <Instagram posts={data.instagram} onChange={update} />
        </div>
      )}
    </>
  );
}
