# Clothify - React + FastAPI commerce

Clothify now connects its React + Tailwind frontend to a FastAPI backend with PostgreSQL persistence, Redis email OTP authentication, a customer storefront and a separate role-protected `/admin` panel.

## Included

- Email OTP verification during registration, followed by email/password login and OTP-based password recovery. Redis stores an HMAC of the code for five minutes, enforces a 60-second resend cooldown, limits verification attempts, and consumes valid codes atomically. Only salted password hashes are stored.
- A signed session in an HttpOnly cookie; exact-origin checks protect state-changing requests. User roles are read from the database on every authenticated request.
- PostgreSQL products, user-specific carts and wishlists, order line-item snapshots, delivery addresses and shipment tracking.
- Database-driven product search, category and price filters, and pagination. API price filters use **paise**, while storefront inputs display rupees.
- Razorpay order creation, hosted checkout, server-side signature and captured-payment verification, and signed `payment.captured` webhook handling. Totals come from database prices, never browser-supplied prices.
- Checkout idempotency, transactional stock reservations and payment replay handling. A failed provider request rolls back the reservation.
- Admin product creation, editing, stock updates and archiving; paid-order progression from confirmed to shipped to delivered. Shipping requires a tracking number.
- Alembic migrations, an idempotent product/admin seed, API tests and a local Docker Compose stack.

## Start with Docker Desktop

This Compose stack is for local development. It uses local-only ports and Mailpit to capture email instead of sending it to real inboxes.

1. Copy `backend/.env.example` to `backend/.env`. Set `SECRET_KEY` to a random value of at least 32 characters. Generate one with `python -c "import secrets; print(secrets.token_urlsafe(48))"`. A random local key has already been generated in this workspace's ignored `backend/.env` file.
2. Set `ADMIN_EMAILS` to a comma-separated list of the email addresses that should administer this store. The development default is `admin@example.com`; it is not a hardcoded authentication bypass. Admins still verify an email OTP. The seed creates/promotes only these explicitly configured accounts; removing an email from this setting does not automatically revoke an existing admin role.
3. Run:

```powershell
docker compose up --build -d
```

On startup the backend applies migrations and loads the 142-product branded clothing snapshot (23 clothing types across men, women and kids). Demo stock quantities and admin visibility are preserved on later starts; imported demo metadata is refreshed from the checked-in snapshot. Products converted to real stock are not overwritten.

| Service | Local URL |
| --- | --- |
| Storefront | http://localhost:5173 |
| Admin panel | http://localhost:5173/admin |
| FastAPI docs | http://localhost:18000/docs |
| API health (PostgreSQL + Redis) | http://localhost:18000/api/health |
| Captured OTP emails (Mailpit) | http://localhost:8025 |

Sign in with any test email, then copy its six-digit OTP from Mailpit. To exercise the admin panel, use an address listed in `ADMIN_EMAILS`. Mailpit is a development inbox accessible on this computer; it must not be exposed as a production email service.

```powershell
docker compose logs backend
docker compose stop
# Resume without rebuilding:
docker compose start
```

For source changes, rebuild the affected service with `docker compose up --build -d backend` or `frontend`. Infrastructure host ports are PostgreSQL `15432` and Redis `16379`, avoiding common Windows reserved ports. PostgreSQL data lives in a named volume and survives container recreation.

## Run the source directly

Requires Python 3.12+, Node.js 22.12+ and running PostgreSQL/Redis. Docker can supply the infrastructure:

```powershell
docker compose up -d postgres redis mailpit
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend/requirements-dev.txt
Copy-Item .env.example .env
# Configure backend/.env as described above, then:
cd backend
..\.venv\Scripts\python.exe -m alembic upgrade head
..\.venv\Scripts\python.exe -m app.seed
..\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 18000
```

In another terminal at the repository root:

```powershell
npm ci
npm run dev
```

The root `.env` contains the public `VITE_API_URL`. Backend secrets belong only in `backend/.env`; never prefix secrets with `VITE_`. Settings are loaded relative to the backend working directory. The original LocalStorage password demo is replaced; old demo user/password entries are removed when the new frontend loads, and users sign in with email again.

## Razorpay setup

Set the following in `backend/.env`, then recreate the backend container:

```dotenv
RAZORPAY_KEY_ID=your_test_key_id
RAZORPAY_KEY_SECRET=your_test_key_secret
RAZORPAY_WEBHOOK_SECRET=your_independent_webhook_secret
```

