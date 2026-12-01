"use client";

import { useState } from "react";

import { useAction, useStaffData } from "@/components/admin/hooks";
import { Button, Card, ErrorNote, Field, PageTitle, Spinner, StatusBadge } from "@/components/admin/ui";
import { useAuth } from "@/lib/auth";
import { dateTime } from "@/lib/format";
import type { Staff } from "@/lib/types";

function CreateStaff({ onDone }: { onDone: () => void }) {
  const { call } = useAuth();
  const { busy, error, run } = useAction();
  const [f, setF] = useState({ full_name: "", email: "", phone: "", password: "", role: "worker" });
  return (
    <Card title="Add staff member">
      <form className="grid gap-3 md:grid-cols-5" onSubmit={(e) => {
        e.preventDefault();
        void run(async () => {
          await call("/admin/users", { body: { full_name: f.full_name, email: f.email, phone: f.phone || null, password: f.password, roles: [f.role] } });
          setF({ full_name: "", email: "", phone: "", password: "", role: "worker" });
          onDone();
        });
      }}>
        <Field label="Full name"><input className="field-input" required value={f.full_name} onChange={(e) => setF({ ...f, full_name: e.target.value })} /></Field>
        <Field label="Email"><input className="field-input" type="email" required value={f.email} onChange={(e) => setF({ ...f, email: e.target.value })} /></Field>
        <Field label="Temporary password" hint="10+ characters, letters and numbers"><input className="field-input" type="text" required minLength={10} value={f.password} onChange={(e) => setF({ ...f, password: e.target.value })} autoComplete="new-password" /></Field>
        <Field label="Role">
          <select className="field-input" value={f.role} onChange={(e) => setF({ ...f, role: e.target.value })}>
            <option value="worker">Contributor (worker)</option><option value="admin">Admin</option>
          </select>
        </Field>
        <div className="flex items-end"><Button type="submit" disabled={busy} className="w-full py-2.5">{busy ? "Adding…" : "Add"}</Button></div>
        <div className="md:col-span-5"><ErrorNote error={error} /></div>
      </form>
    </Card>
  );
}

function StaffRow({ u, onDone, isMe }: { u: Staff; onDone: () => void; isMe: boolean }) {
  const { call } = useAuth();
  const { busy, error, run } = useAction();
  const update = (body: Record<string, unknown>) => run(async () => { await call(`/admin/users/${u.id}`, { method: "PATCH", body }); onDone(); });
  return (
    <tr className={u.is_active ? "" : "opacity-60"}>
      <td className="px-3 py-2"><p className="font-medium">{u.full_name}{isMe && " (you)"}</p><p className="text-xs text-muted">{u.email}</p></td>
      <td className="px-3 py-2">
        <select className="field-input w-auto !py-1" value={u.roles.includes("admin") ? (u.roles.includes("worker") ? "both" : "admin") : "worker"} disabled={busy}
          onChange={(e) => update({ roles: e.target.value === "both" ? ["admin", "worker"] : [e.target.value] })} aria-label="Role">
          <option value="worker">Contributor</option><option value="admin">Admin</option><option value="both">Admin and contributor</option>
        </select>
      </td>
      <td className="px-3 py-2">{u.is_active ? <StatusBadge status="published" label="Active" /> : <StatusBadge status="archived" label="Disabled" />}</td>
      <td className="px-3 py-2 text-muted">{u.last_login_at ? dateTime(u.last_login_at) : "Never"}</td>
      <td className="px-3 py-2 text-right">
        {!isMe && <Button variant="ghost" disabled={busy} onClick={() => update({ is_active: !u.is_active })}>{u.is_active ? "Disable" : "Enable"}</Button>}
        <Button variant="ghost" disabled={busy} onClick={() => {
          const pw = prompt(`New temporary password for ${u.full_name} (10+ characters, letters and numbers)`);
          if (pw) void update({ password: pw });
        }}>Reset password</Button>
        {!isMe && u.has_login && (
          <Button variant="ghost" disabled={busy} onClick={() => {
            if (!confirm(`Reset two-step login for ${u.full_name}? Their authenticator apps stop working and they set one up again at next sign-in. Only do this if you have confirmed who is asking (for example, they lost their phone).`)) return;
            void run(async () => {
              await call(`/admin/users/${u.id}/reset-mfa`, { method: "POST" });
              alert(`Two-step login reset for ${u.full_name}. They are signed out and will set up an authenticator at next sign-in.`);
              onDone();
            });
          }}>Reset two-step login</Button>
        )}
        <ErrorNote error={error} />
      </td>
    </tr>
  );
}

export default function UsersPage() {
  const { me } = useAuth();
  const { data, error, loading, reload } = useStaffData<Staff[]>("/admin/users");
  return (
    <>
      <PageTitle title="Staff" />
      <div className="space-y-6">
        <CreateStaff onDone={reload} />
        <ErrorNote error={error} />
        {loading ? <Spinner /> : (
          <div className="overflow-x-auto rounded-lg border border-line bg-white">
            <table className="w-full text-left text-sm">
              <thead className="bg-mist text-muted"><tr><th className="px-3 py-2 font-medium">Name</th><th className="px-3 py-2 font-medium">Role</th><th className="px-3 py-2 font-medium">Status</th><th className="px-3 py-2 font-medium">Last sign-in</th><th /></tr></thead>
              <tbody className="divide-y divide-line">
                {data?.map((u) => <StaffRow key={`${u.id}-${u.roles.join()}-${u.is_active}`} u={u} onDone={reload} isMe={u.id === me?.id} />)}
              </tbody>
            </table>
          </div>
        )}
        <p className="text-sm text-muted">Admins must set up two-step login with an authenticator app the first time they sign in; contributors are encouraged to. If someone loses their authenticator, use &ldquo;Reset two-step login&rdquo; (you can&rsquo;t reset your own; ask another admin).</p>
      </div>
    </>
  );
}
