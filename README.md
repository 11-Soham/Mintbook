# Mintbook

**Virtual banking, made simple.** Mintbook is a complete, self-contained virtual banking web app built with Flask, SQLite, Jinja2 and hand-written CSS. It is designed as a polished portfolio project and a safe playground for exploring everyday banking flows — no real money, no external services, no CDNs.

> **Mintbook is a fictional educational demo.** It is not a bank, it does not handle real money, and nothing in this repository should be used for actual financial activity.

---

## Table of contents

- [Features](#features)
- [Tech stack](#tech-stack)
- [Screenshots](#screenshots)
- [Getting started](#getting-started)
  - [Windows (PowerShell)](#windows-powershell)
  - [macOS and Linux](#macos-and-linux)
- [Demo credentials](#demo-credentials)
- [Configuration](#configuration)
- [Running the tests](#running-the-tests)
- [Seeding and resetting demo data](#seeding-and-resetting-demo-data)
- [Project structure](#project-structure)
- [How the money layer works](#how-the-money-layer-works)
- [Security notes](#security-notes)
- [Future improvements](#future-improvements)
- [License](#license)

---

## Features

### Accounts and authentication

- Email + password signup with validation, confirmation and a welcome bonus.
- Secure password hashing, session management and a friendly login experience.
- Login lockout for 15 minutes after five failed attempts.
- Unique, randomly allocated 12-digit account numbers.

### Everyday banking

- Dashboard with available balance, monthly in/out totals, spending split, recent activity, notifications and daily transfer allowance.
- Virtual deposits with optional notes and a printable receipt.
- Withdrawals with categories (Food, Bills, Shopping, Travel, Rent, Other), balance checks and receipts.
- Transfers to any active Mintbook member in a two-step review → confirm flow.
- Atomic transfers: both ledger rows and both balances commit or roll back together.
- Password re-entry for transfers above the configured threshold (default ₹10,000).
- Daily outgoing transfer limit from configuration (default ₹50,000, resets at midnight UTC).

### History and reporting

- Filterable transaction history by type, date range, amount range and free-text search.
- Pagination (10 per page) with filter-preserving links.
- CSV export that respects the active filters and guards against spreadsheet formula injection.
- Printable receipts scoped to the signed-in account.
- Monthly statements with opening/closing balances and a print stylesheet.
- Spending insights with category breakdown, averages and month navigation.
- In-app notifications with unread badge and “mark all as read”.

### People and profile

- Saved beneficiaries with add, edit and delete.
- Beneficiary shortcuts prefill the transfer form.
- Profile editing, password change with current-password verification, recent login activity and account closure (only at a zero balance).

### Interface

- Responsive multi-page layout with sidebar, mobile navigation and top bar.
- Light/dark theme toggle remembered in `localStorage`.
- Hand-written CSS design system; no frameworks, no CDN assets.
- Inline SVG icon set, local logo/favicon, subtle motion and accessible focus states.
- Custom 404 and 500 pages.
- All money formatted with Indian digit grouping and the ₹ symbol.

---

## Tech stack

| Layer | Choice |
| --- | --- |
| Language | Python 3.10+ (tested with 3.14) |
| Web framework | Flask 3.1 |
| Templating | Jinja2 |
| Database | SQLite (standard library `sqlite3`) |
| Styling | Hand-written CSS (custom properties, flexbox, grid) |
| Interactivity | Vanilla JavaScript |
| Forms/security | Flask sessions, Werkzeug password hashing, custom CSRF |
| Tests | pytest |

No frontend framework, CSS framework, icon CDN, analytics, external API or web font is used. Everything ships with the repository.

---

## Screenshots

Screenshots are kept in [`docs/screenshots/`](docs/screenshots/) and are intentionally left as placeholders in this repository. Suggested captures:

| Page | Suggested file |
| --- | --- |
| Landing page | `docs/screenshots/landing.png` |
| Dashboard (light) | `docs/screenshots/dashboard-light.png` |
| Dashboard (dark) | `docs/screenshots/dashboard-dark.png` |
| Transfer review | `docs/screenshots/transfer-review.png` |
| Transaction history | `docs/screenshots/transactions.png` |
| Spending insights | `docs/screenshots/insights.png` |
| Printable receipt | `docs/screenshots/receipt.png` |

To add one, save the image at the path above and embed it in this section, for example:

```markdown
![Mintbook dashboard](docs/screenshots/dashboard-light.png)
```

---

## Getting started

### Prerequisites

- Python 3.10 or newer
- `pip`
- A terminal (PowerShell on Windows, any shell on macOS/Linux)

The app creates its SQLite database automatically on first run. No database server is required.

### Windows (PowerShell)

```powershell
# From the project root
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt

# Optional: create your local configuration
Copy-Item .env.example .env

python run.py
```

If PowerShell blocks the activation script, run this once for the current user:

```powershell
Set-ExecutionPolicy -Scope CurrentUser RemoteSigned
```

### macOS and Linux

```bash
# From the project root
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

# Optional: create your local configuration
cp .env.example .env

python run.py
```

Open **<http://127.0.0.1:5000>**.

To use a different host or port:

```powershell
$env:HOST = "0.0.0.0"; $env:PORT = "8000"; python run.py
```

```bash
HOST=0.0.0.0 PORT=8000 python run.py
```

> The built-in Flask server is for local development only. For a real deployment, serve the WSGI app with a production server and add HTTPS, a durable database and proper secrets management.

---

## Demo credentials

The repository ships with a seed script that creates two members and a realistic ledger:

| Member | Email | Password |
| --- | --- | --- |
| Aarav Mehta | `demo@mintbook.app` | `Mintbook@123` |
| Priya Sharma | `priya@mintbook.app` | `Mintbook@123` |

After seeding, the script prints both 12-digit account numbers. Use Priya's account number to try a transfer, or sign up a third account through the UI.

New signups receive a **₹1,000.00 virtual welcome bonus** automatically.

---

## Configuration

Mintbook reads optional environment variables (via `python-dotenv` from `.env`):

| Variable | Default | Purpose |
| --- | --- | --- |
| `SECRET_KEY` | development fallback | Session signing key. **Set a long random value outside local demos.** |
| `DATABASE_URL` | `instance/mintbook.sqlite` | SQLite file path. Relative paths resolve from the project root. |
| `CURRENCY_SYMBOL` | `₹` | Symbol shown throughout the interface. |
| `CURRENCY_CODE` | `INR` | Currency code stored on accounts. |
| `DAILY_TRANSFER_LIMIT` | `50000` | Maximum outgoing transfers per day, in major units. |
| `TRANSFER_PASSWORD_THRESHOLD` | `10000` | Transfers above this amount ask for the account password again. |
| `HOST` | `127.0.0.1` | Development server host. |
| `PORT` | `5000` | Development server port. |
| `FLASK_DEBUG` | `0` | Set to `1` to enable the Flask debugger locally. |

Generate a strong secret key with:

```bash
python -c "import secrets; print(secrets.token_hex(32))"
```

`instance/` is git-ignored, so your local database and real `.env` stay out of version control.

---

## Running the tests

```powershell
# Windows
.\.venv\Scripts\python.exe -m pytest -q
```

```bash
# macOS / Linux
python -m pytest -q
```

The suite uses a temporary SQLite database per test and exercises the real HTTP routes and CSRF-protected forms. It currently covers:

- signup, duplicate email handling, login/logout and lockout after five failures
- CSRF rejection
- deposits, withdrawals, invalid amounts and overdrawing
- transfer success, self-transfer, insufficient funds, password threshold, daily limit and ownership checks
- atomic rollback when a ledger write fails partway through a transfer
- history filters, invalid filters, pagination and CSV exports
- private receipts, statements, insights and notifications

Expected result: **25 passed**.

---

## Seeding and resetting demo data

The seed script is idempotent: running it again does not duplicate the demo members. Use `--reset` to delete and recreate only the two demo accounts with fresh data.

```powershell
# Create demo data if it is missing
.\.venv\Scripts\python.exe scripts\seed_demo_data.py

# Wipe and recreate the demo members, accounts, ledger and notifications
.\.venv\Scripts\python.exe scripts\seed_demo_data.py --reset
```

The script prints the generated account numbers and current balances. It prints ₹ correctly on Windows terminals by reconfiguring stdout to UTF-8.

To start completely fresh, stop the server and delete the SQLite files in `instance/`, then run the app or seed script again.

---

## Project structure

```text
mintbook/
├── app/
│   ├── __init__.py            # Application factory, hooks, CSRF, filters, errors
│   ├── config.py              # Environment-backed configuration
│   ├── db.py                  # Connection handling, schema, atomic transactions
│   ├── models.py              # Users, accounts, ledger, transfers, beneficiaries
│   ├── utils.py               # Validation, money formatting, auth guard, CSRF
│   ├── routes/
│   │   ├── auth.py            # Signup, login, logout
│   │   ├── dashboard.py       # Dashboard, deposit, withdraw
│   │   ├── transfers.py       # Transfer form, review, confirm, success
│   │   ├── transactions.py    # History, CSV, receipts, statements, insights
│   │   ├── beneficiaries.py   # Beneficiary CRUD
│   │   └── profile.py         # Profile, password, security, closure
│   ├── static/
│   │   ├── css/               # base, app, pages, public, print stylesheets
│   │   ├── img/               # Local logo and favicon
│   │   └── js/app.js          # Theme, navigation, toasts, copy, print, reveals
│   └── templates/
│       ├── base.html
│       ├── landing.html
│       ├── dashboard.html
│       ├── notifications.html
│       ├── auth/              # Login, signup, auth layout
│       ├── money/             # Deposit and withdraw forms
│       ├── transfers/         # Form, review, success
│       ├── transactions/      # History, receipt, statements, insights
│       ├── beneficiaries/     # List and form
│       ├── profile/           # Profile, password, security, close account
│       ├── errors/            # Custom 404 and 500
│       └── partials/          # Sidebar, topbar, icons, pagination, flashes
├── docs/screenshots/          # Screenshot placeholders (.gitkeep)
├── instance/                  # Local SQLite database (git-ignored)
├── scripts/seed_demo_data.py  # Demo data seeding and reset
├── tests/                     # pytest fixtures, helpers and 25 tests
├── .env.example
├── .gitignore
├── LICENSE                    # MIT, 2026
├── README.md
├── requirements.txt
└── run.py                     # Development entry point
```

---

## How the money layer works

Money is never stored as a float. Every amount is an **integer number of paise** (`₹1.00 = 100`), validated to at most two decimal places at the edge and converted with `Decimal`. Display formatting handles Indian digit grouping (`₹1,06,002.00`) while CSV exports use plain decimal values.

Key invariants:

- A debit uses a conditional `UPDATE ... WHERE balance_minor >= ?` so a stale balance cannot overdraw an account.
- Deposits, withdrawals and transfers each run inside one `BEGIN IMMEDIATE` SQLite transaction.
- A transfer writes the sender debit, recipient credit, both ledger rows and a notification in the same transaction. Any exception rolls all of it back.
- Transfer references use the `MB-YYYYMMDD-XXXXXX` format with a unique constraint and retry logic.
- Daily limits count completed `transfer_out` rows for the current UTC day inside the same transaction as the new transfer.

---

## Security notes

This project includes deliberately stronger-than-demo defaults:

- Passwords are hashed with Werkzeug’s default secure hashing scheme; plaintext passwords are never stored.
- Every POST form includes a CSRF token, and the server compares tokens in constant time. Missing or invalid tokens flash a friendly message and redirect rather than leaking errors.
- All SQL uses parameterised queries. Search terms are escaped for `LIKE`.
- Receipts, beneficiaries and transactions are always scoped to the signed-in user; cross-account access returns 404.
- Account closure requires a zero balance and password re-entry.
- Transfer recipients are re-resolved at review and confirmation time, and a session nonce prevents replaying an old review form.
- Session cookies are `HttpOnly` and `SameSite=Lax`; responses send `X-Content-Type-Options`, `X-Frame-Options` and `Referrer-Policy` headers.
- Login lockout after five failures lasts 15 minutes.

Before exposing a similar app to the internet, you would additionally need:

- HTTPS-only cookies (`SESSION_COOKIE_SECURE=True`), HSTS and a strict Content Security Policy.
- A production WSGI server and reverse proxy with rate limiting.
- A durable database (for example PostgreSQL) and encrypted backups.
- Email verification, password reset, MFA and real KYC/AML controls.
- Secret management, audit logging and monitoring.
- A real banking partner and regulatory compliance — Mintbook is **not** any of that.

---

## Future improvements

- Email verification and password reset flows.
- Two-factor authentication and trusted-device management.
- Scheduled and recurring transfers.
- PDF statements and downloadable receipts.
- Budgets and category limits with alerts.
- Searchable, date-grouped transaction history with saved filter presets.
- Admin/support tooling and an audit trail.
- PostgreSQL support and migrations.
- End-to-end browser tests for the theme toggle, copy buttons and responsive navigation.

---

## License

Released under the [MIT License](LICENSE). Copyright © 2026.

---

**Mintbook is a virtual bank for learning and demonstration. It is not affiliated with any financial institution and must not be used to hold or move real money.**