Use Razorpay **test-mode** credentials first. Enable automatic payment capture in the Razorpay dashboard. Register `https://YOUR_API_HOST/api/payments/webhook` for `payment.captured`, `refund.processed` and `refund.failed` using the same webhook secret. A webhook service needs a publicly reachable HTTPS endpoint; it cannot call a localhost URL directly. The checkout callback also verifies capture, while the webhook reconciles completed payments if the browser closes.

Without provider keys, checkout returns a clear 503 and creates no order or stock reservation. No fake successful payments are produced. Provider behavior is mocked in automated tests; an actual Razorpay payment requires your keys and has not been certified by those tests.

Unpaid orders retain their stock reservation and can be paid again or submitted for cancellation from **My orders**. Cancellation approval reconciles provider payments first; a payment captured after an unpaid cancellation is refunded using the same request ID. Returns are full-order requests within the configured delivery window and are refunded after an admin confirms the items were received. Automatic reservation expiry and carrier pickup integration are not implemented; tracking remains an admin-entered value.

## Real email and deployment

For real inbox delivery, configure an authenticated SMTP provider using `SMTP_HOST`, `SMTP_PORT`, `SMTP_USERNAME`, `SMTP_PASSWORD`, `SMTP_STARTTLS` and `SMTP_FROM`. Local Compose deliberately overrides SMTP settings to Mailpit. For a real deployment, remove those overrides and the Mailpit service, use your provider's TLS submission settings, and verify the sender domain.

Deploy the React build and FastAPI API on HTTPS hosts under the same site (for example, `shop.example.com` and `api.example.com`) or proxy `/api` through the frontend host. Set `COOKIE_SECURE=true`, an exact `FRONTEND_ORIGINS`, a new private `SECRET_KEY`, and private PostgreSQL/Redis endpoints. The development Compose file and Vite development server are not a production hosting configuration. Because cookies use `SameSite=Lax`, unrelated frontend/backend domains need a same-site proxy rather than simply enabling wildcard CORS. Configure trusted proxy forwarding deliberately if adding an edge proxy so IP-based OTP rate limits use the intended client identity.

All mutating endpoints require an `Origin` header matching `FRONTEND_ORIGINS`, except the independently signed webhook. Include that header when using API clients or Swagger's interactive requests. Role escalation is not exposed through a public API; use the seed or a controlled database administration process. For admin revocation, update the user's database role.

## Validation

```powershell
cd backend
..\.venv\Scripts\python.exe -m pytest -q
cd ..
npm run build
```

The API suite uses isolated SQLite tables, a Redis-compatible Lua test server, captured SMTP messages and a mocked payment provider. It checks OTP TTL/single use/limits, authentication cookies, account ownership, product filters, cart stock limits, admin access, checkout rollback/idempotency, payment forgery/capture validation, webhook replay, and shipment transitions. An additional opt-in PostgreSQL test verifies that two concurrent checkouts cannot reserve the same last unit; each run creates and drops its own uniquely named schema. Run it against the local stack with `TEST_POSTGRES_URL=postgresql+psycopg://clothify:clothify@localhost:15432/clothify` set in your environment before invoking pytest. SQLite does not implement PostgreSQL row locks.

`python backend/tests/smoke_live.py` runs a separate live local-stack check covering PostgreSQL/Redis health, actual Mailpit OTP delivery, sessions, persisted cart/wishlist, role protection and missing-payment-configuration rollback. It uses synthetic accounts, reads the admin email from the local `backend/.env` and unconfigured Razorpay credentials, and sends no external email or payments. Avoid repeatedly running it within the OTP cooldown window.

Visual browser verification was blocked by the desktop browser connector's network-policy requirement in the implementation environment. HTTP availability, frontend compilation and backend integrations were checked independently.

