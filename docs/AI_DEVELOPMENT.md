# AI-assisted development workflow (Task 4)

This project was built with an AI coding agent (Claude Code) working in the repo: reading files, writing code, running tests, the linter and the build, and driving a real browser. The value came from **verifying** what the AI produced, not from accepting it.

## How the agent was used

| Step | What the AI did | What I checked or decided |
|---|---|---|
| Planning | Proposed the folder layout, the 16-table schema, and the split into marketplace and price-compare contexts | Kept the latest-price + history split, pincode in the price key, and snapshots on order items |
| Generation | Wrote models, schemas, routers, services, collectors and the Next.js pages | Read every file, and especially the money, locking and auth code |
| Tests first for risky logic | Wrote pytest cases for matching, order splitting, commission maths, settlement idempotency and RBAC | Ran them. Added negative cases (Taaza ≠ Gold, 70 g ≠ 4×70 g, cross-vendor access → 404) |
| Debugging | Ran `pytest`, `ruff`, `tsc` and `next build`, plus a Playwright end-to-end script that clicked through every role | Fixed what they found (below) |

## Real bugs caught in AI-generated code

1. **Timezone bug ("Updated 5 h ago" for fresh prices).** SQLite drops `tzinfo`, so the API emitted naive UTC timestamps and the browser parsed them as IST. It only showed up in the end-to-end screenshot, not in the unit tests. The fix was a `UTCDatetime` Pydantic type that re-attaches UTC on every response field (`app/schemas.py`).
2. **Build crash from a dependency mismatch.** `@tailwindcss/postcss@4.0.0` pulled a newer `@tailwindcss/oxide` scanner, which failed with `Missing field 'negated'`. The first fix attempt (`npm install …@4.1`) silently did nothing. `npm ls` showed the real tree. The fix was to pin both packages to the same version and reinstall cleanly.
3. **Security advisories.** The generated `package.json` pinned `next@15.1.3`, which has published advisories. I upgraded to the latest 15.x and added an `overrides` entry for the PostCSS copy bundled inside Next. `npm audit` now reports 0 vulnerabilities.
4. **Misleading UI.** The basket comparison showed **₹0.00** for a platform that had none of the items, which reads as "free". It now shows "—" with "none of these items available" and an `n/m items` count.
5. **Cramped table.** In the two-column layout the discount, stock and ETA cells ran together ("5.9% offIn stock11 min"). Fixed with cell padding, `nowrap`, and a single column below 2xl width.
6. **Lint findings.** These included `raise … from None` inside except blocks (to keep error chains clean), an unused loop variable in the quantity parser, and ambiguous variable names. `ruff check` is clean now and enforced in CI.
7. **Test-script selector.** The e2e script clicked `text=Orders`, which matched the "Orders by status" heading instead of the tab. Changed it to a role-specific `button:text-is('Orders')`.

## Prompts that worked well

* "Write the failing test first for X, then the implementation." This was used for matching and settlement.
* "Here's the stack trace / `npm ls` output, what is actually installed?" Grounding the agent in real output beat letting it guess.
* "Click through as each role and screenshot each page." Visual checks found bugs that unit tests didn't.

## GitHub practices

* **Commits.** Small, meaningful commits, each one a working step: scaffold → auth → marketplace → pipeline → compare API → tests → fixes → frontend → dashboards → docs. Bug fixes are separate commits that explain the *why*.
* **Secrets.** `.env`, `.env.*` and `Supabase.txt` are git-ignored. Only `.env.example` files with placeholders are committed. `JWT_SECRET` is generated locally.
* **CI.** `.github/workflows/ci.yml` runs ruff + pytest + typecheck + build on every push and PR.
* **Scheduled job.** `.github/workflows/price-refresh.yml` is gated by a repo variable and uses a `DATABASE_URL` secret.

### Push to GitHub

```bash
gh repo create quickcompare --private --source=. --push
# or: git remote add origin git@github.com:<you>/quickcompare.git && git push -u origin main
```

## Deployment summary

Supabase (DB) → Render or Railway (API from `backend/Dockerfile`) → Vercel (frontend, root `frontend/`). See the deployment table in the README for the env vars each needs.
