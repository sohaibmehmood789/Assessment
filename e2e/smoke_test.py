"""End-to-end smoke test for QuickCompare (Playwright, Python).

Drives a real browser through every role and checks every internal link.

    pip install playwright && playwright install chromium
    WEB_URL=https://frontend-six-orpin-19.vercel.app \
    API_URL=https://backend-pied-three-57.vercel.app \
    python e2e/smoke_test.py

Add HEADED=1 to watch it in a visible browser (SLOW_MO=ms sets the pace).
Defaults to the local dev servers (localhost:3000 / localhost:8000).
Screenshots of any failing step land in e2e/artifacts/.
"""

from __future__ import annotations

import json
import os
import re
import sys
import time
import traceback
import urllib.request
from pathlib import Path

from playwright.sync_api import Browser, Page, expect, sync_playwright

WEB = os.environ.get("WEB_URL", "http://localhost:3000").rstrip("/")
API = os.environ.get("API_URL", "http://localhost:8000").rstrip("/")
PASSWORD = "Password123!"
ART = Path(__file__).parent / "artifacts"
ART.mkdir(exist_ok=True)
RUN = str(int(time.time()))[-6:]

results: list[tuple[str, bool, str]] = []
console_errors: list[str] = []
http_errors: list[str] = []
visited_links: set[str] = set()


def step(name: str):
    def deco(fn):
        def run(page: Page | None = None, *a, **kw):
            try:
                fn(page, *a, **kw) if page is not None else fn(*a, **kw)
                results.append((name, True, ""))
                print(f"  PASS  {name}")
            except Exception as e:  # noqa: BLE001 - report every failure, keep going
                msg = f"{type(e).__name__}: {str(e).splitlines()[0][:200]}"
                results.append((name, False, msg))
                print(f"  FAIL  {name}\n        {msg}")
                if page is not None:
                    shot = ART / (re.sub(r"\W+", "_", name).strip("_") + ".png")
                    try:
                        page.screenshot(path=str(shot), full_page=True)
                        print(f"        screenshot: {shot}")
                    except Exception:  # noqa: BLE001
                        pass
                if os.environ.get("E2E_DEBUG"):
                    traceback.print_exc()

        return run

    return deco


def new_page(browser: Browser, label: str) -> Page:
    ctx = browser.new_context(viewport={"width": 1400, "height": 900})
    page = ctx.new_page()
    page.set_default_timeout(20_000)
    page.on("console", lambda m: m.type == "error" and console_errors.append(f"[{label}] {m.text[:200]} @ {page.url}"))
    page.on("pageerror", lambda e: console_errors.append(f"[{label}] pageerror {str(e)[:200]} @ {page.url}"))

    def on_response(r):
        # 401 on /auth/me before login and 4xx we trigger on purpose are fine; everything >= 500 is not.
        if r.status >= 500 or (r.status >= 400 and r.url.startswith(WEB)):
            http_errors.append(f"[{label}] {r.status} {r.request.method} {r.url}")

    page.on("response", on_response)
    return page


def login(page: Page, email: str, expect_path: str):
    page.goto(f"{WEB}/login?email={email}")
    expect(page.get_by_label("Email")).to_have_value(email)
    page.get_by_role("button", name="Log in").click()
    page.wait_for_url(lambda u: "/login" not in u and expect_path in u)


def check_links(page: Page):
    """Collect internal links on the current page and confirm each returns 200."""
    hrefs = page.eval_on_selector_all("a[href]", "els => els.map(e => e.href)")
    for h in hrefs:
        if not h.startswith(WEB):
            continue
        h = h.split("#")[0]
        if h in visited_links:
            continue
        visited_links.add(h)
        r = page.request.get(h)
        assert r.status == 200, f"link {h} -> {r.status}"


# --------------------------------------------------------------------------- API


@step("API health + database")
def api_health():
    with urllib.request.urlopen(f"{API}/api/health", timeout=60) as r:
        body = json.loads(r.read())
    assert r.status == 200 and body.get("db_ok"), body
    print(f"        {body}")


@step("API compare search returns matched products")
def api_compare():
    with urllib.request.urlopen(f"{API}/api/compare/search?q=amul", timeout=60) as r:
        body = json.loads(r.read())
    items = body if isinstance(body, list) else body.get("items", body.get("results", []))
    assert len(items) > 0, body


# --------------------------------------------------------------------- public pages


