"use client";

import { useCallback, useEffect, useState } from "react";
import { Alert, Badge, Button, Card, Empty, Input, Modal, RequireRole, Select, Spinner, Stat, StatusBadge, Tabs } from "@/components/ui";
import { api, errorText } from "@/lib/api";
import { dateTime, rupees } from "@/lib/format";
import type { Category, Commission, Order, Platform, Product, ScrapeRun, Settlement, VendorProfile } from "@/lib/types";

type Tab = "overview" | "vendors" | "products" | "categories" | "orders" | "settlements" | "pipeline";

function AdminDashboard() {
  const [tab, setTab] = useState<Tab>("overview");
  return (
    <div className="space-y-5">
      <h1 className="text-2xl font-bold">Admin</h1>
      <Tabs
        value={tab}
        onChange={setTab}
        tabs={[
          { id: "overview", label: "Overview" },
          { id: "vendors", label: "Vendors" },
          { id: "products", label: "Products" },
          { id: "categories", label: "Categories" },
          { id: "orders", label: "Orders" },
          { id: "settlements", label: "Commissions & payouts" },
          { id: "pipeline", label: "Price pipeline" },
        ]}
      />
      {tab === "overview" && <Overview />}
      {tab === "vendors" && <Vendors />}
      {tab === "products" && <Products />}
      {tab === "categories" && <Categories />}
      {tab === "orders" && <Orders />}
      {tab === "settlements" && <Settlements />}
      {tab === "pipeline" && <Pipeline />}
    </div>
  );
}

function Overview() {
  const [s, setS] = useState<{ users: number; vendors: Record<string, number>; products: number; orders: number; gmv: number; commission_earned: number } | null>(null);
  useEffect(() => {
    api.get<typeof s>("/api/admin/stats").then(setS);
  }, []);
  if (!s) return <Spinner />;
  return (
    <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
      <Stat label="GMV" value={rupees(s.gmv)} hint="gross merchandise value, excl. cancelled" />
      <Stat label="Commission earned" value={rupees(s.commission_earned)} />
      <Stat label="Orders" value={s.orders} />
      <Stat label="Users" value={s.users} />
      <Stat label="Products" value={s.products} />
      <Stat label="Vendors" value={`${s.vendors.approved} approved`} hint={`${s.vendors.pending} pending · ${s.vendors.rejected} rejected · ${s.vendors.suspended} suspended`} />
    </div>
  );
}

