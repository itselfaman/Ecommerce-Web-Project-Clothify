# Free hosting: Netlify + Render + Supabase + Brevo

This deploys the existing React frontend and FastAPI backend without changing
frameworks. Netlify serves the frontend, Render Free runs Python and Redis,
and a Supabase Free project stores PostgreSQL data and review photos. Brevo's
HTTPS transactional email API supports OTP delivery where outbound SMTP is
blocked. Every service must be explicitly created on its Free plan.

No cloud accounts have been provisioned by these files. Do not paste passwords,
API secrets, database URLs or service-role keys into chat or GitHub. Enter them
privately in the relevant hosting dashboard.

## 1. Connect hosting accounts

Connect/install the Netlify and Render integrations, or sign into their
respective dashboards. The GitHub repository is
https://github.com/itselfaman/Ecommerce-Web-Project-Clothify.

Create/reserve a Netlify project and note its canonical HTTPS URL. An empty
project is sufficient at this stage; the frontend build needs the backend URL
from step 4. Use one canonical frontend origin for authenticated writes.

## 2. Supabase Free database and review photos

Create a new dedicated Free project, preferably in Singapore to match Render.
Do not reuse a project containing another app's tables.

- In Connect, copy the PostgreSQL **transaction pooler** URL, with URL-encoded
  database password and `sslmode=require`. The app accepts `postgres://`,
  `postgresql://`, or `postgresql+psycopg://` and uses psycopg 3 with prepared
  statements disabled for transaction-pooler compatibility.
- Create a **public** Storage bucket named `review-photos`, restricted to
  `image/jpeg`, with a maximum object size of 5 MB. Public review photos are
  intentional; uploaded files are validated and stripped of metadata first.
- Keep the project URL and service-role key privately. Only the backend receives
  the service-role key. Never put it in a `VITE_` variable.

The application migration revokes Supabase `anon`/`authenticated` access and
turns on row-level security for its backend tables. All customer access goes
through FastAPI. Use the project's owner-level pooler connection, not its public
API key, as `DATABASE_URL`.

## 3. Brevo Free OTP delivery

Create a Free Brevo account, register/verify a sender, and generate an API key.
Set `EMAIL_FROM` to `Clothify <your-verified-sender@example.com>`. The sender must
be verified in Brevo; a Gmail App Password is not a Brevo API key.

Render Free blocks Gmail SMTP ports 465/587. Local Gmail SMTP can continue to
work unchanged, while the hosted backend uses `EMAIL_PROVIDER=brevo` over HTTPS.
Brevo Free currently allows 300 email sends per day, shared with any other sends.

## 4. Render Free backend and Redis

Create a Blueprint from the repository's `render.yaml` and confirm both services
have **Free** instance types. No paid disk or paid Postgres is declared.

Enter the requested variables privately:

| Variable | Value |
| --- | --- |
| `DATABASE_URL` | Supabase transaction-pooler URL with `sslmode=require` |
| `FRONTEND_ORIGINS` | Exact Netlify HTTPS origin, no trailing slash |
| `ADMIN_EMAILS` | Your admin email address |
| `EMAIL_FROM` | Your verified Brevo sender |
| `BREVO_API_KEY` | Brevo API key |
| `SUPABASE_URL` | Supabase project HTTPS URL |
| `SUPABASE_SERVICE_ROLE_KEY` | Private server-side service-role key |

The Blueprint generates a new `SECRET_KEY`, connects the internal Redis service,
enables secure cookies and external photo storage, and uses Render's assigned
`PORT`. Its private tables are separate from the public frontend files.

First startup runs migrations and imports the 9,938-product snapshot. Wait for
`/api/health` to return `{"status":"ok"}`. A fingerprint in the database skips
unchanged product imports on later restarts and preserves stock. Failed imports
do not record a completed fingerprint. Updates to admin email configuration
still apply when the catalog is unchanged.

The new cloud database starts with catalog data and configured admin accounts.
Local customer accounts, orders, address books and uploaded review files are
not automatically copied to the cloud. Back up and deliberately migrate those
separately if needed. Local `.env` values are never uploaded as source.

Note the actual public Render HTTPS origin, such as
`https://your-assigned-api.onrender.com`.

## 5. Publish Netlify frontend

Connect the GitHub repository. `netlify.toml` sets:

- Build: `npm run build:netlify`
- Publish directory: `dist`
- Node: `22`

Set **`CLOTHIFY_BACKEND_URL`** in Netlify to the actual Render HTTPS origin,
without `/api`, credentials, query parameters or a path. Then deploy.

The build forces `VITE_API_URL=/api` and generates API proxy rewrites **before**
the SPA fallback. Cookies remain same-origin for visitors and can use
`HttpOnly; Secure; SameSite=Lax`. API responses are not cached. Frontend deep
links such as `/shop`, `/login`, `/cart` and `/admin` serve the SPA.

If Netlify changes the project's domain, update `FRONTEND_ORIGINS` on Render to
match it. Do not use `*` for cookie-authenticated API origins. Deploy previews
are not granted authenticated API access automatically.

## 6. Verify before sharing

- Check the public Netlify `/api/health` proxy.
- Verify email OTP registration, password login and logout from the Netlify URL.
- Check branded/category/price filters, variant cart, wishlist and address book.
- Verify that a review photo stays available after a backend restart.
- Check that non-admin accounts cannot access admin routes.
- Payment remains unavailable until you privately configure Razorpay keys.
  Existing imported inventory accepts test-mode keys only. Live sales require
  actual inventory, fulfillment and the corresponding production configuration.
- A payment webhook must target an available public backend URL and use its own
  privately configured signing secret before relying on asynchronous events.

## Free-plan limitations

This is a free preview deployment, not guaranteed always-on production hosting.
Render Free sleeps after inactivity and can have slow cold starts. A cold start
can exceed Netlify's API proxy timeout; retry once the backend is awake. Do not
add artificial keep-alive traffic. Supabase Free projects can pause when idle.
Redis Free is not durable, so an outstanding OTP may require resending after a
restart. Platform bandwidth, storage, compute and email quotas still apply.
Do not enable paid upgrades or paid overages to work around these limits.

Official references:

- https://docs.netlify.com/manage/routing/redirects/rewrites-proxies/
- https://render.com/docs/free
- https://render.com/articles/can-i-send-email-over-smtp-from-render
- https://supabase.com/docs/guides/database/connecting-to-postgres
- https://supabase.com/docs/guides/storage/uploads/standard-uploads
- https://developers.brevo.com/docs/send-a-transactional-email
