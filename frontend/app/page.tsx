import Link from "next/link";

export default function Home() {
  return (
    <div className="space-y-10">
      <section className="rounded-2xl bg-gradient-to-br from-emerald-600 to-emerald-800 px-8 py-14 text-white">
        <h1 className="max-w-2xl text-4xl font-bold leading-tight">Stop overpaying for 10-minute groceries.</h1>
        <p className="mt-3 max-w-2xl text-emerald-50">
          Compare Blinkit, Zepto, Swiggy Instamart and BigBasket prices, discounts, stock and delivery time side by side,
          or shop directly from verified local vendors.
        </p>
        <div className="mt-6 flex flex-wrap gap-3">
          <Link href="/compare" className="rounded-lg bg-white px-5 py-2.5 font-semibold text-emerald-700 hover:bg-emerald-50">
            Compare prices →
          </Link>
          <Link href="/shop" className="rounded-lg border border-white/40 px-5 py-2.5 font-semibold text-white hover:bg-white/10">
            Browse marketplace
          </Link>
        </div>
      </section>

      <section className="grid gap-4 md:grid-cols-3">
        {[
          ["🔎", "Search once, compare everywhere", "Products are matched across apps by brand, pack size and name, so “Amul Taaza 500ml” lines up on every platform."],
          ["🏷️", "Lowest price highlighted", "See discounts, MRP, stock and delivery ETA, with the cheapest in-stock offer clearly marked."],
          ["🧺", "Whole-basket comparison", "Add items to a basket to see which app is cheapest for your entire order."],
        ].map(([icon, title, body]) => (
          <div key={title} className="rounded-xl border border-slate-200 bg-white p-5">
            <div className="text-2xl">{icon}</div>
            <h3 className="mt-2 font-semibold">{title}</h3>
            <p className="mt-1 text-sm text-slate-600">{body}</p>
          </div>
        ))}
      </section>

      <section className="rounded-xl border border-slate-200 bg-white p-6">
        <h2 className="font-semibold">Demo accounts</h2>
        <p className="mt-1 text-sm text-slate-600">
          All passwords: <code className="rounded bg-slate-100 px-1">Password123!</code>
        </p>
        <div className="mt-3 grid gap-2 text-sm sm:grid-cols-2 lg:grid-cols-4">
          {[
            ["Customer", "customer@demo.com"],
            ["Vendor (approved)", "freshmart@demo.com"],
            ["Vendor (approved)", "dailyneeds@demo.com"],
            ["Vendor (pending)", "newstore@demo.com"],
            ["Admin", "admin@demo.com"],
          ].map(([role, email]) => (
            <Link key={email} href={`/login?email=${email}`} className="rounded-lg border border-slate-200 px-3 py-2 hover:border-emerald-400">
              <div className="text-xs text-slate-500">{role}</div>
              <div className="font-medium">{email}</div>
            </Link>
          ))}
        </div>
      </section>
    </div>
  );
}
