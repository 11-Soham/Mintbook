# Mintbook
> Virtual banking, made simple.

## Overview
Mintbook is a self-contained virtual banking web application for exploring everyday banking flows with fictional money. It provides account signup, virtual deposits and withdrawals, member-to-member transfers, transaction history, statements and spending insights using Flask and SQLite. Mintbook is an educational demo and does not hold or move real money.

## Features
- Email and password signup with validation, duplicate-email checks, automatic login and a ₹1,000.00 welcome bonus.
- Secure password hashing, session-based authentication and a 15-minute login lockout after five failed attempts.
- Unique 12-digit account numbers and a dashboard showing balance, monthly totals, spending split, recent activity, notifications and the remaining daily transfer allowance.
- Virtual deposits and withdrawals with notes, categories (Food, Bills, Shopping, Travel, Rent, Other), balance checks and printable receipts.
- Transfers to other active Mintbook members with a review-and-confirm step, password re-entry above ₹10,000, a configurable daily limit and atomic database updates.
- Transaction history with filters for type, date range, amount range and search, plus pagination and CSV export that respects the active filters.
- Monthly statements with opening and closing balances and a print stylesheet.
- Spending insights with category breakdowns, daily average and month navigation.
- In-app notifications with an unread badge and a mark-all-as-read action.
- Saved beneficiaries with add, edit and delete actions, plus prefilled transfer shortcuts.
- Profile editing, password change with current-password verification, recent login activity and account closure only at a zero balance.
- Responsive layout with sidebar and mobile navigation, a persistent light/dark theme toggle, local SVG icons and custom 404 and 500 pages.
- Money stored as integer minor units (paise) and formatted with the ₹ symbol and Indian digit grouping.

## Tech Stack
| Layer | Technology |
| --- | --- |
| Frontend | Jinja2 templates, hand-written CSS, vanilla JavaScript |
| Backend | Python 3.10+, Flask 3.1.3, Werkzeug 3.1.9 |
| Data / Storage | SQLite using Python's built-in `sqlite3` |
| Tools | python-dotenv 1.2.4, pytest 9.2.0, Git |

## Screenshots
No screenshots available.

## Getting Started
### Prerequisites
- Python 3.10 or newer
- `pip`
- Git
- A terminal (PowerShell on Windows, or a shell on macOS/Linux)

No database server is required; the SQLite database is created automatically.

### Installation
Clone the repository:

```bash
git clone https://github.com/11-Soham/Mintbook.git
cd Mintbook
```

