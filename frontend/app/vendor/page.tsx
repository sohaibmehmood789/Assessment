"use client";

import { useCallback, useEffect, useState } from "react";
import ProductImage from "@/components/ProductImage";
import { Alert, Badge, Button, Card, Empty, Input, Modal, RequireRole, Select, Spinner, Stat, StatusBadge, Tabs } from "@/components/ui";
import { api, errorText } from "@/lib/api";
import { dateTime, rupees } from "@/lib/format";
import type { Category, Earnings, OrderStatus, Product, VendorOrder, VendorProfile } from "@/lib/types";

type Tab = "overview" | "products" | "orders";

const NEXT: Partial<Record<OrderStatus, OrderStatus[]>> = {
  pending: ["confirmed", "cancelled"],
  confirmed: ["packed", "cancelled"],
  packed: ["shipped", "cancelled"],
  shipped: ["delivered"],
};

function VendorDashboard() {
  const [profile, setProfile] = useState<VendorProfile | null>(null);
  const [tab, setTab] = useState<Tab>("overview");
  const [error, setError] = useState("");

  useEffect(() => {
    api.get<VendorProfile>("/api/vendor/me").then(setProfile).catch((e) => setError(errorText(e)));
  }, []);

  if (error) return <Alert>{error}</Alert>;
  if (!profile) return <Spinner />;

  if (profile.status !== "approved") {
    return (
      <Card className="mx-auto max-w-xl p-6 text-center">
        <h1 className="text-xl font-bold">{profile.store_name}</h1>
        <div className="my-3">
          <StatusBadge status={profile.status} />
        </div>
        {profile.status === "pending" && <p className="text-slate-600">Your seller application is under review. You can add products once an admin approves it.</p>}
        {profile.status === "rejected" && <p className="text-slate-600">Your application was rejected: {profile.rejection_reason}</p>}
        {profile.status === "suspended" && <p className="text-slate-600">Your store is suspended. Please contact support.</p>}
      </Card>
    );
  }

  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-2xl font-bold">{profile.store_name}</h1>
        <p className="text-sm text-slate-500">
          Commission rate {(profile.commission_rate * 100).toFixed(1)}% · <StatusBadge status={profile.status} />
        </p>
      </div>
      <Tabs
        value={tab}
        onChange={setTab}
        tabs={[
          { id: "overview", label: "Overview" },
          { id: "products", label: "Products & inventory" },
          { id: "orders", label: "Orders" },
        ]}
      />
      {tab === "overview" && <Overview />}
      {tab === "products" && <Products />}
      {tab === "orders" && <Orders />}
    </div>
  );
}

function Overview() {
  const [e, setE] = useState<Earnings | null>(null);
  useEffect(() => {
    api.get<Earnings>("/api/vendor/earnings").then(setE);
  }, []);
  if (!e) return <Spinner />;
  return (
    <div className="space-y-4">
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <Stat label="Gross sales" value={rupees(e.gross_sales)} hint="excl. cancelled orders" />
        <Stat label="Marketplace commission" value={rupees(e.commission)} />
        <Stat label="Net earnings" value={rupees(e.net_earnings)} />
        <Stat label="Awaiting settlement" value={rupees(e.pending_settlement)} hint={`${rupees(e.settled)} already settled`} />
      </div>
      <div className="grid gap-3 md:grid-cols-2">
        <Card className="p-4">
          <h3 className="font-semibold">Orders by status</h3>
          <div className="mt-2 flex flex-wrap gap-2">
            {Object.entries(e.orders_by_status).map(([s, n]) => (
              <span key={s} className="text-sm">
                <StatusBadge status={s} /> {n}
              </span>
            ))}
            {!Object.keys(e.orders_by_status).length && <span className="text-sm text-slate-500">No orders yet</span>}
          </div>
        </Card>
        <Card className="p-4">
          <h3 className="font-semibold">Low stock</h3>
          {e.low_stock.length ? (
            <ul className="mt-2 space-y-1 text-sm">
              {e.low_stock.map((p) => (
                <li key={p.id} className="flex justify-between">
                  <span>{p.name}</span>
                  <Badge tone={p.quantity === 0 ? "cancelled" : "pending"}>{p.quantity} left</Badge>
                </li>
              ))}
            </ul>
          ) : (
            <p className="mt-2 text-sm text-slate-500">All products are well stocked.</p>
          )}
        </Card>
      </div>
    </div>
  );
}

const EMPTY = { name: "", description: "", category_id: "", image_url: "", unit: "", price: "", mrp: "", stock: "0", is_active: true };

