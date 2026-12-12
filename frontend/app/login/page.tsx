"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useState } from "react";
import { Alert, Button, Card, Input } from "@/components/ui";
import { errorText } from "@/lib/api";
import { useAuth } from "@/lib/auth";

const HOME = { customer: "/shop", vendor: "/vendor", admin: "/admin" } as const;

function LoginForm() {
  const params = useSearchParams();
  const router = useRouter();
  const { login } = useAuth();
  const [email, setEmail] = useState(params.get("email") || "");
  const [password, setPassword] = useState(params.get("email") ? "Password123!" : "");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError("");
    try {
      const u = await login(email, password);
      router.push(params.get("next") || HOME[u.role]);
    } catch (err) {
      setError(errorText(err));
    } finally {
      setBusy(false);
    }
  };

  return (
    <Card className="mx-auto max-w-md p-6">
      <h1 className="text-xl font-bold">Log in</h1>
      <form onSubmit={submit} className="mt-4 space-y-3">
        <Input label="Email" type="email" required value={email} onChange={(e) => setEmail(e.target.value)} />
        <Input label="Password" type="password" required value={password} onChange={(e) => setPassword(e.target.value)} />
        {error && <Alert>{error}</Alert>}
        <Button className="w-full" disabled={busy}>
          {busy ? "Signing in…" : "Log in"}
        </Button>
      </form>
      <p className="mt-4 text-sm text-slate-500">
        New here?{" "}
        <Link href="/register" className="text-emerald-700">
          Create an account
        </Link>{" "}
        or{" "}
        <Link href="/register?role=vendor" className="text-emerald-700">
          become a seller
        </Link>
        .
      </p>
    </Card>
  );
}

export default function LoginPage() {
  return (
    <Suspense>
      <LoginForm />
    </Suspense>
  );
}
