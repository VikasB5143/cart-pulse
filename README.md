# Cart Pulse — Full-Stack E-Commerce Marketplace

> **Shop at the speed of discovery.**

Cart Pulse is a complete, server-rendered e-commerce marketplace built with **Python, FastAPI, SQLAlchemy, SQLite, Alembic, Jinja2, HTML5, CSS3, and Vanilla JavaScript**.

---

## Features

- **Modern Marketplace UI:** Sticky header with search, category dropdowns, mobile navigation drawer, hero banner, trust strip, featured/bestselling/new/discounted sections, and bespoke Cart Pulse design tokens (`#101828`, `#00BFA6`, `#F5F7FA`, `#F97316`).
- **Catalog & Discovery:** 6 categories, 36 seeded products with realistic descriptions/specs/pricing in INR (stored as exact integer paise), keyword search, category/price/rating/stock/deal filters, sorting, pagination, URL-preserved filter parameters, image gallery, customer reviews, and related products.
- **Customer Authentication & Accounts:** Registration (cannot self-assign admin), duplicate-email prevention, Argon2id password hashing, signed session cookies, CSRF protection, saved shipping addresses, order history with live status timeline, and wishlist with progressive AJAX toggle.
- **Shopping Cart & Coupons:** SQLite-persisted cart for both logged-in users and guests, automatic cart merge on login, strict server-side stock & price recalculation, free shipping threshold (₹999), and coupon validation (`PULSE10`, `WELCOME200`, `FESTIVE15`).
- **Multi-Step Checkout & Orders:** 4-step checkout (Review Cart → Shipping Address → Payment → Final Review), Cash on Delivery + explicitly labeled Simulated Online Payment (no real card details ever collected), idempotency key preventing duplicate orders, transactional atomic stock decrement, customer cancellation with guaranteed single stock restoration.
- **Role-Protected Admin Console (`/admin`):** Dashboard KPIs, 14-day sales chart built on actual orders, product CRUD + activation/deactivation + validated image uploads/URLs, category management, inventory updates, order filtering & status transitions, coupon management, and limited customer summary view.
- **Security & Error Handling:** Parameterized SQLAlchemy queries, Jinja2 auto-escaping, CSRF tokens on every state-changing POST, Pillow-validated uploads (PNG/JPEG/WebP, max 3 MB), security headers, and friendly 403/404/500 pages.

---

## Local Setup (macOS)

```bash
# 1. Enter project directory
cd /Users/rk/CartPulse

# 2. Create and activate a Python 3.13 virtual environment
python3.13 -m venv .venv
source .venv/bin/activate

# 3. Install dependencies
pip install -r requirements.txt

# 4. Configure environment variables
cp .env.example .env
# Edit .env and set a strong random SECRET_KEY for anything beyond local testing:
# python -c "import secrets; print(secrets.token_urlsafe(48))"

# 5. Run Alembic database migrations (creates data/cartpulse.db with foreign keys)
alembic upgrade head

# 6. Seed the database (safe to run repeatedly)
python -m scripts.seed

# 7. Start the development server
uvicorn app.main:app --reload
```

Open **http://127.0.0.1:8000** in your browser.

### Default Seeded Demo Accounts (Local Dev)

- **Customer:** `demo@cartpulse.in` / `DemoUser!2026`
- **Admin:** `admin@cartpulse.in` / `ChangeMeAdmin!2026` *(set `ADMIN_EMAIL` and `ADMIN_PASSWORD` in `.env` before deploying!)*

### Creating Additional Admin Accounts Safely

Public registration always assigns `role='customer'`. To create or promote an admin:

```bash
python -m scripts.create_admin --name "Store Admin" --email "owner@yourdomain.com"
# You will be prompted securely for the password
```

---

## Database & Migrations

- SQLite foreign-key enforcement (`PRAGMA foreign_keys=ON`), WAL mode, and `busy_timeout=5000` are automatically enabled on every connection in `app/database.py`.
- All monetary values are stored as **integer paise** (`₹1 = 100 paise`) to prevent floating-point rounding errors.

