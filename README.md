# Carbon Emissions Calculator

A full-stack web application to track household carbon emissions.

**Stack:** Python + Flask · Supabase (PostgreSQL) · HTML/CSS/JS

---

## Project Structure

```
carbon_tracker/
├── app.py               ← Flask backend (all API routes)
├── requirements.txt     ← Python dependencies
├── schema.sql           ← Supabase DB schema + triggers + seed data
├── .env.example         ← Environment variables template
└── templates/
    └── index.html       ← Frontend dashboard
```

---

## Setup Instructions

### Step 1 — Supabase setup

1. Go to [https://supabase.com](https://supabase.com) and create a free account
2. Create a new project (note your project URL and anon key)
3. Go to **SQL Editor** in your Supabase dashboard
4. Paste the full contents of `schema.sql` and click **Run**
5. All 10 tables, triggers, and seed data will be created

---

### Step 2 — Environment variables

```bash
cp .env.example .env
```

Open `.env` and fill in:

```
SUPABASE_URL=https://your-project-ref.supabase.co
SUPABASE_KEY=your-anon-public-key
SECRET_KEY=any-random-secret-string
```

Find these in Supabase → **Project Settings** → **API**

---

### Step 3 — Install Python dependencies

```bash
pip install -r requirements.txt
```

---

### Step 4 — Run the app

```bash
python app.py
```

Open your browser at: **http://localhost:5000**

---

## Features

### User side
| Feature | Description |
|---|---|
| Register / Login | Secure session-based auth |
| Log activity | Log weekly fuel (km) or monthly energy (kWh / LPG) |
| Dashboard | Monthly CO₂ total, breakdown by category, trend |
| Alerts | Auto-raised when monthly CO₂ exceeds 100 kg |
| Reports | Generate and submit monthly/annual reports |
| Tips | Reduction recommendations per category |
| Set target | Annual CO₂ goal with progress tracking |

### Admin side
| Feature | Description |
|---|---|
| Admin login | Separate admin auth |
| View users | All registered users |
| Review reports | Approve submitted user reports |
| Overview | User count and pending report count |

---

## API Routes

### Auth
| Method | Route | Description |
|---|---|---|
| POST | `/api/auth/register` | Register new user |
| POST | `/api/auth/login` | User login |
| POST | `/api/auth/admin/login` | Admin login |
| POST | `/api/auth/logout` | Logout |

### User
| Method | Route | Description |
|---|---|---|
| GET | `/api/dashboard` | Dashboard stats + alerts + trend |
| GET | `/api/factors` | All emission factors |
| POST | `/api/logs` | Log a new activity |
| GET | `/api/logs` | Get user activity history |
| POST | `/api/targets` | Set annual CO₂ target |
| GET | `/api/alerts` | Get all alerts |
| POST | `/api/alerts/read` | Mark all alerts as read |
| POST | `/api/reports` | Submit a new report |
| GET | `/api/reports` | Get user reports |
| GET | `/api/recommendations` | Get reduction tips |

### Admin
| Method | Route | Description |
|---|---|---|
| GET | `/api/admin/users` | List all users |
| GET | `/api/admin/reports` | List submitted reports |
| POST | `/api/admin/reports/<id>/review` | Mark report as reviewed |
| POST | `/api/admin/factors` | Add new emission factor |

---

## Database Tables (10 total)

| # | Table | Purpose |
|---|---|---|
| 1 | admin | System administrators |
| 2 | users | Registered users |
| 3 | emission_categories | Transport / Home Energy |
| 4 | emission_factors | CO₂ per unit for each activity |
| 5 | activity_logs | All user activity entries |
| 6 | monthly_summary | Aggregated monthly totals |
| 7 | user_targets | Annual CO₂ goals |
| 8 | recommendations | Tips per category |
| 9 | reports | Generated emission reports |
| 10 | alerts | Auto-triggered threshold alerts |

---

## Tracked Activities

| Activity | Unit | Logged | CO₂/unit |
|---|---|---|---|
| Vehicle - Petrol | km | Weekly | 0.21 kg |
| Vehicle - Diesel | km | Weekly | 0.17 kg |
| Vehicle - EV | km | Weekly | 0.05 kg |
| Electricity | kWh | Monthly | 0.716 kg |
| LPG Cylinder | kg | Monthly | 2.98 kg |

---

## Default Admin Credentials

```
Email:    admin@carbontracker.com
Password: changeme123
```

> Change this immediately after first login in Supabase → Table Editor → admin

---

## Notes

- CO₂ is auto-calculated via a PostgreSQL trigger on every activity insert
- Alerts are auto-raised via a second trigger when monthly CO₂ exceeds 100 kg
- Passwords are stored plain in this version — hash them with `bcrypt` before deploying