function Vendors() {
  const [items, setItems] = useState<VendorProfile[] | null>(null);
  const [filter, setFilter] = useState("");
  const [error, setError] = useState("");
  const load = useCallback(() => api.get<VendorProfile[]>("/api/admin/vendors", { status: filter }).then(setItems), [filter]);
  useEffect(() => {
    load();
  }, [load]);

  const act = async (fn: () => Promise<unknown>) => {
    setError("");
    try {
      await fn();
      load();
    } catch (e) {
      setError(errorText(e));
    }
  };

  return (
    <div className="space-y-3">
      <div className="w-48">
        <Select value={filter} onChange={(e) => setFilter(e.target.value)}>
          <option value="">All vendors</option>
          {["pending", "approved", "rejected", "suspended"].map((s) => (
            <option key={s} value={s}>
              {s}
            </option>
          ))}
        </Select>
      </div>
      {error && <Alert>{error}</Alert>}
      {!items ? (
        <Spinner />
      ) : !items.length ? (
        <Empty title="No vendors" />
      ) : (
        <Card className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead className="bg-slate-50 text-left text-xs text-slate-500">
              <tr>
                <th className="p-3">Store</th>
                <th className="p-3">Owner</th>
                <th className="p-3">Products</th>
                <th className="p-3">Commission</th>
                <th className="p-3">Status</th>
                <th className="p-3 text-right">Actions</th>
              </tr>
            </thead>
            <tbody>
              {items.map((v) => (
                <tr key={v.id} className="border-t border-slate-100 align-top">
                  <td className="p-3">
                    <p className="font-medium">{v.store_name}</p>
                    <p className="max-w-xs text-xs text-slate-500">{v.description}</p>
                    {v.gstin && <p className="text-xs text-slate-500">GSTIN {v.gstin}</p>}
                  </td>
                  <td className="p-3">
                    <p>{v.owner_name}</p>
                    <p className="text-xs text-slate-500">{v.owner_email}</p>
                  </td>
                  <td className="p-3">{v.product_count}</td>
                  <td className="p-3">
                    <CommissionEditor vendor={v} onSave={(rate) => act(() => api.patch(`/api/admin/vendors/${v.id}/commission`, { commission_rate: rate }))} />
                  </td>
                  <td className="p-3">
                    <StatusBadge status={v.status} />
                    {v.rejection_reason && <p className="mt-1 text-xs text-slate-500">{v.rejection_reason}</p>}
                  </td>
                  <td className="space-x-1 whitespace-nowrap p-3 text-right">
                    {v.status !== "approved" && (
                      <Button size="sm" onClick={() => act(() => api.post(`/api/admin/vendors/${v.id}/approve`))}>
                        Approve
                      </Button>
                    )}
                    {v.status === "pending" && (
                      <Button
                        size="sm"
                        variant="danger"
                        onClick={() => {
                          const reason = prompt("Reason for rejection?");
                          if (reason) act(() => api.post(`/api/admin/vendors/${v.id}/reject`, { reason }));
                        }}
                      >
                        Reject
                      </Button>
                    )}
                    {v.status === "approved" && (
                      <Button size="sm" variant="secondary" onClick={() => act(() => api.post(`/api/admin/vendors/${v.id}/suspend`))}>
                        Suspend
                      </Button>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </Card>
      )}
    </div>
  );
}

function CommissionEditor({ vendor, onSave }: { vendor: VendorProfile; onSave: (rate: number) => void }) {
  const [val, setVal] = useState(String(+(vendor.commission_rate * 100).toFixed(2)));
  const changed = Number(val) !== +(vendor.commission_rate * 100).toFixed(2);
  return (
    <div className="flex items-center gap-1">
      <input className="w-16 rounded border border-slate-300 px-2 py-1 text-sm" type="number" min={0} max={50} step={0.5} value={val} onChange={(e) => setVal(e.target.value)} />
      %
      {changed && (
        <Button size="sm" variant="secondary" onClick={() => onSave(Number(val) / 100)}>
          Save
        </Button>
      )}
    </div>
  );
}

function Products() {
  const [items, setItems] = useState<Product[] | null>(null);
  const [q, setQ] = useState("");
  const load = useCallback(() => api.get<Product[]>("/api/admin/products", { q }).then(setItems), [q]);
  useEffect(() => {
    load();
  }, [load]);

  return (
    <div className="space-y-3">
      <div className="max-w-sm">
        <Input placeholder="Filter by name…" value={q} onChange={(e) => setQ(e.target.value)} />
      </div>
      {!items ? (
        <Spinner />
      ) : (
        <Card className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead className="bg-slate-50 text-left text-xs text-slate-500">
              <tr>
                <th className="p-3">Product</th>
                <th className="p-3">Vendor</th>
                <th className="p-3">Category</th>
                <th className="p-3">Price</th>
                <th className="p-3">Stock</th>
                <th className="p-3">Visible</th>
                <th className="p-3" />
              </tr>
            </thead>
            <tbody>
              {items.map((p) => (
                <tr key={p.id} className="border-t border-slate-100">
                  <td className="p-3 font-medium">
                    {p.name} <span className="text-xs text-slate-500">{p.unit}</span>
                  </td>
                  <td className="p-3">
                    {p.vendor.store_name} {p.vendor.status !== "approved" && <StatusBadge status={p.vendor.status} />}
                  </td>
                  <td className="p-3">{p.category?.name || "—"}</td>
                  <td className="p-3">{rupees(p.price)}</td>
                  <td className="p-3">{p.stock}</td>
                  <td className="p-3">
                    <label className="flex items-center gap-1">
                      <input
                        type="checkbox"
                        checked={p.is_active}
                        onChange={async (e) => {
                          await api.patch(`/api/admin/products/${p.id}`, { is_active: e.target.checked });
                          load();
                        }}
                      />
                      {p.is_active ? "Active" : "Hidden"}
                    </label>
                  </td>
                  <td className="p-3 text-right">
                    <Button
                      size="sm"
                      variant="danger"
                      onClick={async () => {
                        if (confirm(`Delete ${p.name}?`)) {
                          await api.del(`/api/admin/products/${p.id}`);
                          load();
                        }
                      }}
                    >
                      Delete
                    </Button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </Card>
      )}
    </div>
  );
}

function Categories() {
  const [items, setItems] = useState<Category[] | null>(null);
  const [name, setName] = useState("");
  const [editing, setEditing] = useState<Category | null>(null);
  const [error, setError] = useState("");
  const load = () => api.get<Category[]>("/api/categories").then(setItems);
  useEffect(() => {
    load();
  }, []);

  const run = async (fn: () => Promise<unknown>) => {
    setError("");
    try {
      await fn();
      load();
    } catch (e) {
      setError(errorText(e));
    }
  };

  return (
    <div className="max-w-xl space-y-3">
      <form
        className="flex gap-2"
        onSubmit={(e) => {
          e.preventDefault();
          run(() => api.post("/api/admin/categories", { name })).then(() => setName(""));
        }}
      >
        <Input placeholder="New category name" required minLength={2} value={name} onChange={(e) => setName(e.target.value)} />
        <Button>Add</Button>
      </form>
      {error && <Alert>{error}</Alert>}
      {!items ? (
        <Spinner />
      ) : (
        <Card>
          {items.map((c) => (
            <div key={c.id} className="flex items-center justify-between border-t border-slate-100 px-4 py-2 first:border-0">
              <span>
                {c.name} <span className="text-xs text-slate-400">/{c.slug}</span>
              </span>
              <span className="space-x-1">
                <Button size="sm" variant="secondary" onClick={() => setEditing(c)}>
                  Rename
                </Button>
                <Button size="sm" variant="danger" onClick={() => confirm(`Delete ${c.name}? Products keep existing without a category.`) && run(() => api.del(`/api/admin/categories/${c.id}`))}>
                  Delete
                </Button>
              </span>
            </div>
          ))}
        </Card>
      )}
      <Modal open={!!editing} onClose={() => setEditing(null)} title="Rename category">
        {editing && (
          <form
            className="space-y-3"
            onSubmit={(e) => {
              e.preventDefault();
              const val = (e.currentTarget.elements.namedItem("name") as HTMLInputElement).value;
              run(() => api.patch(`/api/admin/categories/${editing.id}`, { name: val, parent_id: editing.parent_id })).then(() => setEditing(null));
            }}
          >
            <Input name="name" defaultValue={editing.name} required minLength={2} />
            <Button className="w-full">Save</Button>
          </form>
        )}
      </Modal>
    </div>
  );
}

function Orders() {
  const [items, setItems] = useState<Order[] | null>(null);
  useEffect(() => {
    api.get<Order[]>("/api/admin/orders").then(setItems);
  }, []);
  if (!items) return <Spinner />;
  if (!items.length) return <Empty title="No orders yet" />;
  return (
    <Card className="overflow-x-auto">
      <table className="w-full text-sm">
        <thead className="bg-slate-50 text-left text-xs text-slate-500">
          <tr>
            <th className="p-3">Order</th>
            <th className="p-3">Customer</th>
            <th className="p-3">Vendor split</th>
            <th className="p-3">Total</th>
            <th className="p-3">Commission</th>
            <th className="p-3">Payment</th>
            <th className="p-3">Status</th>
          </tr>
        </thead>
        <tbody>
          {items.map((o) => (
            <tr key={o.id} className="border-t border-slate-100 align-top">
              <td className="p-3">
                <p className="font-medium">#{o.id}</p>
                <p className="text-xs text-slate-500">{dateTime(o.created_at)}</p>
              </td>
              <td className="p-3">{o.customer_email}</td>
              <td className="p-3">
                {o.vendor_orders.map((vo) => (
                  <div key={vo.id} className="mb-1 flex items-center gap-2">
                    <span>{vo.vendor.store_name}</span>
                    <span className="text-xs text-slate-500">{rupees(vo.subtotal)}</span>
                    <StatusBadge status={vo.status} />
                  </div>
                ))}
              </td>
              <td className="p-3 font-medium">{rupees(o.total)}</td>
              <td className="p-3">{rupees(o.vendor_orders.filter((v) => v.status !== "cancelled").reduce((n, v) => n + v.commission_amount, 0))}</td>
              <td className="p-3">
                {o.payment_method.toUpperCase()} <StatusBadge status={o.payments[0]?.status || "pending"} />
              </td>
              <td className="p-3">
                <StatusBadge status={o.status} />
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </Card>
  );
}

function Settlements() {
  const today = new Date().toISOString().slice(0, 10);
  const monthAgo = new Date(Date.now() - 30 * 864e5).toISOString().slice(0, 10);
  const [start, setStart] = useState(monthAgo);
  const [end, setEnd] = useState(today);
  const [items, setItems] = useState<Settlement[] | null>(null);
  const [comms, setComms] = useState<Commission[]>([]);
  const [msg, setMsg] = useState("");
  const [error, setError] = useState("");

  const load = () => {
    api.get<Settlement[]>("/api/admin/settlements").then(setItems);
    api.get<Commission[]>("/api/admin/commissions").then(setComms);
  };
  useEffect(load, []);

  const runSettlement = async () => {
    setError("");
    try {
      const created = await api.post<Settlement[]>("/api/admin/settlements/run", { period_start: start, period_end: end });
      setMsg(created.length ? `Created ${created.length} settlement(s).` : "Nothing to settle: no delivered, unsettled orders in this period.");
      load();
    } catch (e) {
      setError(errorText(e));
    }
  };

  const markPaid = async (s: Settlement) => {
    const reference = prompt("Bank transfer reference / UTR?");
    if (!reference) return;
    try {
      await api.post(`/api/admin/settlements/${s.id}/mark-paid`, { reference });
      load();
    } catch (e) {
      setError(errorText(e));
    }
  };

  const total = (st: Commission["status"]) => comms.filter((c) => c.status === st).reduce((n, c) => n + c.amount, 0);

  return (
    <div className="space-y-4">
      <div className="grid gap-3 sm:grid-cols-3">
        <Stat label="Commission accrued (unsettled)" value={rupees(total("accrued"))} />
        <Stat label="Commission settled" value={rupees(total("settled"))} />
        <Stat label="Commission reversed" value={rupees(total("reversed"))} hint="from cancelled orders" />
      </div>
      <Card className="flex flex-wrap items-end gap-3 p-4">
        <Input label="Period start" type="date" value={start} onChange={(e) => setStart(e.target.value)} />
        <Input label="Period end" type="date" value={end} onChange={(e) => setEnd(e.target.value)} />
        <Button onClick={runSettlement}>Run settlement</Button>
        <p className="w-full text-xs text-slate-500">
          Settles every delivered vendor order in the period whose commission isn’t settled yet. Payout = gross − commission.
        </p>
      </Card>
      {msg && <Alert tone="info">{msg}</Alert>}
      {error && <Alert>{error}</Alert>}
      {!items ? (
        <Spinner />
      ) : !items.length ? (
        <Empty title="No settlements yet" />
      ) : (
        <Card className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead className="bg-slate-50 text-left text-xs text-slate-500">
              <tr>
                <th className="p-3">Vendor</th>
                <th className="p-3">Period</th>
                <th className="p-3">Orders</th>
                <th className="p-3">Gross</th>
                <th className="p-3">Commission</th>
                <th className="p-3">Net payout</th>
                <th className="p-3">Status</th>
              </tr>
            </thead>
            <tbody>
              {items.map((s) => (
                <tr key={s.id} className="border-t border-slate-100">
                  <td className="p-3 font-medium">{s.vendor_name}</td>
                  <td className="p-3 text-xs">
                    {s.period_start} → {s.period_end}
                  </td>
                  <td className="p-3">{s.orders_count}</td>
                  <td className="p-3">{rupees(s.gross_amount)}</td>
                  <td className="p-3">−{rupees(s.commission_amount)}</td>
                  <td className="p-3 font-semibold">{rupees(s.net_payout)}</td>
                  <td className="p-3">
                    {s.status === "paid" ? (
                      <span>
                        <StatusBadge status="paid" /> <span className="text-xs text-slate-500">{s.reference}</span>
                      </span>
                    ) : (
                      <Button size="sm" onClick={() => markPaid(s)}>
                        Mark paid
                      </Button>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </Card>
      )}
    </div>
  );
}

function Pipeline() {
  const [runs, setRuns] = useState<ScrapeRun[] | null>(null);
  const [platforms, setPlatforms] = useState<Platform[]>([]);
  const [busy, setBusy] = useState(false);
  const load = () => api.get<ScrapeRun[]>("/api/admin/scrape/runs", { limit: 40 }).then(setRuns);
  useEffect(() => {
    load();
    api.get<Platform[]>("/api/platforms").then(setPlatforms);
  }, []);
  const name = (id: number) => platforms.find((p) => p.id === id)?.name || id;

  return (
    <div className="space-y-3">
      <div className="flex items-center gap-3">
        <Button
          disabled={busy}
          onClick={async () => {
            setBusy(true);
            await api.post("/api/admin/scrape/refresh");
            setTimeout(() => {
              load();
              setBusy(false);
            }, 1500);
          }}
        >
          {busy ? "Running…" : "↻ Run price refresh now"}
        </Button>
        <p className="text-sm text-slate-500">The scheduler worker also runs this automatically every REFRESH_INTERVAL_MINUTES.</p>
      </div>
      {!runs ? (
        <Spinner />
      ) : (
        <Card className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead className="bg-slate-50 text-left text-xs text-slate-500">
              <tr>
                <th className="p-3">Run</th>
                <th className="p-3">Platform</th>
                <th className="p-3">Mode</th>
                <th className="p-3">Status</th>
                <th className="p-3">Found / matched</th>
                <th className="p-3">Started</th>
                <th className="p-3">Error</th>
              </tr>
            </thead>
            <tbody>
              {runs.map((r) => (
                <tr key={r.id} className="border-t border-slate-100">
                  <td className="p-3">#{r.id}</td>
                  <td className="p-3">{name(r.platform_id)}</td>
                  <td className="p-3">
                    <Badge>{r.mode}</Badge>
                  </td>
                  <td className="p-3">
                    <StatusBadge status={r.status} />
                  </td>
                  <td className="p-3">
                    {r.items_found} / {r.items_matched}
                  </td>
                  <td className="p-3 text-xs">{dateTime(r.started_at)}</td>
                  <td className="max-w-xs truncate p-3 text-xs text-rose-600" title={r.error || ""}>
                    {r.error || ""}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </Card>
      )}
    </div>
  );
}

export default function AdminPage() {
  return (
    <RequireRole roles={["admin"]}>
      <AdminDashboard />
    </RequireRole>
  );
}
