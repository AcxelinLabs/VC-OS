"use client";

import { useState, type FormEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { adminApi, consoleError } from "@/lib/api";
import type { CreatedUser, TenantUser } from "@/types";
import { Card, CardContent, CardHeader } from "@/components/ui/card";
import { EmptyState, ErrorState, LoadingState } from "@/components/shared/states";

const EMAIL = /^[^@\s]+@[^@\s]+\.[^@\s]+$/;

export function validateNewUser(v: { email: string; first_name: string; last_name: string; role: string }) {
  const errors: Record<string, string> = {};
  if (!EMAIL.test(v.email.trim())) errors.email = "Enter a valid e-mail address.";
  if (!v.first_name.trim()) errors.first_name = "Enter a first name.";
  if (!v.last_name.trim()) errors.last_name = "Enter a last name.";
  if (!v.role) errors.role = "Choose a role.";
  return errors;
}

/** Shown ONCE after a user is created: the server-generated temporary password. */
export function TemporaryPassword({ created, onDone }: { created: CreatedUser; onDone: () => void }) {
  const [copied, setCopied] = useState(false);
  return (
    <div role="status" className="rounded-md border border-amber-300 bg-amber-50 p-4 text-sm">
      <p className="font-medium text-gray-900">{created.user.email} was added as {created.user.role}.</p>
      <p className="mt-1 text-gray-700">
        Give them this temporary password through a safe channel. It is shown only now; they must change it at first sign-in.
      </p>
      <div className="mt-2 flex items-center gap-2">
        <code data-testid="temporary-password" className="rounded bg-white px-2 py-1 font-mono text-gray-900">{created.temporary_password}</code>
        <button type="button" className="rounded border border-gray-300 px-2 py-1 text-xs hover:bg-white"
                onClick={() => navigator.clipboard?.writeText(created.temporary_password).then(() => setCopied(true))}>
          {copied ? "Copied" : "Copy"}
        </button>
        <button type="button" onClick={onDone} className="ml-auto text-xs text-gray-600 underline">Done</button>
      </div>
    </div>
  );
}

function AddUserForm({ roles, onCreated }: { roles: string[]; onCreated: (c: CreatedUser) => void }) {
  const [values, setValues] = useState({ email: "", first_name: "", last_name: "", role: roles.includes("analyst") ? "analyst" : "viewer" });
  const [errors, setErrors] = useState<Record<string, string>>({});
  const create = useMutation({ mutationFn: adminApi.createUser, onSuccess: (c) => { onCreated(c); setValues((v) => ({ ...v, email: "", first_name: "", last_name: "" })); } });
  const submit = (e: FormEvent) => {
    e.preventDefault();
    const found = validateNewUser(values);
    setErrors(found);
    if (Object.keys(found).length === 0) create.mutate({ ...values, email: values.email.trim() });
  };
  const field = (name: "email" | "first_name" | "last_name", label: string, type = "text") => (
    <label className="block text-sm">
      <span className="text-gray-700">{label}</span>
      <input type={type} value={values[name]} aria-invalid={!!errors[name]}
             onChange={(e) => setValues({ ...values, [name]: e.target.value })}
             className="mt-1 w-full rounded-md border border-gray-300 px-2 py-1.5 text-sm" />
      {errors[name] && <span className="text-xs text-red-700">{errors[name]}</span>}
    </label>
  );
  return (
    <form onSubmit={submit} noValidate className="grid grid-cols-1 gap-3 sm:grid-cols-5 sm:items-end">
      {field("email", "E-mail", "email")}
      {field("first_name", "First name")}
      {field("last_name", "Last name")}
      <label className="block text-sm">
        <span className="text-gray-700">Role</span>
        <select aria-label="New user's role" value={values.role} onChange={(e) => setValues({ ...values, role: e.target.value })}
                className="mt-1 w-full rounded-md border border-gray-300 px-2 py-1.5 text-sm">
          {roles.map((r) => <option key={r} value={r}>{r}</option>)}
        </select>
      </label>
      <button type="submit" disabled={create.isPending}
              className="rounded-md bg-brand-600 px-3 py-2 text-sm font-medium text-white hover:bg-brand-700 disabled:opacity-50">
        {create.isPending ? "Adding…" : "Add user"}
      </button>
      {create.isError && <p role="alert" className="text-sm text-red-700 sm:col-span-5">{consoleError(create.error)}</p>}
    </form>
  );
}

function UserRow({ user, roles, selfId }: { user: TenantUser; roles: string[]; selfId?: string }) {
  const qc = useQueryClient();
  const [confirming, setConfirming] = useState(false);
  const done = { onSuccess: () => qc.invalidateQueries({ queryKey: ["tenant-users"] }) };
  const update = useMutation({ mutationFn: (body: { role?: string; enabled?: boolean }) => adminApi.updateUser(user.id, body), ...done });
  const remove = useMutation({ mutationFn: () => adminApi.removeUser(user.id), ...done });
  const error = update.error || remove.error;
  const name = [user.first_name, user.last_name].filter(Boolean).join(" ") || user.email;
  return (
    <tr className="border-b border-gray-50 align-top">
      <td className="px-6 py-3">
        <span className="block font-medium text-gray-900">{name}{user.id === selfId && <span className="ml-1 text-xs text-gray-500">(you)</span>}</span>
        <span className="block text-xs text-gray-500">{user.email}</span>
        {error && <span role="alert" className="mt-1 block text-xs text-red-700">{consoleError(error)}</span>}
      </td>
      <td className="px-3 py-3">
        <select aria-label={`Role of ${name}`} value={user.role ?? ""} disabled={update.isPending}
                onChange={(e) => update.mutate({ role: e.target.value })}
                className="rounded-md border border-gray-300 px-2 py-1 text-sm">
          {!user.role && <option value="">—</option>}
          {roles.map((r) => <option key={r} value={r}>{r}</option>)}
        </select>
      </td>
      <td className="px-3 py-3">
        <span className={`rounded-full px-2 py-0.5 text-xs ${user.enabled ? "bg-green-50 text-green-700" : "bg-gray-100 text-gray-600"}`}>
          {user.enabled ? "Active" : "Disabled"}
        </span>
      </td>
      <td className="px-6 py-3 text-right">
        <div className="flex justify-end gap-2">
          <button type="button" disabled={update.isPending} onClick={() => update.mutate({ enabled: !user.enabled })}
                  className="rounded border border-gray-300 px-2 py-1 text-xs hover:bg-gray-50">
            {user.enabled ? "Disable" : "Enable"}
          </button>
          {confirming ? (
            <>
              <button type="button" onClick={() => remove.mutate()} className="rounded bg-red-600 px-2 py-1 text-xs text-white">Confirm remove</button>
              <button type="button" onClick={() => setConfirming(false)} className="text-xs text-gray-600">Cancel</button>
            </>
          ) : (
            <button type="button" onClick={() => setConfirming(true)} className="rounded border border-red-200 px-2 py-1 text-xs text-red-700 hover:bg-red-50">
              Remove
            </button>
          )}
        </div>
      </td>
    </tr>
  );
}

/** Tenant admin: users and roles of this workspace (F29-NR-04/05/06). */
export function UserManagement({ selfId }: { selfId?: string }) {
  const qc = useQueryClient();
  const [created, setCreated] = useState<CreatedUser | null>(null);
  const q = useQuery({ queryKey: ["tenant-users"], queryFn: adminApi.users });
  if (q.isLoading) return <LoadingState label="Loading users…" />;
  if (q.isError) return <ErrorState error={q.error} message={consoleError(q.error)} onRetry={() => q.refetch()} />;
  const data = q.data!;
  return (
    <div className="space-y-6">
      <Card>
        <CardHeader><h2 className="text-base font-semibold text-gray-900">Add a user</h2></CardHeader>
        <CardContent className="space-y-4">
          {created && <TemporaryPassword created={created} onDone={() => setCreated(null)} />}
          <AddUserForm roles={data.assignable_roles}
                       onCreated={(c) => { setCreated(c); qc.invalidateQueries({ queryKey: ["tenant-users"] }); }} />
        </CardContent>
      </Card>
      {data.users.length === 0 ? <EmptyState>No users yet.</EmptyState> : (
        <Card>
          <CardContent className="p-0">
            <table className="w-full text-sm" aria-label="Users">
              <thead>
                <tr className="border-b border-gray-100 text-left text-xs text-gray-500">
                  <th className="px-6 py-2 font-medium">User</th>
                  <th className="px-3 py-2 font-medium">Role</th>
                  <th className="px-3 py-2 font-medium">Status</th>
                  <th className="px-6 py-2 text-right font-medium">Actions</th>
                </tr>
              </thead>
              <tbody>
                {data.users.map((u) => <UserRow key={u.id} user={u} roles={data.assignable_roles} selfId={selfId} />)}
              </tbody>
            </table>
          </CardContent>
        </Card>
      )}
    </div>
  );
}
