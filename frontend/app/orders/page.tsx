"use client";

import { useSearchParams } from "next/navigation";
import { Suspense, useEffect, useState } from "react";
import { Alert, Button, Card, Empty, RequireRole, Spinner, StatusBadge } from "@/components/ui";
import { api, errorText } from "@/lib/api";
import { dateTime, rupees } from "@/lib/format";
import type { Order } from "@/lib/types";

const STEPS = ["pending", "confirmed", "packed", "shipped", "delivered"];

function Orders() {
  const placed = useSearchParams().get("placed");
  const [orders, setOrders] = useState<Order[] | null>(null);
  const [error, setError] = useState("");

  const load = () => api.get<Order[]>("/api/orders").then(setOrders).catch((e) => setError(errorText(e)));
  useEffect(() => {
    load();
  }, []);

  const cancel = async (id: number) => {
    if (!confirm("Cancel all items that haven't been packed yet?")) return;
    try {
      await api.post(`/api/orders/${id}/cancel`);
      load();
    } catch (e) {
      setError(errorText(e));
    }
  };

  if (!orders) return <Spinner />;
  return (
    <div className="space-y-4">
      <h1 className="text-2xl font-bold">My orders</h1>
      {placed && <Alert tone="success">Order #{placed} placed successfully. Each vendor will now process their part.</Alert>}
      {error && <Alert>{error}</Alert>}
      {!orders.length && <Empty title="No orders yet" />}
      {orders.map((o) => (
        <Card key={o.id} className="p-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <p className="font-semibold">
                Order #{o.id} <StatusBadge status={o.status} />
              </p>
              <p className="text-xs text-slate-500">
                {dateTime(o.created_at)} · {o.payment_method.toUpperCase()} · payment <StatusBadge status={o.payments[0]?.status || "pending"} />
              </p>
            </div>
            <div className="text-right">
              <p className="text-lg font-semibold">{rupees(o.total)}</p>
              {o.vendor_orders.some((v) => ["pending", "confirmed"].includes(v.status)) && (
                <Button size="sm" variant="secondary" onClick={() => cancel(o.id)}>
                  Cancel
                </Button>
              )}
            </div>
          </div>
          <div className="mt-3 grid gap-3 md:grid-cols-2">
            {o.vendor_orders.map((vo) => (
              <div key={vo.id} className="rounded-lg border border-slate-100 bg-slate-50 p-3">
                <div className="flex items-center justify-between text-sm">
                  <span className="font-medium">📦 {vo.vendor.store_name}</span>
                  <StatusBadge status={vo.status} />
                </div>
                {vo.status !== "cancelled" && (
                  <div className="mt-2 flex gap-1">
                    {STEPS.map((s, i) => (
                      <div key={s} className={`h-1.5 flex-1 rounded ${i <= STEPS.indexOf(vo.status) ? "bg-emerald-500" : "bg-slate-200"}`} title={s} />
                    ))}
                  </div>
                )}
                <ul className="mt-2 space-y-0.5 text-sm text-slate-600">
                  {vo.items.map((it) => (
                    <li key={it.id} className="flex justify-between">
                      <span>
                        {it.quantity}× {it.product_name}
                      </span>
                      <span>{rupees(it.line_total)}</span>
                    </li>
                  ))}
                </ul>
              </div>
            ))}
          </div>
        </Card>
      ))}
    </div>
  );
}

export default function OrdersPage() {
  return (
    <RequireRole roles={["customer"]}>
      <Suspense>
        <Orders />
      </Suspense>
    </RequireRole>
  );
}