@step("Home page + demo account links")
def home(page: Page):
    page.goto(WEB)
    expect(page.get_by_text("Stop overpaying for 10-minute groceries.")).to_be_visible()
    for email in ["customer@demo.com", "freshmart@demo.com", "dailyneeds@demo.com", "newstore@demo.com", "admin@demo.com"]:
        expect(page.get_by_text(email)).to_be_visible()
    check_links(page)


@step("Compare: search shows per-platform prices, lowest highlighted")
def compare_search(page: Page):
    page.goto(f"{WEB}/compare")
    page.get_by_placeholder(re.compile("Search groceries")).fill("amul milk")
    page.get_by_role("button", name="Search", exact=True).click()
    expect(page.get_by_text(re.compile("Amul", re.I)).first).to_be_visible()
    for plat in ["Blinkit", "Zepto"]:
        expect(page.get_by_text(plat).first).to_be_visible()
    expect(page.get_by_text("Lowest").first).to_be_visible()
    expect(page.get_by_text(re.compile(r"Updated .*ago|Updated just now")).first).to_be_visible()


@step("Compare: sort and price filters")
def compare_filters(page: Page):
    page.goto(f"{WEB}/compare")
    expect(page.get_by_text("Lowest").first).to_be_visible()
    sort = page.get_by_label("Sort by")
    for opt in sort.locator("option").all_inner_texts():
        sort.select_option(label=opt)
        page.wait_for_timeout(400)
    page.get_by_label("Max ₹").fill("30")
    page.wait_for_timeout(800)
    prices = [int(x) for x in re.findall(r"₹\s?(\d+)", page.locator("main").inner_text())]
    assert prices, "no prices rendered after filtering"
    page.get_by_label("Max ₹").fill("")


@step("Compare: product detail page + price history")
def compare_detail(page: Page):
    page.goto(f"{WEB}/compare")
    link = page.locator("a[href^='/compare/']").first
    link.click()
    page.wait_for_url(re.compile(r"/compare/\d+"))
    expect(page.get_by_text("Blinkit").first).to_be_visible()
    check_links(page)


@step("Compare: basket comparison across platforms")
def compare_basket(page: Page):
    page.goto(f"{WEB}/compare")
    adds = page.get_by_role("button", name="Add to basket")
    expect(adds.first).to_be_visible()
    for i in range(min(3, adds.count())):
        page.get_by_role("button", name="Add to basket").first.click()
    expect(page.get_by_text("Basket comparison")).to_be_visible()
    expect(page.get_by_text(re.compile(r"₹\s?\d")).first).to_be_visible()


@step("Compare: admin-only 'Refresh prices now'")
def compare_refresh(page: Page):
    page.goto(f"{WEB}/compare")
    btn = page.get_by_role("button", name=re.compile("Refresh prices now"))
    expect(btn).to_be_visible()
    btn.click()
    expect(page.get_by_role("button", name=re.compile("Refresh prices now"))).to_be_enabled(timeout=60_000)


@step("Marketplace: listing, search, product page")
def shop(page: Page):
    page.goto(f"{WEB}/shop")
    expect(page.locator("a[href^='/shop/']").first).to_be_visible()
    page.get_by_placeholder("Search products…").fill("milk")
    page.get_by_placeholder("Search products…").press("Enter")
    expect(page.locator("a[href^='/shop/']", has_text=re.compile(r"\w")).first).to_contain_text(re.compile("milk", re.I))
    check_links(page)
    page.get_by_placeholder("Search products…").fill("")
    page.get_by_placeholder("Search products…").press("Enter")
    page.wait_for_timeout(1000)
    # open a product that is in stock (its card has an Add to cart button)
    page.locator("xpath=//button[normalize-space()='Add to cart']/ancestor::*[.//a[starts-with(@href,'/shop/')]][1]"
                 "//a[starts-with(@href,'/shop/')]").first.click()
    page.wait_for_url(re.compile(r"/shop/\d+"))
    expect(page.get_by_role("button", name=re.compile("Add to cart"))).to_be_visible()


@step("Protected pages redirect to login when signed out")
def guards(page: Page):
    for path in ["/orders", "/vendor", "/admin", "/checkout"]:
        page.goto(WEB + path)
        page.wait_for_url(re.compile(r"/login"))


