# TIMBANG - Purchase, Inventory and Seller-Contribution Tracking for Junkshops

Full-stack Django (templates for the frontend) with PostgreSQL / Supabase.

## Live Deployment

**Deployment link:** (https://timbang-villareal.onrender.com/)

Hosted on Render, with a Supabase PostgreSQL database.

## Test Accounts

Test passwords only. Use them to try each role on the deployed site.

| Role  | Username        | Password      |
|-------|-----------------|---------------|
| Owner | TestAccount142  | CedricVill123 |
| Staff | StaffAccount123 | CedricVill123 |

## Features
**Standard features (Project Development 1)**
- Account registration with validation and hashed passwords
- Login / logout
- Role-based dashboards (Owner and Staff)
- User profile (view and edit own profile)

**Core feature: Transaction Recording**
A junkshop records each purchase from a seller. The user picks a seller, adds one or more
materials with quantities, and the system looks up each material's current buying price,
computes every subtotal and the total payable, and saves the transaction. The purchase form
shows a live estimated total while you type; the server computes the final total on save.

| Action | Who | Notes |
|---|---|---|
| Add / view sellers | Owner, Staff | Contact number is optional but unique |
| Edit / deactivate a seller | Owner, Staff | Deactivate is POST-only and asks for confirmation; sellers are never deleted |
| Record a purchase (Create) | Owner, Staff | Saved with the user who recorded it |
| View transactions (Read) | Owner sees all; Staff see only their own | List and detail pages |
| Void a transaction (Delete) | Owner only | Requires a reason; can be done once |
| Change user roles (Team page) | Owner only | The system always keeps at least one active Owner |

Transactions are never edited or deleted. Corrections are made by voiding (SDD BR-22),
so the audit trail is kept.

**Business rules enforced** (from the SDD)
- At least one line item; each quantity greater than zero (and at most 100,000); a material only once per transaction
- Only active sellers and active materials can be used; a material needs a current price
- The unit price is copied from the current price onto each line, so later price changes never alter it
- Subtotals and the total are computed by the system, rounded to two decimals
- The transaction date cannot be in the future or more than one year in the past
- A void needs a reason and can happen only once
- Saving a transaction and its lines happens in one database transaction (all or nothing)

**Not built (future work):** material and price management screens, inventory and stock
movements, seller contribution scoring, and reports with CSV/PDF export. See the SRS in `docs/`.

**Data model** (follows the SDD ERD): `User` -> `Seller`, `Transaction`;
`Seller` -> `Transaction`; `Transaction` -> `TransactionItem`;
`Material` -> `MaterialPrice`, `TransactionItem`; `MaterialPrice` -> `TransactionItem`.

## Setup
1. Create and activate a virtual environment, then install packages:
   ```
   python -m venv venv
   venv\Scripts\activate         
   pip install -r requirements.txt
   ```
2. Copy `.env.example` to `.env` and fill in your values (never commit `.env`).
   For Supabase use the **Session pooler** details: `DB_HOST=aws-0-<region>.pooler.supabase.com`,
   `DB_PORT=5432`, `DB_NAME=postgres`, `DB_USER=postgres.<project-ref>`, `DB_SSLMODE=require`.
3. Create the tables:
   ```
   python manage.py migrate
   ```
4. Run the app and register your first account (it becomes the Owner; later accounts are Staff):
   ```
   python manage.py runserver 8080
   ```
   Open http://127.0.0.1:8080/register/
5. Load sample materials and prices (needs an Owner account to exist first):
   ```
   python manage.py seed_materials
   ```
   The prices are examples only.

## Try the core feature
1. Log in as the Owner. Open **Sellers -> Add seller**.
2. Open **Record purchase**, choose the seller, add materials and weights, and save.
3. Check the detail page for unit prices, subtotals and the total payable.
4. Open the transaction as Owner and void it with a reason.
5. Register a second account (Staff). It sees only its own transactions and cannot void.

## Project structure
```
config/         settings and root URLs
accounts/       custom User model, registration, login, dashboards, profile, team
transactions/   Seller, Material, MaterialPrice, Transaction, TransactionItem,
                forms, views, services (save/void logic), seed command
templates/      base, partials, accounts/, dashboards/, transactions/
static/css/     timbang.css
docs/           project reports (PD2 report and the final SRS/SDD)
```

## Git workflow
- `main`: stable code only; changes arrive through pull requests
- `develop`: integration branch, created from `main`
- `feature/<name>`: one branch per feature, created from `develop`
  (e.g. `feature/transaction-recording`)
- `fix/<issue>`, `hardening/<area>`, `test/<area>`: Project Development 3 work branches, created from `develop`
- `docs/<name>`: documentation updates

Work branches are merged into `develop` by pull request, and `develop` is merged into `main`
by pull request. Merged branches are not deleted.

## Running the tests
```
python manage.py test
```
Django creates a temporary `test_...` database on your configured PostgreSQL/Supabase server,
runs all tests, and removes it. Your real data is not touched. To run one app or one test:
```
python manage.py test transactions
python manage.py test transactions.tests.VoidTests.test_owner_can_void_once
```
The tests cover valid and invalid purchases, login-required pages, role checks, blocked access
to other users' records, voiding, seller management, registration, login, profile and team management.

## Deployment Steps

TIMBANG is deployed from the `main` branch on Render, with a Supabase PostgreSQL database.

1. **Release the code.** Merge all work branches into `develop`, then open a pull request from `develop` into `main` and merge it.
2. **Database.** Use the Supabase **Session pooler** details from the Setup section (`DB_HOST`, `DB_PORT`, `DB_NAME`, `DB_USER`, `DB_PASSWORD`, `DB_SSLMODE=require`).
3. **Create the web service** on Render from this GitHub repository and choose the `main` branch.
4. **Build command:**
   ```
   pip install -r requirements.txt && python manage.py collectstatic --noinput && python manage.py migrate
   ```
5. **Start command:**
   ```
   gunicorn config.wsgi:application
   ```
6. **Environment variables** (set in the Render dashboard, never committed):

   | Variable | Value |
   |---|---|
   | `DJANGO_SECRET_KEY` | a long random string |
   | `DJANGO_DEBUG` | `False` |
   | `DJANGO_ALLOWED_HOSTS` | your Render domain, e.g. `yourapp.onrender.com` |
   | `DB_HOST`, `DB_PORT`, `DB_NAME`, `DB_USER`, `DB_PASSWORD` | Supabase pooler details |
   | `DB_SSLMODE` | `require` |
   | `DJANGO_USE_HTTPS` | `True` |

7. **Create the test accounts.** Open the live site and register `TestAccount142` first (the first account becomes the Owner), then `StaffAccount123` (Staff). If the accounts already exist in the shared Supabase database, skip this step.
8. **Load the starter materials.** Run `python manage.py seed_materials` once. If Render's shell is not available on your plan, run it from your own computer with `.env` pointing at the same Supabase database.
9. **Verify.** Open the live site and check that the CSS loads, log in as both roles, record a purchase, void it as the Owner, and confirm that an invalid URL shows the custom 404 page.

## Security and data integrity notes
- `DEBUG`, the secret key and database credentials come from `.env` (locally) or the host's environment variables (on Render). `DEBUG` defaults to off.
- Every state-changing action is POST-only with a CSRF token; deactivate and void ask for confirmation.
- Roles are checked in the views (`role_required`), and records are looked up with `get_object_or_404`
  so changing an ID in the URL cannot expose another user's data.
- Saving or voiding a transaction runs in one database transaction (`transaction.atomic`).
- Foreign keys use `PROTECT` so records cannot be orphaned; line items cascade from their transaction.
- Custom 404, 500 and expired-form pages replace Django's debug pages when `DEBUG=False`.
- When `DJANGO_USE_HTTPS` is on, secure cookies, the HTTPS redirect and HSTS are enabled.
- `|safe` is used only on developer-written form help text, never on user input.