On Windows (PowerShell):

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
```

On macOS and Linux:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

The `.env` file is optional because the app has defaults, but set a long random `SECRET_KEY` in it for anything beyond a local demo. You can generate one with:

```bash
python -c "import secrets; print(secrets.token_hex(32))"
```

### Run
Start the development server from the project root:

```powershell
python run.py
```

Then open <http://127.0.0.1:5000>.

The following environment variables can be set in `.env` or the shell:

| Variable | Default | Purpose |
| --- | --- | --- |
| `SECRET_KEY` | Development fallback | Session signing key |
| `DATABASE_URL` | `instance/mintbook.sqlite` | SQLite database path |
| `CURRENCY_SYMBOL` | `₹` | Currency symbol shown in the interface |
| `CURRENCY_CODE` | `INR` | Currency code stored on accounts |
| `DAILY_TRANSFER_LIMIT` | `50000` | Maximum outgoing transfers per UTC day |
| `TRANSFER_PASSWORD_THRESHOLD` | `10000` | Transfers above this amount require the account password |
| `HOST` | `127.0.0.1` | Development server host |
| `PORT` | `5000` | Development server port |
| `FLASK_DEBUG` | `0` | Set to `1` to enable the Flask debugger |

To use a different host or port:

```powershell
$env:HOST = "0.0.0.0"; $env:PORT = "8000"; python run.py
```

Optionally create two demo members and sample ledger data:

```powershell
python scripts\seed_demo_data.py
python scripts\seed_demo_data.py --reset
```

The seed script creates `demo@mintbook.app` and `priya@mintbook.app`, prints their login credentials and generated account numbers, and can rebuild the demo data with `--reset`.

Run the test suite with:

```powershell
python -m pytest -q
```

## Usage
1. Start the app with `python run.py` and open <http://127.0.0.1:5000>.
2. Optionally run `python scripts/seed_demo_data.py` and log in with the demo credentials it prints, or create a new account from the signup page to receive the welcome bonus.
3. Use the dashboard to review the available balance, monthly totals, spending split, recent transactions and remaining daily transfer allowance.
4. Add virtual money with Deposit or withdraw it with Withdraw by entering an amount, optional note and, for withdrawals, a category.
5. Send a transfer from the Transfer page using a recipient's 12-digit account number or a saved beneficiary, review the details, confirm (re-entering the password when required) and view the success page.
6. Open Transactions to filter and search history, export the filtered results as CSV and open any transaction receipt for printing.
7. Open Statements and Insights to review monthly opening and closing balances, category spending and daily averages.
8. Manage saved beneficiaries, notifications, profile details, password, recent login activity and account closure from their pages.
9. Use the theme toggle in the top bar to switch between light and dark mode.

## Project Structure
```text
mintbook/
├── app/
│   ├── __init__.py              # Application factory, CSRF check, filters, headers, error pages
│   ├── config.py                # Environment-backed configuration and defaults
│   ├── db.py                    # SQLite connection handling, schema and transactions
│   ├── models.py                # Users, accounts, ledger operations, transfers, beneficiaries, notifications
│   ├── utils.py                 # Validation, money formatting, auth guard and CSRF helpers
│   ├── routes/
│   │   ├── auth.py              # Landing, signup, login and logout
│   │   ├── dashboard.py         # Dashboard, deposit and withdraw
│   │   ├── transfers.py         # Transfer form, review, confirmation, cancel and success
│   │   ├── transactions.py      # History, CSV export, receipts, statements, insights and notifications
│   │   ├── beneficiaries.py     # Beneficiary list, add, edit and delete
│   │   └── profile.py           # Profile, password change, security activity and account closure
│   ├── static/
│   │   ├── css/                 # base, app, pages, public and print stylesheets
│   │   ├── img/                 # Local logo and favicon SVGs
│   │   └── js/app.js            # Theme toggle, navigation, password visibility, copy, print and form helpers
│   └── templates/
│       ├── base.html            # Shared layout
│       ├── landing.html         # Public landing page
│       ├── dashboard.html       # Account dashboard
│       ├── notifications.html   # Notifications list
│       ├── auth/                # Login and signup templates
│       ├── money/               # Deposit and withdraw forms
│       ├── transfers/           # Transfer form, review and success templates
│       ├── transactions/        # History, receipt, statements and insights templates
│       ├── beneficiaries/       # Beneficiary list and form templates
│       ├── profile/             # Profile, password, security and close-account templates
│       ├── errors/              # Custom 404 and 500 pages
│       └── partials/            # Sidebar, topbar, navigation, flashes, icons, pagination and transaction table
├── docs/screenshots/            # Screenshot folder (currently only .gitkeep)
├── instance/                    # Local SQLite database directory (git-ignored)
├── scripts/seed_demo_data.py    # Demo account and ledger seeding script
├── tests/                       # pytest fixtures and 25 tests for auth, money, history and transfers
├── .env.example                 # Example environment configuration
├── .gitignore                   # Git ignore rules
├── LICENSE                      # MIT License
├── README.md                    # Project documentation
├── requirements.txt             # Python dependencies
└── run.py                       # Development server entry point
```

## Future Improvements
- Add email verification and a password reset flow.
- Add two-factor authentication for login.
- Support scheduled and recurring transfers.
- Add budgets and category limits with spending alerts.

## License
This project is licensed under the MIT License. See the [LICENSE](LICENSE) file for details.

## Author
**Soham Parab**
[GitHub](https://github.com/11-Soham) · [LinkedIn](https://www.linkedin.com/in/soham-parab-5b8b40458)