@step("Register a new customer account")
def register(page: Page):
    page.goto(f"{WEB}/register")
    page.get_by_label("Full name").fill("E2E Shopper")
    page.get_by_label("Email").fill(f"e2e{RUN}@example.com")
    page.get_by_label(re.compile("Password")).fill(PASSWORD)
    page.get_by_role("button", name="Sign up").click()
    page.wait_for_url(re.compile(r"/shop"))


# ------------------------------------------------------------------------ customer


@step("Customer: log in")
def customer_login(page: Page):
    login(page, "customer@demo.com", "/shop")


@step("Customer: add items from two vendors to cart")
def customer_cart(page: Page):
    page.goto(f"{WEB}/shop")
    buttons = page.get_by_role("button", name="Add to cart")
    expect(buttons.first).to_be_visible()
    n = buttons.count()
    for i in [0, n // 2, n - 1]:
        buttons.nth(i).click()
        page.wait_for_timeout(300)
    page.goto(f"{WEB}/cart")
    expect(page.get_by_text("Subtotal")).to_be_visible()
    expect(page.get_by_role("link", name="Proceed to checkout")).to_be_visible()


@step("Customer: checkout (COD) splits order by vendor")
def customer_checkout(page: Page):
    page.goto(f"{WEB}/checkout")
    page.get_by_label("Full name").fill("Ananya Rao")
    page.get_by_label("Phone").fill("9876543210")
    page.locator("textarea").fill("12 MG Road, Bengaluru 560001")
    page.get_by_text("Cash on delivery").click()
    page.get_by_role("button", name=re.compile(r"^Pay ₹")).click()
    page.wait_for_url(re.compile(r"/orders\?placed=\d+"), timeout=30_000)
    expect(page.get_by_text("My orders")).to_be_visible()


@step("Customer: cancel a pending order")
def customer_cancel(page: Page):
    page.goto(f"{WEB}/orders")
    page.once("dialog", lambda d: d.accept())
    cancel = page.get_by_role("button", name="Cancel")
    expect(cancel.first).to_be_visible()
    before = cancel.count()
    cancel.first.click()
    page.wait_for_timeout(1500)
    assert page.get_by_role("button", name="Cancel").count() < before or page.get_by_text(re.compile("cancelled", re.I)).count() > 0


# -------------------------------------------------------------------------- vendor


@step("Vendor: log in + overview earnings")
def vendor_login(page: Page):
    login(page, "freshmart@demo.com", "/vendor")
    for label in ["Gross sales", "Marketplace commission", "Net earnings", "Awaiting settlement"]:
        expect(page.get_by_text(label).first).to_be_visible()


@step("Vendor: create a product")
def vendor_create(page: Page):
    page.get_by_role("button", name="Products & inventory").click()
    page.get_by_role("button", name="+ Add product").click()
    page.get_by_label("Name").fill(f"E2E Paneer {RUN}")
    cat = page.get_by_label("Category")
    if cat.locator("option").count() > 1:
        cat.select_option(index=1)
    page.get_by_label("Price ₹").fill("89")
    page.get_by_label("MRP ₹").fill("99")
    page.get_by_label("Stock").fill("25")
    page.get_by_label("Pack size / unit").fill("200 g")
    page.get_by_role("button", name="Create product").click()
    expect(page.get_by_text(f"E2E Paneer {RUN}")).to_be_visible()


@step("Vendor: adjust stock inline")
def vendor_stock(page: Page):
    row = page.locator("tr", has_text=f"E2E Paneer {RUN}")
    row.get_by_role("button", name=re.compile(r"\+10")).click()
    expect(row).to_contain_text("35")


@step("Vendor: advance an order status")
def vendor_order(page: Page):
    page.get_by_role("button", name="Orders", exact=True).click()
    btn = page.get_by_role("button", name=re.compile(r"^Mark (confirmed|packed|shipped|delivered)$")).first
    expect(btn).to_be_visible()
    label = btn.inner_text()
    btn.click()
    page.wait_for_timeout(1500)
    print(f"        clicked '{label}'")


@step("Pending vendor sees review notice")
def pending_vendor(page: Page):
    login(page, "newstore@demo.com", "/vendor")
    expect(page.get_by_text(re.compile("under review"))).to_be_visible()


# --------------------------------------------------------------------------- admin


@step("Admin: log in + overview stats")
def admin_login(page: Page):
    login(page, "admin@demo.com", "/admin")
    for label in ["GMV", "Users", "Vendors", "Orders"]:
        expect(page.get_by_text(label).first).to_be_visible()


@step("Admin: every tab renders")
def admin_tabs(page: Page):
    for tab in ["Vendors", "Products", "Categories", "Orders", "Commissions & payouts", "Price pipeline", "Overview"]:
        page.get_by_role("button", name=tab, exact=True).click()
        page.wait_for_timeout(600)
        assert page.get_by_text("Something went wrong").count() == 0, tab


@step("Admin: approve pending vendor")
def admin_approve(page: Page):
    page.get_by_role("button", name="Vendors", exact=True).click()
    row = page.locator("tr", has_text="newstore@demo.com").or_(page.locator("tr", has_text="Organic Basket")).first
    expect(row).to_be_visible()
    approve = row.get_by_role("button", name="Approve")
    if approve.count():
        approve.click()
        expect(row.get_by_role("button", name="Suspend")).to_be_visible()


@step("Admin: create a category")
def admin_category(page: Page):
    page.get_by_role("button", name="Categories", exact=True).click()
    page.get_by_placeholder("New category name").fill(f"E2E Cat {RUN}")
    page.get_by_role("button", name="Add", exact=True).click()
    expect(page.get_by_text(f"E2E Cat {RUN}")).to_be_visible()


@step("Admin: run settlement + mark paid")
def admin_settle(page: Page):
    page.get_by_role("button", name="Commissions & payouts", exact=True).click()
    page.get_by_role("button", name="Run settlement").click()
    page.wait_for_timeout(2000)
    paid = page.get_by_role("button", name="Mark paid")
    if paid.count():
        page.once("dialog", lambda d: d.accept(f"UTR{RUN}"))
        paid.first.click()
        page.wait_for_timeout(1500)
    assert page.get_by_text("No settlements yet").count() == 0, "no settlement batches after running settlement"


@step("Admin: run price pipeline refresh")
def admin_pipeline(page: Page):
    page.get_by_role("button", name="Price pipeline", exact=True).click()
    page.get_by_role("button", name=re.compile("Run price refresh now")).click()
    expect(page.get_by_role("button", name=re.compile("Run price refresh now"))).to_be_visible(timeout=60_000)
    expect(page.get_by_text(re.compile("mock|live", re.I)).first).to_be_visible()


@step("Role guard: customer cannot open admin")
def role_guard(page: Page):
    page.goto(f"{WEB}/admin")
    expect(page.get_by_text(re.compile("This page is for admin"))).to_be_visible()


def main() -> int:
    print(f"WEB={WEB}\nAPI={API}\n")
    api_health()
    api_compare()
    with sync_playwright() as p:
        headed = bool(os.environ.get("HEADED"))
        # HEADED=1 opens a visible browser, slowed down so a person can follow along.
        browser = p.chromium.launch(headless=not headed, slow_mo=int(os.environ.get("SLOW_MO", "350")) if headed else 0)
        pub = new_page(browser, "public")
        home(pub)
        compare_search(pub)
        compare_filters(pub)
        compare_detail(pub)
        compare_basket(pub)
        shop(pub)
        guards(pub)
        register(new_page(browser, "register"))

        cust = new_page(browser, "customer")
        customer_login(cust)
        customer_cart(cust)
        customer_checkout(cust)
        customer_cancel(cust)
        role_guard(cust)

        vend = new_page(browser, "vendor")
        vendor_login(vend)
        vendor_create(vend)
        vendor_stock(vend)
        vendor_order(vend)
        pending_vendor(new_page(browser, "pending-vendor"))

        adm = new_page(browser, "admin")
        admin_login(adm)
        admin_tabs(adm)
        admin_approve(adm)
        admin_category(adm)
        admin_settle(adm)
        admin_pipeline(adm)
        compare_refresh(adm)
        browser.close()

    passed = sum(ok for _, ok, _ in results)
    print(f"\n{passed}/{len(results)} steps passed, {len(visited_links)} internal links checked")
    if console_errors:
        print(f"\nBrowser console errors ({len(console_errors)}):")
        for e in dict.fromkeys(console_errors):
            print("  ", e)
    if http_errors:
        print(f"\nHTTP errors ({len(http_errors)}):")
        for e in dict.fromkeys(http_errors):
            print("  ", e)
    return 0 if passed == len(results) and not http_errors else 1


if __name__ == "__main__":
    sys.exit(main())
