"use client";

import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useState } from "react";
import { Alert, Button, Card, Input } from "@/components/ui";
import { errorText } from "@/lib/api";
import { useAuth } from "@/lib/auth";

function RegisterForm() {
  const params = useSearchParams();
  const router = useRouter();
  const { register } = useAuth();
  const [role, setRole] = useState<"customer" | "vendor">(params.get("role") === "vendor" ? "vendor" : "customer");
  const [form, setForm] = useState({ full_name: "", email: "", password: "", store_name: "", phone: "", gstin: "", description: "" });
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const set = (k: keyof typeof form) => (e: React.ChangeEvent<HTMLInputElement | HTMLTextAreaElement>) =>
    setForm((f) => ({ ...f, [k]: e.target.value }));

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError("");
    const body: Record<string, unknown> = { role, full_name: form.full_name, email: form.email, password: form.password };
    if (role === "vendor") {
      body.store_name = form.store_name;
      if (form.phone) body.phone = form.phone;
      if (form.gstin) body.gstin = form.gstin.toUpperCase();
      if (form.description) body.description = form.description;
    }
    try {
      const u = await register(body);
      router.push(u.role === "vendor" ? "/vendor" : "/shop");
    } catch (err) {
      setError(errorText(err));
    } finally {
      setBusy(false);
    }
  };

  return (
    <Card className="mx-auto max-w-lg p-6">
      <h1 className="text-xl font-bold">Create your account</h1>
      <div className="mt-4 grid grid-cols-2 gap-2 rounded-lg bg-slate-100 p-1 text-sm">
        {(["customer", "vendor"] as const).map((r) => (
          <button
            key={r}
            type="button"
            onClick={() => setRole(r)}
            className={`rounded-md py-1.5 font-medium ${role === r ? "bg-white shadow" : "text-slate-500"}`}
          >
            {r === "customer" ? "I want to shop" : "I want to sell"}
          </button>
        ))}
      </div>
      <form onSubmit={submit} className="mt-4 space-y-3">
        <Input label="Full name" required minLength={2} value={form.full_name} onChange={set("full_name")} />
        <Input label="Email" type="email" required value={form.email} onChange={set("email")} />
        <Input label="Password (min 8 characters)" type="password" required minLength={8} value={form.password} onChange={set("password")} />
        {role === "vendor" && (
          <>
            <Input label="Store name" required minLength={2} value={form.store_name} onChange={set("store_name")} />
            <div className="grid grid-cols-2 gap-3">
              <Input label="Phone" pattern="\+?[0-9]{10,13}" value={form.phone} onChange={set("phone")} />
              <Input label="GSTIN (optional)" value={form.gstin} onChange={set("gstin")} />
            </div>
            <label className="block space-y-1">
              <span className="text-xs font-medium text-slate-600">About your store</span>
              <textarea className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm" rows={3} value={form.description} onChange={set("description")} />
            </label>
            <Alert tone="info">Seller accounts are reviewed by an admin before you can list products.</Alert>
          </>
        )}
        {error && <Alert>{error}</Alert>}
        <Button className="w-full" disabled={busy}>
          {busy ? "Creating…" : role === "vendor" ? "Apply as seller" : "Sign up"}
        </Button>
      </form>
    </Card>
  );
}

export default function RegisterPage() {
  return (
    <Suspense>
      <RegisterForm />
    </Suspense>
  );
}
