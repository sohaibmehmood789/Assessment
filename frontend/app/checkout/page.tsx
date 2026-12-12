"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";
import { Alert, Button, Card, Empty, Input, RequireRole } from "@/components/ui";
import { api, errorText } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { useCart } from "@/lib/cart";
import { rupees } from "@/lib/format";
import type { Order } from "@/lib/types";

function Checkout() {
  const { user } = useAuth();
  const { lines, total, clear } = useCart();
  const router = useRouter();
  const [form, setForm] = useState({ shipping_name: user?.full_name || "", shipping_phone: "", shipping_address: "", payment_method: "upi" });
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  if (!lines.length) return <Empty title="Nothing to check out" />;

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError("");
    try {
      const order = await api.post<Order>("/api/orders/checkout", {
        ...form,
        items: lines.map((l) => ({ product_id: l.product.id, quantity: l.quantity })),
      });
      clear();
      router.push(`/orders?placed=${order.id}`);
    } catch (err) {
      setError(errorText(err));
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="grid gap-6 lg:grid-cols-[1fr_320px]">
      <Card className="p-6">
        <h1 className="text-xl font-bold">Checkout</h1>
        <form onSubmit={submit} className="mt-4 space-y-3">
          <Input label="Full name" required value={form.shipping_name} onChange={(e) => setForm({ ...form, shipping_name: e.target.value })} />
          <Input
            label="Phone"
            required
            pattern="\+?[0-9]{10,13}"
            placeholder="9876543210"
            value={form.shipping_phone}
            onChange={(e) => setForm({ ...form, shipping_phone: e.target.value })}
          />
          <label className="block space-y-1">
            <span className="text-xs font-medium text-slate-600">Delivery address</span>
            <textarea
              required
              minLength={10}
              rows={3}
              className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
              value={form.shipping_address}
              onChange={(e) => setForm({ ...form, shipping_address: e.target.value })}
            />
          </label>
          <fieldset>
            <legend className="mb-1 text-xs font-medium text-slate-600">Payment</legend>
            <div className="grid grid-cols-3 gap-2 text-sm">
              {[
                ["upi", "UPI"],
                ["card", "Card"],
                ["cod", "Cash on delivery"],
              ].map(([v, l]) => (
                <label key={v} className={`cursor-pointer rounded-lg border px-3 py-2 ${form.payment_method === v ? "border-emerald-500 bg-emerald-50" : "border-slate-300"}`}>
                  <input type="radio" className="mr-2" checked={form.payment_method === v} onChange={() => setForm({ ...form, payment_method: v })} />
                  {l}
                </label>
              ))}
            </div>
            <p className="mt-1 text-xs text-slate-500">Demo payment gateway — no real money is charged.</p>
          </fieldset>
          {error && <Alert>{error}</Alert>}
          <Button className="w-full" disabled={busy}>
            {busy ? "Placing order…" : `Pay ${rupees(total)}`}
          </Button>
        </form>
      </Card>
      <Card className="h-fit p-4 text-sm">
        <h2 className="mb-2 font-semibold">Order summary</h2>
        {lines.map((l) => (
          <div key={l.product.id} className="flex justify-between py-1">
            <span>
              {l.quantity}× {l.product.name}
            </span>
            <span>{rupees(l.quantity * l.product.price)}</span>
          </div>
        ))}
        <div className="mt-2 flex justify-between border-t border-slate-100 pt-2 font-semibold">
          <span>Total</span>
          <span>{rupees(total)}</span>
        </div>
      </Card>
    </div>
  );
}

export default function CheckoutPage() {
  return (
    <RequireRole roles={["customer"]}>
      <Checkout />
    </RequireRole>
  );
}