function Products() {
  const [items, setItems] = useState<Product[] | null>(null);
  const [cats, setCats] = useState<Category[]>([]);
  const [editing, setEditing] = useState<Product | null>(null);
  const [open, setOpen] = useState(false);
  const [form, setForm] = useState(EMPTY);
  const [error, setError] = useState("");

  const load = useCallback(() => api.get<Product[]>("/api/vendor/products").then(setItems), []);
  useEffect(() => {
    load();
    api.get<Category[]>("/api/categories").then(setCats);
  }, [load]);

  const openNew = () => {
    setEditing(null);
    setForm(EMPTY);
    setError("");
    setOpen(true);
  };
  const openEdit = (p: Product) => {
    setEditing(p);
    setForm({
      name: p.name,
      description: p.description || "",
      category_id: p.category ? String(p.category.id) : "",
      image_url: p.image_url || "",
      unit: p.unit || "",
      price: String(p.price),
      mrp: p.mrp ? String(p.mrp) : "",
      stock: String(p.stock),
      is_active: p.is_active,
    });
    setError("");
    setOpen(true);
  };

  const save = async (e: React.FormEvent) => {
    e.preventDefault();
    const body = {
      name: form.name,
      description: form.description || null,
      category_id: form.category_id ? Number(form.category_id) : null,
      image_url: form.image_url || null,
      unit: form.unit || null,
      price: Number(form.price),
      mrp: form.mrp ? Number(form.mrp) : null,
      stock: Number(form.stock),
      is_active: form.is_active,
    };
    try {
      if (editing) await api.patch(`/api/vendor/products/${editing.id}`, body);
      else await api.post("/api/vendor/products", body);
      setOpen(false);
      load();
    } catch (err) {
      setError(errorText(err));
    }
  };

  const del = async (p: Product) => {
    if (!confirm(`Delete “${p.name}”? Past orders keep their copy of the name and price.`)) return;
    await api.del(`/api/vendor/products/${p.id}`);
    load();
  };

  const quickStock = async (p: Product, quantity: number) => {
    await api.put(`/api/vendor/products/${p.id}/inventory`, { quantity: Math.max(0, quantity) });
    load();
  };

  if (!items) return <Spinner />;
  return (
    <div className="space-y-3">
      <div className="flex justify-between">
        <p className="text-sm text-slate-500">{items.length} products</p>
        <Button onClick={openNew}>+ Add product</Button>
      </div>
      {!items.length ? (
        <Empty title="No products yet">Add your first product to start selling.</Empty>
      ) : (
        <Card className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead className="bg-slate-50 text-left text-xs text-slate-500">
              <tr>
                <th className="p-3">Product</th>
                <th className="p-3">Category</th>
                <th className="p-3">Price</th>
                <th className="p-3">Stock</th>
                <th className="p-3">Status</th>
                <th className="p-3" />
              </tr>
            </thead>
            <tbody>
              {items.map((p) => (
                <tr key={p.id} className="border-t border-slate-100">
                  <td className="flex items-center gap-3 p-3">
                    <ProductImage src={p.image_url} alt={p.name} hint={p.category?.name} size="sm" />
                    <div>
                      <p className="font-medium">{p.name}</p>
                      <p className="text-xs text-slate-500">{p.unit}</p>
                    </div>
                  </td>
                  <td className="p-3">{p.category?.name || "—"}</td>
                  <td className="p-3">
                    {rupees(p.price)}
                    {p.mrp && p.mrp > p.price && <span className="ml-1 text-xs text-slate-400 line-through">{rupees(p.mrp)}</span>}
                  </td>
                  <td className="p-3">
                    <div className="flex items-center gap-1">
                      <button className="rounded border px-1.5" onClick={() => quickStock(p, p.stock - 1)}>
                        −
                      </button>
                      <span className={`w-10 text-center ${p.stock <= 5 ? "font-semibold text-rose-600" : ""}`}>{p.stock}</span>
                      <button className="rounded border px-1.5" onClick={() => quickStock(p, p.stock + 10)}>
                        +10
                      </button>
                    </div>
                  </td>
                  <td className="p-3">{p.is_active ? <Badge tone="approved">Active</Badge> : <Badge tone="suspended">Hidden</Badge>}</td>
                  <td className="space-x-1 p-3 text-right">
                    <Button size="sm" variant="secondary" onClick={() => openEdit(p)}>
                      Edit
                    </Button>
                    <Button size="sm" variant="danger" onClick={() => del(p)}>
                      Delete
                    </Button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </Card>
      )}

      <Modal open={open} onClose={() => setOpen(false)} title={editing ? "Edit product" : "Add product"}>
        <form onSubmit={save} className="space-y-3">
          <Input label="Name" required minLength={2} value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} />
          <div className="grid grid-cols-2 gap-3">
            <Select label="Category" value={form.category_id} onChange={(e) => setForm({ ...form, category_id: e.target.value })}>
              <option value="">—</option>
              {cats.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.name}
                </option>
              ))}
            </Select>
            <Input label="Pack size / unit" placeholder="500 ml" value={form.unit} onChange={(e) => setForm({ ...form, unit: e.target.value })} />
          </div>
          <div className="grid grid-cols-3 gap-3">
            <Input label="Price ₹" type="number" step="0.01" min="0.01" required value={form.price} onChange={(e) => setForm({ ...form, price: e.target.value })} />
            <Input label="MRP ₹" type="number" step="0.01" min="0.01" value={form.mrp} onChange={(e) => setForm({ ...form, mrp: e.target.value })} />
            <Input label="Stock" type="number" min="0" required value={form.stock} onChange={(e) => setForm({ ...form, stock: e.target.value })} />
          </div>
          <Input label="Image URL" type="url" value={form.image_url} onChange={(e) => setForm({ ...form, image_url: e.target.value })} />
          <label className="block space-y-1">
            <span className="text-xs font-medium text-slate-600">Description</span>
            <textarea rows={3} className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm" value={form.description} onChange={(e) => setForm({ ...form, description: e.target.value })} />
          </label>
          <label className="flex items-center gap-2 text-sm">
            <input type="checkbox" checked={form.is_active} onChange={(e) => setForm({ ...form, is_active: e.target.checked })} /> Visible in store
          </label>
          {error && <Alert>{error}</Alert>}
          <Button className="w-full">{editing ? "Save changes" : "Create product"}</Button>
        </form>
      </Modal>
    </div>
  );
}