Implementation references: [FastAPI authentication](https://fastapi.tiangolo.com/tutorial/security/oauth2-jwt/), [Razorpay checkout integration](https://razorpay.com/docs/payments/server-integration/python/integration-steps/), [Redis command documentation](https://redis.io/docs/latest/commands/).

Implementation verification: the catalog update passed 53 tests (the opt-in PostgreSQL concurrency test was skipped in this run; it passed in the previous 34-test run); the live Compose smoke test and React production build passed. npm audit previously reported 0 vulnerabilities after compatible dependency updates. Real SMTP delivery and Razorpay test/live payments still require the store owner's credentials.

## Enable SMTP instead of Mailpit

New users verify an email OTP and create a password (12 to 128 characters).
Returning users sign in with email and password. The login page also offers
email OTP to set/reset a password, including for existing OTP-only accounts.
Password reset invalidates previous sessions. Passwords use salted
PBKDF2-HMAC-SHA256 with 600,000 iterations; Redis limits password login attempts.
See [OWASP password storage guidance](https://cheatsheetseries.owasp.org/cheatsheets/Password_Storage_Cheat_Sheet.html).
No phone/SMS login service is used. To configure Gmail privately on Windows, run
`.\.venv\Scripts\python.exe backend/tools/configure_email.py` from the project root.
The command asks for the sender address and a hidden Google App Password, saves
SMTP settings in the ignored `backend/.env`, and restarts the backend with the
SMTP Compose override. It does not send a test email; request an OTP from the
login page afterward. Use `--check` to inspect readiness without revealing secrets.

A separate Compose override enables the real SMTP settings from `backend/.env` without editing the local Mailpit stack. Fill in `SMTP_HOST`, `SMTP_PORT`, `SMTP_USERNAME`, `SMTP_PASSWORD`, `SMTP_STARTTLS` and `SMTP_FROM` privately, then run:

```powershell
docker compose --env-file backend/.env -f compose.yaml -f compose.smtp.yaml up -d backend
```

This fails before startup if the SMTP password is missing. For Gmail, use `smtp.gmail.com`, port `587`, `SMTP_STARTTLS=true`, the sender's Gmail address and a Google App Password. Do not use the normal Google account password. Google requires 2-Step Verification for App Passwords; availability depends on account settings. See [Google's instructions](https://support.google.com/accounts/answer/185833).

The ordinary `docker compose up -d backend` command selects Mailpit again. Real email delivery has not been tested until credentials are configured and a sign-in code is actually received in the intended inbox.

## Branded clothing catalog

The storefront now contains 142 imported styles: 38 men, 69 women and 35 kids products from Levi's, U.S. Polo Assn., ONLY, Libas and Gini & Jony. Twenty-three clothing categories include jeans, shirts, T-shirts, polo shirts, tops, dresses, jumpsuits, trousers, cargos, joggers, shorts, skirts, jackets, coats, hoodies, sweatshirts, sweaters, kurtas, kurta sets, sarees, lehengas, co-ord sets and dungarees/rompers. Shoes, bags, watches, perfume and other non-clothing items are excluded. This is a curated initial catalog, not an exhaustive listing of every style or brand.

Brand, clothing type, Men/Women/Kids, search, price range and discount filters combine in the database. Price and discount sorting also happen server-side. Admin-created products must have a brand and one of the clothing categories. The old unbranded catalog is retained as inactive database records to preserve existing references.

`backend/brand-catalog.json` records each exact official product/variant URL, brand, audience, category, sale price, source list price, available source variants, original image URL and source-check timestamp. The importer chooses the lowest-priced available source variant and links directly to that variant; prices can differ for other sizes. Product cards show the discount derived from sale/list prices. Product details show the priced variant and source-check date. Old coupon tags, bank offers, multi-buy offers and unverified promotions are not applied. Prices are snapshots, not a live guarantee.

Product images are downloaded into `public/products/brands/` and served locally. Each image matches the source product rather than using generic photos. Brand imagery remains owned by the original brand; these imported assets are for this local demo, and commercial reuse requires appropriate image rights.

Every imported product has explicitly marked **demo stock** (20 initial sample units). Demo orders persist a demo marker, and the API rejects live Razorpay keys for any cart containing demo products. There are no physical shipments. Configure Razorpay test keys to exercise checkout. An admin may convert a product to actual inventory deliberately; doing so removes the test-only restriction for that product.

To refresh from the official product feeds and update the app:

```powershell
.\.venv\Scripts\python.exe backend/tools/import_brand_catalog.py
docker compose up --build -d backend frontend
```

The importer verifies INR currency on fresh fetches, throttles requests per host, downloads bounded JPEG/PNG/WebP images, normalizes garment types, deduplicates by source product and refuses to publish a partial snapshot if a configured source or image fails. Respect any source rate limits and retry later. `--cached` is a development-only option for reusing fetched feeds; it preserves their existing check times and does not imply a fresh price check. Catalog refresh is manual; no recurring job has been scheduled.

Catalog verification added tests for combined brand/type/audience/offer filters, price/discount sorting, clothing-only admin validation, invalid list prices and the demo/live-payment guard. The catalog import summary is in `backend/catalog-report.json`.

## Fashion storefront redesign

Clothify now uses a Myntra-inspired shopping layout while retaining its own branding: an image-led campaign homepage, Men/Women/Kids category menus, a global product search, account/wishlist/bag controls, brand and category collections, and a compact product listing with sidebar filters and immediate sorting. Mobile layouts include an expandable navigation menu, horizontal brand cards and an expandable filter panel. Navigation, search, brand/category links and cards use the existing API-backed routes, wishlist and cart.

Promotional discount headings are computed from the catalog's actual listed price pairs. No additional coupons, reviews, shipping guarantees or brand affiliations are implied. Imported stock remains marked as demo, and existing price-source links and test-mode payment safeguards remain in place.

Validation: production build passed; navigation, homepage, filtered listing and product cards rendered successfully in a React server-render smoke check; running frontend routes, source assets, catalog filtering and backend health were checked. Browser visual QA remains unavailable because the desktop browser connector requires a network policy update.

## Complete shopping features (1?8)

1. **Size and colour inventory.** The 142 imported products now have 410 source-listed size/colour variants. Each variant has its own price, list price, SKU, active state and available stock. The initial 20 demo units per product are distributed across its variants without creating extra inventory; refreshes preserve reservations and admin stock changes. Current source products usually list one colour per style; additional colours can be created by an admin without inventing source alternatives. The bag supports multiple sizes of the same product as separate lines, and order items retain immutable size/colour/price snapshots. Existing variants referenced by carts or orders cannot be renamed; create a new variant and deactivate the old one.
2. **Gallery and zoom.** There are 549 locally served catalog photos, up to four source views per product. Details pages include thumbnails, previous/next controls and an enlarged view. Admins can manage up to eight gallery images; custom galleries persist across catalog refreshes.
3. **Brand size guides.** Sixty-four styles have imported measurement tables and 32 have official chart images. The other 46 link to their exact brand product page instead of fabricating measurements. Tables identify garment/body measurements and support centimetre/inch conversion. Admins can edit the chart, units, source link and notes for each product. Custom admin charts survive a seed refresh. Refresh source references with `python backend/tools/enrich_size_guides.py` after importing the catalog; then rebuild the app.
4. **Addresses and checkout.** `/addresses` supports up to ten user-owned saved addresses with a default address. The server validates PIN codes through the public postal directory, checks the address state and revalidates the address at checkout. The default store policy charges ?49 below ?999 and gives free shipping from ?999. All totals are calculated on the server. Delivery is estimated at 3?7 weekdays under the configured store policy; it is not a courier availability/delivery guarantee. Invalid PINs or unavailable lookup services block checkout with a retryable error. Demo orders are never physically shipped.
5. **Cancellations and returns.** Customers submit a full-order request with a reason from **My orders**. Cancellations are allowed before shipment; returns are allowed within seven days of the recorded delivery date by default. Admins approve/reject requests, and approve a return before confirming receipt and refunding. Active requests block conflicting fulfillment transitions. Refunds use Razorpay's `X-Refund-Idempotency` header with the stable request UUID. Unknown provider outcomes remain pending, can be reconciled safely, and are updated by signed refund webhooks. Stock is released only once. Failed refunds remain visible for provider reconciliation rather than silently creating a second refund. Partial returns and automated courier pickup are outside this workflow.
6. **Verified reviews and photos.** Only the owner of a paid, delivered order can review its product, once per customer/product. Demo-order reviews are labelled and their averages are separate from real purchase ratings. Customers may upload up to three JPEG/PNG/WebP photos, 5 MB each. The server checks the decoded image, bounds pixel dimensions, removes metadata and stores a re-encoded JPEG. Photos are public with the review. Customers can remove their own review/photos; admins can hide/show a review. Nothing is pre-filled with fake ratings or customer images. Review media persists in the `media_data` Docker volume under `/app/uploads`.
7. **Complete the look.** Product pages suggest complementary, in-stock clothing from the same Men/Women/Kids section, preferring the same brand. Suggestions stay within the clothing catalog and are rule-based rather than claiming an AI fit or a guaranteed matching outfit.
8. **Admin dashboard.** `/admin` opens with captured sales, processed refunds, net paid, fulfillment queues, low-stock variant counts, recent orders, popular products and the last 30 days of sales grouped in India time. Real and demo data are separate. The product editor manages variant stock/prices, galleries and size guides; support and review tabs manage requests and moderation.

Policy settings are documented in `backend/.env.example`: `RETURN_WINDOW_DAYS`, `SHIPPING_FEE_PAISE`, `FREE_SHIPPING_THRESHOLD_PAISE`, `DELIVERY_MIN_BUSINESS_DAYS`, `DELIVERY_MAX_BUSINESS_DAYS`, `SERVICEABLE_PINCODE_PREFIXES` and `UPLOAD_DIR`. Restart/recreate the API after changing environment settings. A blank PIN-prefix setting means all postal-directory-verified Indian PINs are inside the configured demo service area; no courier API is connected.

The commerce migration preserves old order references and cart rows. Old entries without a chosen size may be retired variants; the bag explains when a fresh size selection is required. A local pre-migration backup was saved under the ignored `.tools/backup-pre-commerce.sql` in the implementation workspace. Do not publish that database backup.

The expanded tests cover separate variant cart lines, authoritative checkout amounts, saved-address ownership, shipping policy, chart/gallery validation, verified-review eligibility and moderation, image validation/metadata removal, cancellations, return windows, stock-release idempotency, refund retry keys, late capture after cancellation, signed refund-webhook replay, demo/live analytics separation and seed stock conservation. Provider calls are mocked; live Razorpay charges/refunds still require owner-supplied credentials and an actual test-mode payment. Browser visual QA remains blocked by the desktop connector's network-policy requirement; React rendering checks were performed independently.

Technical references: [Razorpay idempotent refunds](https://github.com/razorpay/markdown-docs/blob/master/api/refunds/normal-refunds-idempotent.md), [Razorpay refund webhooks](https://github.com/razorpay/markdown-docs/blob/master/webhooks/refunds.md), [ONLY official size chart](https://www.only.in/pages/size-chart-tops-t-shirts-shirts). Exact product sizing sources are saved with each catalog product.

## Large branded demo catalog

To enable Razorpay Test Mode privately, run
`.\.venv\Scripts\python.exe backend/tools/configure_payments.py`.
Enter a Test Key ID and the hidden Key Secret from the Razorpay dashboard.
The helper preserves configured SMTP settings and restarts only the backend.
Use `--check` to inspect readiness without printing keys. This helper does not
enable live payments or configure production webhooks.

The catalog target is 10,000 distinct source product IDs, with sizes and colors
kept as variants. Supported essentials now include handkerchiefs, briefs, trunks,
boxers, vests, bras, panties, thermals, socks, leggings and nightwear. Products
retain their brand, exact source link, INR price snapshot and check timestamp.
All imported inventory is clearly marked sample stock; public-page imports do
not synchronize the source retailer's stock. No paid catalog service is enabled.

`backend/catalog-report.json` records the actual total, target, shortfall, brand
and category counts, variants, image references and any source failures. A
source outage never fabricates extra listings or removes the previous snapshot.

```powershell
.\.venv\Scripts\python.exe backend/tools/collect_public_catalog.py
.\.venv\Scripts\python.exe backend/tools/expand_brand_catalog.py --cached --target 10000 --image-mode remote
```

The collector reads ordinary public collection pages and their embedded product
data. It caches progress, spaces requests and stops a source on an error.
`--only-prefix uspa` resumes just that source without retrying other blocked
brands. Cached reruns preserve original price-check timestamps.

Remote image mode imports brand-hosted product image URLs for the larger
catalog, retaining previously downloaded photos. Use `--image-mode local` to
download new photos instead. Brand-hosted images depend on the source remaining
available. The admin product table searches and paginates on the server, 40
products per page; storefront filters remain server-driven.

These catalogs are for the local demo. Public availability is not a license to
republish brand imagery commercially; obtain the appropriate brand/feed rights
before a commercial launch. Official sources include [Jockey](https://www.jockey.in/),
[U.S. Polo Assn.](https://uspoloassn.in/), [ONLY](https://www.only.in/),
[Libas](https://www.libas.in/), [JACK & JONES](https://www.jackjones.in/)
and [VERO MODA](https://www.veromoda.in/), alongside the existing brand snapshot.

Current verified snapshot: **9,938 products**, **8 brands**, **35 categories**
and **69,329 size/color variants**. The 10,000-product target has a 62-product
shortfall because source collection hit timeouts/rate limits. Images comprise
2,859 locally downloaded references and 15,863 official remote image references.
Counts describe the imported snapshot, not stock held by Clothify.

## Host online

See [free Netlify + FastAPI deployment](docs/DEPLOYMENT.md) for the prepared
Netlify frontend, Render Free backend/Redis, Supabase database/photo storage,
and Brevo HTTPS email configuration. Deployment needs your hosting account
connections and privately configured cloud credentials.

Deployment validation: 58 backend tests passed (one optional concurrency test
was skipped), the Netlify build and generated rewrites passed, and the full
PostgreSQL migration/privacy check passed in a disposable database. Hosting
accounts and cloud credentials are still required before a public URL exists.