Common Alembic commands:

```bash
# Apply latest schema
alembic upgrade head

# Generate a new migration after editing SQLAlchemy models
alembic revision --autogenerate -m "describe_change"

# Roll back one migration
alembic downgrade -1
```

---

## Running Automated Tests

```bash
pytest -v
```

The test suite runs against isolated temporary SQLite databases and verifies:
- Registration, password hashing, duplicate-email prevention, CSRF checks, and no admin role escalation
- Homepage, search, empty states, category/price/stock filters, pagination, and product reviews
- Guest cart persistence, login merge, stock caps, server-side total recalculation, and coupon rules
- Complete checkout journey, idempotency key duplicate prevention, atomic stock decrement, simulated payment, order ownership isolation, and single stock restoration on cancel
- Admin route protection (403 for customers), product creation, inventory updates, order status transition validation, and coupon creation

---

## Deploying to a Public HTTPS URL (with Persistent Disk for SQLite)

> **Important:** Never deploy SQLite onto an ephemeral container filesystem (such as free dynos that reset on restart) and never run multiple independent web instances against separate SQLite files. Always run **`--workers 1`** with a **persistent disk**.

### Recommended Host: Render (with Persistent Disk)

This repository includes a ready-to-use [`render.yaml`](render.yaml) Blueprint:

1. Push the repository to GitHub/GitLab.
2. Sign in to [Render](https://render.com) → **New → Blueprint** → select your repository.
3. Choose the **Starter** web service plan (~$7/month; free tier does **not** attach persistent disks) and the **1 GB Persistent Disk** (~$0.25/month) mounted at `/var/data`.
4. Set environment secrets when prompted:
   - `ADMIN_EMAIL`
   - `ADMIN_PASSWORD` (use a strong unique password)
   - `SECRET_KEY` is auto-generated by `render.yaml`
   - `SESSION_COOKIE_SECURE=true` (enforced over Render's automatic HTTPS)
   - `DATABASE_URL=sqlite:////var/data/cartpulse.db`
   - `UPLOAD_DIR=/var/data/uploads`
5. Render runs:
   ```bash
   alembic upgrade head && python -m scripts.seed && uvicorn app.main:app --host 0.0.0.0 --port $PORT --workers 1
   ```
6. You will receive a public `https://cart-pulse.onrender.com` URL (custom domains supported with free TLS).

### Alternatives

- **Railway / Fly.io:** Attach a persistent Volume mounted at `/var/data`, set the same environment variables (`DATABASE_URL=sqlite:////var/data/cartpulse.db`, `UPLOAD_DIR=/var/data/uploads`, `SESSION_COOKIE_SECURE=true`), and run a single instance (`--workers 1`).
- **Low-cost Linux VPS (Hetzner / DigitalOcean / Lightsail):** Run Uvicorn behind Caddy or Nginx (automatic Let's Encrypt HTTPS) managed by `systemd`.

### SQLite Backups

Schedule a daily backup using SQLite's online `.backup` API (safe even while WAL mode is active):

```bash
sqlite3 /var/data/cartpulse.db ".backup '/var/data/backups/cartpulse-$(date +%F).db'"
```

Keep off-disk copies in encrypted object storage (S3 / R2 / Backblaze B2).

### Migrating to PostgreSQL Later

If traffic grows beyond a single instance:
1. Install `psycopg[binary]` and add it to `requirements.txt`.
2. Provision managed PostgreSQL (Render Postgres, Supabase, Neon, or RDS).
3. Update `DATABASE_URL` to `postgresql+psycopg://USER:PASSWORD@HOST:5432/DBNAME`.
4. Run `alembic upgrade head` (all models and migrations use standard SQLAlchemy types compatible with Postgres).
5. Export/import data (e.g., via `pgloader` or a short Python copy script), remove `--workers 1`, and scale horizontally.