function Orders() {
  const [orders, setOrders] = useState<VendorOrder[] | null>(null);
  const [filter, setFilter] = useState("");
  const [error, setError] = useState("");

  const load = useCallback(() => {
    api.get<VendorOrder[]>("/api/vendor/orders", { status: filter }).then(setOrders).catch((e) => setError(errorText(e)));
  }, [filter]);
  useEffect(() => {
    load();
  }, [load]);

  const move = async (vo: VendorOrder, status: OrderStatus) => {
    if (status === "cancelled" && !confirm("Cancel this order? Stock is restored and the customer refunded.")) return;
    try {
      await api.patch(`/api/vendor/orders/${vo.id}/status`, { status });
      load();
    } catch (e) {
      setError(errorText(e));
    }
  };

  return (
    <div className="space-y-3">
      <div className="w-48">
        <Select value={filter} onChange={(e) => setFilter(e.target.value)}>
          <option value="">All statuses</option>
          {["pending", "confirmed", "packed", "shipped", "delivered", "cancelled"].map((s) => (
            <option key={s} value={s}>
              {s}
            </option>
          ))}
        </Select>
      </div>
      {error && <Alert>{error}</Alert>}
      {!orders ? (
        <Spinner />
      ) : !orders.length ? (
        <Empty title="No orders" />
      ) : (
        orders.map((vo) => (
          <Card key={vo.id} className="p-4">
            <div className="flex flex-wrap items-start justify-between gap-3">
              <div>
                <p className="font-semibold">
                  Order #{vo.order_id}-{vo.id} <StatusBadge status={vo.status} />
                </p>
                <p className="text-xs text-slate-500">{dateTime(vo.created_at)}</p>
                <p className="mt-1 text-sm">
                  {vo.shipping_name} · {vo.shipping_phone}
                </p>
                <p className="text-sm text-slate-500">{vo.shipping_address}</p>
              </div>
              <div className="text-right text-sm">
                <p>
                  Subtotal <b>{rupees(vo.subtotal)}</b>
                </p>
                <p className="text-slate-500">
                  Commission ({(vo.commission_rate * 100).toFixed(0)}%) −{rupees(vo.commission_amount)}
                </p>
                <p className="font-semibold text-emerald-700">Your payout {rupees(vo.vendor_payout)}</p>
              </div>
            </div>
            <ul className="mt-2 text-sm text-slate-600">
              {vo.items.map((it) => (
                <li key={it.id}>
                  {it.quantity}× {it.product_name} — {rupees(it.line_total)}
                </li>
              ))}
            </ul>
            {NEXT[vo.status] && (
              <div className="mt-3 flex gap-2">
                {NEXT[vo.status]!.map((s) => (
                  <Button key={s} size="sm" variant={s === "cancelled" ? "danger" : "primary"} onClick={() => move(vo, s)}>
                    Mark {s}
                  </Button>
                ))}
              </div>
            )}
          </Card>
        ))
      )}
    </div>
  );
}

export default function VendorPage() {
  return (
    <RequireRole roles={["vendor"]}>
      <VendorDashboard />
    </RequireRole>
  );
}
