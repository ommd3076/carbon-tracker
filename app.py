"""
Carbon Emissions Calculator — Flask Backend (Demo Mode: No Supabase)
Stack: Python + Flask

This version removes Supabase entirely so the UI can be used immediately
with demo login credentials.

Demo login:
- User: user@carbontracker.com / changeme123
- Admin: admin@carbontracker.com / changeme123
"""

from __future__ import annotations

from datetime import datetime
from functools import wraps
import hashlib
import hmac
import io
import csv
import secrets
import uuid
from typing import Any

from flask import Flask, flash, jsonify, redirect, render_template, request, session, url_for, make_response, Response


app = Flask(__name__)
app.secret_key = "carbon-demo-secret-key-change-in-prod"

# Dev-friendly session cookie settings (local testing)
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
app.config["SESSION_COOKIE_SECURE"] = False


# ────────────────────────────────────────────────────────────────
# Demo data (in-memory)
# ────────────────────────────────────────────────────────────────

DEMO_USER_EMAIL = "user@carbontracker.com"
DEMO_ADMIN_EMAIL = "admin@carbontracker.com"
DEMO_PASSWORD = "changeme123"

demo_now = datetime.utcnow().isoformat()

DEMO_USERS = {
    "u1": {
        "user_id": "u1",
        "name": "Demo User",
        "email": DEMO_USER_EMAIL,
        "city": "Mysuru",
        "created_at": demo_now,
        "password": hashlib.sha256(DEMO_PASSWORD.encode()).hexdigest(),
    },
}

DEMO_ADMINS = {
    "a1": {
        "admin_id": "a1",
        "name": "Demo Admin",
        "email": DEMO_ADMIN_EMAIL,
        "created_at": demo_now,
        "password": hashlib.sha256(DEMO_PASSWORD.encode()).hexdigest(),
    }
}

DEMO_CATEGORIES = [
    {"category_id": 1, "category_name": "Transport"},
    {"category_id": 2, "category_name": "Home Energy"},
]

DEMO_FACTORS = [
    {"factor_id": 1, "category_id": 1, "activity_name": "Vehicle - Petrol", "unit": "km", "co2_per_unit": 0.21, "category_name": "Transport"},
    {"factor_id": 2, "category_id": 1, "activity_name": "Vehicle - Diesel", "unit": "km", "co2_per_unit": 0.17, "category_name": "Transport"},
    {"factor_id": 3, "category_id": 1, "activity_name": "Vehicle - EV", "unit": "km", "co2_per_unit": 0.05, "category_name": "Transport"},
    {"factor_id": 4, "category_id": 2, "activity_name": "Electricity", "unit": "kWh", "co2_per_unit": 0.716, "category_name": "Home Energy"},
    {"factor_id": 5, "category_id": 2, "activity_name": "LPG Cylinder", "unit": "kg", "co2_per_unit": 2.98, "category_name": "Home Energy"},
]

DEMO_RECOMMENDATIONS = [
    {
        "recommendation_id": 1,
        "title": "Switch to EV for short trips",
        "description": "Reduce petrol/diesel usage by choosing EV for short commuting distances.",
        "saving_pct": 18,
        "category_name": "Transport",
    },
    {
        "recommendation_id": 2,
        "title": "Use LED bulbs & efficient appliances",
        "description": "Swap to LED lighting and power-efficient appliances to reduce electricity consumption.",
        "saving_pct": 22,
        "category_name": "Home Energy",
    },
    {
        "recommendation_id": 3,
        "title": "Optimize AC settings",
        "description": "Set AC temperature reasonably and reduce runtime to lower home energy emissions.",
        "saving_pct": 15,
        "category_name": "Home Energy",
    },
    {
        "recommendation_id": 4,
        "title": "Carpool or use public transport",
        "description": "Share rides or take public transport to cut fuel usage significantly.",
        "saving_pct": 35,
        "category_name": "Transport",
    },
    {
        "recommendation_id": 5,
        "title": "Install solar panels",
        "description": "Generate your own electricity to reduce grid dependence and emissions.",
        "saving_pct": 60,
        "category_name": "Home Energy",
    },
]

_factors_next_id = 6

# Storage (user_id -> lists/dicts)
USERS = dict(DEMO_USERS)
ADMINS = dict(DEMO_ADMINS)

LOGS: dict[str, list[dict[str, Any]]] = {}
ALERTS: dict[str, list[dict[str, Any]]] = {}
TARGETS: dict[tuple[str, int], dict[str, Any]] = {}
REPORTS: dict[str, list[dict[str, Any]]] = {}


def _next_id(prefix: str) -> str:
    return f"{prefix}{uuid.uuid4().hex[:10]}"


def _json_error(message: str, status: int):
    return jsonify({"error": message}), status


def _ensure_user_storage(user_id: str):
    LOGS.setdefault(user_id, [])
    ALERTS.setdefault(user_id, [])
    REPORTS.setdefault(user_id, [])


def _factor_by_id(factor_id: int) -> dict[str, Any] | None:
    for f in DEMO_FACTORS:
        if int(f["factor_id"]) == int(factor_id):
            return f
    return None


def _hash_password(password: str) -> str:
    return hashlib.sha256(password.encode()).hexdigest()


def _verify_password(password: str, hashed: str) -> bool:
    if not isinstance(password, str) or not isinstance(hashed, str) or not password or not hashed:
        return False
    return hmac.compare_digest(_hash_password(password), hashed)


def _public_user(user: dict[str, Any]) -> dict[str, Any]:
    return {k: v for k, v in user.items() if k != "password"}


def _find_log_by_id(log_id: str, user_id: str | None = None) -> dict[str, Any] | None:
    """Find a log entry by log_id, optionally restricted to a specific user."""
    for uid, logs in LOGS.items():
        if user_id and uid != user_id:
            continue
        for log in logs:
            if log["log_id"] == log_id:
                return log
    return None


def _find_log_owner(log_id: str) -> str | None:
    """Return the user_id that owns a given log_id."""
    for uid, logs in LOGS.items():
        for log in logs:
            if log["log_id"] == log_id:
                return uid
    return None


def _recalculate_monthly_total(user_id: str, year: int, month: int) -> float:
    """Recalculate total CO2 for a user in a given month."""
    user_logs = LOGS.get(user_id, [])
    month_logs = [
        l for l in user_logs
        if l["log_type"] == "Monthly"
        and int(l["log_year"]) == year
        and int(l["log_period"]) == month
    ]
    return sum(l.get("co2_emitted") or 0 for l in month_logs)


def _has_admin_account() -> bool:
    """Check if any non-demo admin accounts exist (or demo one)."""
    return len(ADMINS) > 0


def _seed_demo_data():
    now = datetime.utcnow()
    y, m = now.year, now.month
    u1 = "u1"
    LOGS.setdefault(u1, [])
    ALERTS.setdefault(u1, [])
    REPORTS.setdefault(u1, [])

    seed_entries = (
        [{"factor_id": 1, "quantity": 180, "log_type": "Weekly", "log_year": y, "log_period": w} for w in range(1, 9)]
        + [{"factor_id": 1, "quantity": 180, "log_type": "Weekly", "log_year": y, "log_period": 9}]
        + [{"factor_id": 1, "quantity": 110, "log_type": "Weekly", "log_year": y, "log_period": 6}]
        + [{"factor_id": 1, "quantity": 170, "log_type": "Weekly", "log_year": y, "log_period": 12}]
        + [{"factor_id": 4, "quantity": 320, "log_type": "Monthly", "log_year": y, "log_period": m}]
        + [{"factor_id": 5, "quantity": 14.2, "log_type": "Monthly", "log_year": y, "log_period": m}]
        + [{"factor_id": 5, "quantity": 25, "log_type": "Monthly", "log_year": y, "log_period": m}]
        + [{"factor_id": 4, "quantity": 290, "log_type": "Monthly", "log_year": y, "log_period": max(1, m - 1)}]
        + [{"factor_id": 5, "quantity": 12.8, "log_type": "Monthly", "log_year": y, "log_period": max(1, m - 1)}]
    )

    for entry in seed_entries:
        factor = _factor_by_id(entry["factor_id"])
        if not factor:
            continue
        qty = float(entry["quantity"])
        co2 = round(qty * float(factor["co2_per_unit"]), 4)
        LOGS[u1].append({
            "log_id": _next_id("log_"),
            "user_id": u1,
            "factor_id": entry["factor_id"],
            "quantity": qty,
            "log_type": entry["log_type"],
            "log_year": entry["log_year"],
            "log_period": entry["log_period"],
            "co2_emitted": co2,
            "created_at": datetime.utcnow().isoformat(),
            "emission_factors": {
                "activity_name": factor["activity_name"],
                "unit": factor["unit"],
                "emission_categories": {"category_name": factor["category_name"]},
            },
        })


_seed_demo_data()


def _compute_dashboard(user_id: str):
    now = datetime.utcnow()
    year = now.year
    month = now.month

    _ensure_user_storage(user_id)
    user_logs = LOGS.get(user_id, [])

    # Define "this month" using log_type=Monthly logs within current year/month if provided.
    # The UI sends log_period as week or month number; for monthly logs, treat as month number.
    monthly_logs = [
        l for l in user_logs
        if int(l["log_year"]) == year and l["log_type"] == "Monthly" and int(l["log_period"]) == month
    ]
    total_this_month = sum(l.get("co2_emitted") or 0 for l in monthly_logs)

    # Breakdown by category for this month
    breakdown: dict[str, float] = {}
    for l in monthly_logs:
        f = _factor_by_id(l["factor_id"])
        if not f:
            continue
        cat = f["category_name"]
        breakdown[cat] = breakdown.get(cat, 0.0) + (l.get("co2_emitted") or 0)

    # Trend: last 6 months totals (Monthly logs only)
    trend = []
    for back in range(6):
        # compute (year, month) for each back
        dt = datetime(year=year, month=month, day=1)
        # subtract back months
        m = dt.month - back
        y = dt.year + (m - 1) // 12
        m = (m - 1) % 12 + 1
        ym_logs = [
            l for l in user_logs
            if int(l["log_year"]) == y and l["log_type"] == "Monthly" and int(l["log_period"]) == m
        ]
        total = sum(l.get("co2_emitted") or 0 for l in ym_logs)
        trend.append({"month": m, "year": y, "total_co2": round(total, 4)})

    # Target
    target_obj = TARGETS.get((user_id, year))
    target_kg = target_obj["target_co2_kg"] if target_obj else None

    # Alerts (unread)
    unread_alerts = [a for a in ALERTS.get(user_id, []) if a.get("is_read") is False]
    # Sort by created_at desc
    unread_alerts.sort(key=lambda x: x.get("created_at", ""), reverse=True)

    return {
        "total_co2_this_month": round(total_this_month, 2),
        "breakdown": breakdown,
        "trend": trend,
        "target_kg": target_kg,
        "unread_alerts": len(unread_alerts),
        "alerts": unread_alerts[:50],
    }


def _maybe_create_alert(user_id: str, month_total: float, month: int, year: int):
    # UI expects threshold_kg, actual_kg, alert_type, created_at, is_read
    # Create an alert whenever total_this_month >= 100
    if month_total < 100:
        return

    _ensure_user_storage(user_id)
    existing_for_month = [
        a for a in ALERTS[user_id]
        if a.get("alert_type") == "Monthly CO₂ threshold exceeded"
        and int(a.get("log_year")) == int(year)
        and int(a.get("log_period")) == int(month)
    ]
    if existing_for_month:
        return

    ALERTS[user_id].append({
        "alert_id": _next_id("al_"),
        "user_id": user_id,
        "alert_type": "Monthly CO₂ threshold exceeded",
        "actual_kg": month_total,
        "threshold_kg": 100.0,
        "log_year": year,
        "log_period": month,
        "created_at": datetime.utcnow().isoformat(),
        "is_read": False,
    })


# ── Auth helpers ─────────────────────────────────────────────────
def login_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if "user_id" not in session:
            return jsonify({"error": "Login required"}), 401
        return f(*args, **kwargs)

    return decorated


def admin_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if "admin_id" not in session:
            return jsonify({"error": "Admin access required"}), 403
        return f(*args, **kwargs)

    return decorated


def page_login_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if "user_id" not in session:
            return redirect(url_for("login_page"))
        return f(*args, **kwargs)

    return decorated


def page_admin_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if "admin_id" not in session:
            return redirect(url_for("admin_login_page"))
        return f(*args, **kwargs)

    return decorated


@app.context_processor
def inject_globals():
    return {
        "user_name": session.get("user_name") or session.get("admin_name") or "",
        "is_admin": "admin_id" in session,
    }


# ── Page routes ──────────────────────────────────────────
@app.route("/")
def index():
    if "user_id" in session:
        return redirect(url_for("dashboard_page"))
    if "admin_id" in session:
        return redirect(url_for("admin_overview_page"))
    return redirect(url_for("login_page"))


@app.route("/login", methods=["GET"])
def login_page():
    if "user_id" in session:
        return redirect(url_for("dashboard_page"))
    return render_template("login.html")


@app.route("/login", methods=["POST"])
def login_post():
    email = request.form.get("email", "").strip().lower()
    password = request.form.get("password", "")
    for u in USERS.values():
        stored = u["password"]
        if u["email"].lower() == email and _verify_password(password, stored):
            session["user_id"] = u["user_id"]
            session["user_name"] = u["name"]
            flash("Welcome back!", "success")
            return redirect(url_for("dashboard_page"))
    flash("Invalid credentials", "error")
    return redirect(url_for("login_page"))


@app.route("/register", methods=["GET"])
def register_page():
    return render_template("register.html")


@app.route("/register", methods=["POST"])
def register_post():
    name = request.form.get("name", "").strip()
    email = request.form.get("email", "").strip()
    password = request.form.get("password", "")
    city = request.form.get("city", "").strip()
    if not all([name, email, password, city]):
        flash("All fields are required", "error")
        return redirect(url_for("register_page"))
    for u in USERS.values():
        if u["email"].lower() == email.lower():
            flash("Email already registered", "error")
            return redirect(url_for("register_page"))
    user_id = _next_id("u")
    USERS[user_id] = {
        "user_id": user_id, "name": name, "email": email,
        "password": _hash_password(password), "city": city,
        "created_at": datetime.utcnow().isoformat(),
    }
    _ensure_user_storage(user_id)
    session["user_id"] = user_id
    session["user_name"] = name
    flash("Account created successfully!", "success")
    return redirect(url_for("dashboard_page"))


@app.route("/admin/login", methods=["GET"])
def admin_login_page():
    if "admin_id" in session:
        return redirect(url_for("admin_overview_page"))
    return render_template("admin_login.html")


@app.route("/admin/login", methods=["POST"])
def admin_login_post():
    email = request.form.get("email", "").strip().lower()
    password = request.form.get("password", "")
    for a in ADMINS.values():
        stored = a["password"]
        if a["email"].lower() == email and _verify_password(password, stored):
            session["admin_id"] = a["admin_id"]
            session["admin_name"] = a["name"]
            flash("Admin signed in", "success")
            return redirect(url_for("admin_overview_page"))
    flash("Invalid admin credentials", "error")
    return redirect(url_for("admin_login_page"))


@app.route("/admin/register", methods=["GET"])
def admin_register_page():
    if "admin_id" in session:
        return redirect(url_for("admin_overview_page"))
    if _has_admin_account():
        flash("Admin account already exists. Use admin login.", "error")
        return redirect(url_for("admin_login_page"))
    return render_template("admin_register.html")


@app.route("/admin/register", methods=["POST"])
def admin_register_post():
    if _has_admin_account():
        flash("Admin registration is closed.", "error")
        return redirect(url_for("admin_login_page"))

    name = request.form.get("name", "").strip()
    email = request.form.get("email", "").strip()
    password = request.form.get("password", "")

    if not all([name, email, password]):
        flash("All fields are required", "error")
        return redirect(url_for("admin_register_page"))

    if len(password) < 6:
        flash("Password must be at least 6 characters", "error")
        return redirect(url_for("admin_register_page"))

    for a in ADMINS.values():
        if a["email"].lower() == email.lower():
            flash("Email already registered", "error")
            return redirect(url_for("admin_register_page"))

    admin_id = _next_id("a")
    ADMINS[admin_id] = {
        "admin_id": admin_id,
        "name": name,
        "email": email,
        "password": _hash_password(password),
        "created_at": datetime.utcnow().isoformat(),
    }
    flash("Admin account created. Please sign in.", "success")
    return redirect(url_for("admin_login_page"))


@app.route("/logout")
def logout_page():
    session.clear()
    return redirect(url_for("login_page"))


@app.route("/dashboard")
@page_login_required
def dashboard_page():
    dashboard = _compute_dashboard(session["user_id"])
    return render_template("dashboard.html", dashboard=dashboard, active="dashboard",
                           unread_alerts=dashboard.get("unread_alerts", 0))


@app.route("/log")
@page_login_required
def log_page():
    return render_template("log.html", factors=DEMO_FACTORS, active="log")


@app.route("/history")
@page_login_required
def history_page():
    user_id = session["user_id"]
    _ensure_user_storage(user_id)
    logs = sorted(LOGS.get(user_id, []), key=lambda x: x.get("created_at", ""), reverse=True)

    # Filter support
    search = request.args.get("search", "").strip().lower()
    filter_type = request.args.get("type", "").strip()
    filter_category = request.args.get("category", "").strip()
    filter_month = request.args.get("month", "").strip()

    if search:
        logs = [l for l in logs if search in (l.get("emission_factors", {}).get("activity_name", "")).lower()]
    if filter_type:
        logs = [l for l in logs if l["log_type"] == filter_type]
    if filter_category:
        logs = [l for l in logs if (l.get("emission_factors", {}).get("emission_categories", {}).get("category_name", "")).lower() == filter_category.lower()]
    if filter_month:
        logs = [l for l in logs if str(l.get("log_period")) == filter_month]

    categories = list(set(
        (l.get("emission_factors", {}).get("emission_categories", {}).get("category_name", ""))
        for l in LOGS.get(user_id, [])
        if l.get("emission_factors", {}).get("emission_categories", {}).get("category_name")
    ))

    return render_template("history.html", logs=logs, factors=DEMO_FACTORS,
                           categories=categories, active="history",
                           search=search, filter_type=filter_type,
                           filter_category=filter_category, filter_month=filter_month)


@app.route("/weekly")
@page_login_required
def weekly_page():
    user_id = session["user_id"]
    _ensure_user_storage(user_id)
    now = datetime.utcnow()
    year = now.year

    weekly_logs = [l for l in LOGS.get(user_id, [])
                   if l["log_type"] == "Weekly"
                   and int(l["log_year"]) == year]

    weeks_in_month = []
    for w in range(1, 6):
        week_logs = [l for l in weekly_logs if int(l["log_period"]) == w]
        if not week_logs:
            continue
        total_co2 = sum(l.get("co2_emitted") or 0 for l in week_logs)
        weeks_in_month.append({
            "week": w, "total_co2": round(total_co2, 2), "log_count": len(week_logs),
        })

    all_weeks = sorted(set(int(l["log_period"]) for l in weekly_logs))
    weekly_trend = []
    for w in all_weeks[-8:]:
        w_logs = [l for l in weekly_logs if int(l["log_period"]) == w]
        weekly_trend.append({
            "week": w, "total_co2": round(sum(l.get("co2_emitted") or 0 for l in w_logs), 2),
        })

    total_logs = sum(w["log_count"] for w in weeks_in_month)
    total_co2 = sum(w["total_co2"] for w in weeks_in_month)

    return render_template("weekly.html",
        weeks=weeks_in_month, weekly_trend=weekly_trend,
        total_weeks=len(weeks_in_month), total_logs=total_logs, total_co2=total_co2,
        active="weekly")


@app.route("/monthly")
@page_login_required
def monthly_page():
    user_id = session["user_id"]
    _ensure_user_storage(user_id)
    now = datetime.utcnow()
    year = now.year

    monthly_logs = [l for l in LOGS.get(user_id, [])
                    if l["log_type"] == "Monthly"
                    and int(l["log_year"]) == year]

    months = []
    for m in range(1, 13):
        m_logs = [l for l in monthly_logs if int(l["log_period"]) == m]
        if not m_logs:
            months.append({"month": m, "total_co2": 0, "breakdown": {}, "log_count": 0})
            continue
        total_co2 = sum(l.get("co2_emitted") or 0 for l in m_logs)
        breakdown = {}
        for l in m_logs:
            ef = l.get("emission_factors", {})
            cat = (ef.get("emission_categories") or {}).get("category_name", "Other")
            breakdown[cat] = breakdown.get(cat, 0) + (l.get("co2_emitted") or 0)
        months.append({
            "month": m, "total_co2": round(total_co2, 2),
            "breakdown": {k: round(v, 2) for k, v in breakdown.items()},
            "log_count": len(m_logs),
        })

    yearly_total = sum(m["total_co2"] for m in months)
    target_obj = TARGETS.get((user_id, year))
    target_kg = target_obj["target_co2_kg"] if target_obj else None
    top_months = sorted([m for m in months if m["log_count"] > 0],
                        key=lambda x: x["total_co2"], reverse=True)[:3]

    return render_template("monthly.html",
        months=months, yearly_total=round(yearly_total, 2),
        target_kg=target_kg, year=year, top_months=top_months,
        active="monthly")


@app.route("/reports")
@page_login_required
def reports_page():
    user_id = session["user_id"]
    _ensure_user_storage(user_id)
    reports = sorted(REPORTS.get(user_id, []), key=lambda x: x.get("created_at", ""), reverse=True)
    today = datetime.utcnow().strftime("%Y-%m-%d")
    return render_template("reports.html", reports=reports, today=today, active="reports")


@app.route("/tips")
@page_login_required
def tips_page():
    user_id = session["user_id"]
    _ensure_user_storage(user_id)
    now = datetime.utcnow()
    year, month = now.year, now.month
    user_logs = LOGS.get(user_id, [])

    monthly_logs = [l for l in user_logs if l["log_type"] == "Monthly"
                    and int(l["log_year"]) == year and int(l["log_period"]) == month]
    weekly_logs = [l for l in user_logs if l["log_type"] == "Weekly"
                   and int(l["log_year"]) == year]

    category_emissions: dict[str, float] = {}
    for l in monthly_logs + weekly_logs:
        ef = l.get("emission_factors", {})
        cat = (ef.get("emission_categories") or {}).get("category_name")
        if not cat:
            f = _factor_by_id(l.get("factor_id", 0))
            if f:
                cat = f["category_name"]
            else:
                continue
        category_emissions[cat] = category_emissions.get(cat, 0) + (l.get("co2_emitted") or 0)

    highest_category = max(category_emissions, key=category_emissions.get) if category_emissions else None

    recs = []
    for r in DEMO_RECOMMENDATIONS:
        is_match = highest_category and r["category_name"] == highest_category
        recs.append({
            "recommendation_id": r["recommendation_id"], "title": r["title"],
            "description": r["description"], "saving_pct": r["saving_pct"],
            "category_name": r["category_name"], "is_focus": is_match,
        })
    recs.sort(key=lambda x: (0 if x["is_focus"] else 1, -x["saving_pct"]))

    return render_template("tips.html", highest_category=highest_category,
                           recommendations=recs, active="tips")


@app.route("/admin")
@page_admin_required
def admin_overview_page():
    user_count = len(USERS)
    pending_reports = sum(1 for reports in REPORTS.values()
                          for r in reports if r.get("status") == "Submitted")
    total_logs = sum(len(logs) for logs in LOGS.values())
    total_co2_all = round(sum(
        l.get("co2_emitted") or 0
        for logs in LOGS.values()
        for l in logs
    ), 2)
    return render_template("admin_overview.html", user_count=user_count,
                           pending_reports=pending_reports,
                           total_logs=total_logs,
                           total_co2_all=total_co2_all,
                           active="admin_overview")


@app.route("/admin/reports")
@page_admin_required
def admin_reports_page():
    all_reports = []
    for user_id, reports in REPORTS.items():
        for r in reports:
            if r.get("status") == "Submitted":
                u = USERS.get(user_id) or {"name": "—", "email": "—"}
                all_reports.append({**r, "user_name": u.get("name"), "user_email": u.get("email")})
    all_reports.sort(key=lambda x: x.get("created_at", ""), reverse=True)
    return render_template("admin_reports.html", reports=all_reports, active="admin_reports")


@app.route("/admin/users")
@page_admin_required
def admin_users_page():
    users = sorted(USERS.values(), key=lambda x: x.get("created_at", ""), reverse=True)
    return render_template("admin_users.html", users=users, active="admin_users")


@app.route("/admin/factors")
@page_admin_required
def admin_factors_page():
    return render_template("admin_factors.html", factors=DEMO_FACTORS,
                           categories=DEMO_CATEGORIES, active="admin_factors")


@app.route("/admin/logs")
@page_admin_required
def admin_logs_page():
    all_logs = []
    for user_id, logs in LOGS.items():
        u = USERS.get(user_id) or {"name": "—", "email": "—"}
        for l in logs:
            all_logs.append({**l, "user_name": u.get("name"), "user_email": u.get("email")})
    all_logs.sort(key=lambda x: x.get("created_at", ""), reverse=True)
    return render_template("admin_logs.html", logs=all_logs[:100], active="admin_logs")



# ══════════════════════════════════════════════════════════════════
# AUTH ROUTES
# ══════════════════════════════════════════════════════════════════

@app.route("/api/auth/register", methods=["POST"])
def register():
    data = request.json or {}
    required = ["name", "email", "password", "city"]
    if not all(isinstance(data.get(k), str) and data.get(k).strip() for k in required):
        return _json_error("Missing fields", 400)

    # Check email uniqueness
    for u in USERS.values():
        if u["email"].lower() == data["email"].strip().lower():
            return _json_error("Email already registered", 409)

    user_id = _next_id("u")
    USERS[user_id] = {
        "user_id": user_id,
        "name": data["name"].strip(),
        "email": data["email"].strip(),
        "password": _hash_password(data["password"]),
        "city": data["city"].strip(),
        "created_at": datetime.utcnow().isoformat(),
    }
    _ensure_user_storage(user_id)

    session["user_id"] = user_id
    session["user_name"] = USERS[user_id]["name"]
    return jsonify({"message": "Registered successfully", "user": _public_user(USERS[user_id])}), 201


@app.route("/api/auth/login", methods=["POST"])
def login():
    data = request.json or {}
    email = str(data.get("email", "")).strip().lower()
    password = data.get("password")

    for u in USERS.values():
        stored = u["password"]
        if u["email"].lower() == email and _verify_password(password, stored):
            session["user_id"] = u["user_id"]
            session["user_name"] = u["name"]
            return jsonify({"message": "Login successful", "user_id": u["user_id"], "name": u["name"]})

    return _json_error("Invalid credentials", 401)


@app.route("/api/auth/admin/login", methods=["POST"])
def admin_login():
    data = request.json or {}
    email = str(data.get("email", "")).strip().lower()
    password = data.get("password")

    for a in ADMINS.values():
        stored = a["password"]
        if a["email"].lower() == email and _verify_password(password, stored):
            session["admin_id"] = a["admin_id"]
            session["admin_name"] = a["name"]
            return jsonify({"message": "Admin login successful", "admin_id": a["admin_id"], "admin_name": a["name"]})

    return _json_error("Invalid admin credentials", 401)


@app.route("/api/auth/admin/register", methods=["POST"])
def api_admin_register():
    data = request.json or {}
    if _has_admin_account():
        return _json_error("Admin registration is closed", 403)

    name = data.get("name", "").strip()
    email = data.get("email", "").strip()
    password = data.get("password", "")

    if not all([name, email, password]):
        return _json_error("Missing fields", 400)
    if len(password) < 6:
        return _json_error("Password must be at least 6 characters", 400)

    for a in ADMINS.values():
        if a["email"].lower() == email.lower():
            return _json_error("Email already registered", 409)

    admin_id = _next_id("a")
    ADMINS[admin_id] = {
        "admin_id": admin_id,
        "name": name,
        "email": email,
        "password": _hash_password(password),
        "created_at": datetime.utcnow().isoformat(),
    }
    return jsonify({"message": "Admin registered successfully"}), 201


@app.route("/api/auth/logout", methods=["POST"])
def logout():
    session.clear()
    return jsonify({"message": "Logged out"})


@app.route("/api/auth/me", methods=["GET"])
def auth_me():
    if "user_id" in session:
        return jsonify({
            "logged_in": True,
            "is_admin": False,
            "user": {
                "user_id": session.get("user_id"),
                "name": session.get("user_name"),
            }
        })

    if "admin_id" in session:
        return jsonify({
            "logged_in": True,
            "is_admin": True,
            "admin": {
                "admin_id": session.get("admin_id"),
                "name": session.get("admin_name"),
            }
        })

    return jsonify({"logged_in": False, "is_admin": False})


# ══════════════════════════════════════════════════════════════════
# EMISSION FACTORS
# ══════════════════════════════════════════════════════════════════

@app.route("/api/factors", methods=["GET"])
def get_factors():
    # Match UI expectations: factors array with factor_id, activity_name, unit, co2_per_unit, emission_categories.category_name
    out = []
    for f in DEMO_FACTORS:
        out.append({
            "factor_id": f["factor_id"],
            "category_id": f["category_id"],
            "activity_name": f["activity_name"],
            "unit": f["unit"],
            "co2_per_unit": f["co2_per_unit"],
            "emission_categories": {"category_name": f["category_name"]},
        })
    return jsonify(out)


@app.route("/api/categories", methods=["GET"])
def get_categories():
    return jsonify(DEMO_CATEGORIES)


# ══════════════════════════════════════════════════════════════════
# ACTIVITY LOGS
# ══════════════════════════════════════════════════════════════════

@app.route("/api/logs", methods=["POST"])
@login_required
def add_log():
    data = request.json or {}
    user_id = session["user_id"]

    required = ["factor_id", "quantity", "log_type", "log_year", "log_period"]
    if not all(k in data for k in required):
        return _json_error("Missing fields", 400)

    factor = _factor_by_id(data["factor_id"])
    if not factor:
        return _json_error("Invalid factor_id", 400)

    quantity = float(data["quantity"])
    co2_per_unit = float(factor["co2_per_unit"])
    co2_emitted = round(quantity * co2_per_unit, 4)

    log = {
        "log_id": _next_id("log_"),
        "user_id": user_id,
        "factor_id": int(data["factor_id"]),
        "quantity": quantity,
        "log_type": data["log_type"],
        "log_year": int(data["log_year"]),
        "log_period": int(data["log_period"]),
        "co2_emitted": co2_emitted,
        "created_at": datetime.utcnow().isoformat(),
        # match UI nested join used in history table
        "emission_factors": {
            "activity_name": factor["activity_name"],
            "unit": factor["unit"],
            "emission_categories": {"category_name": factor["category_name"]},
        },
    }

    _ensure_user_storage(user_id)
    LOGS[user_id].append(log)

    # create alert if needed (monthly logs for current month)
    # month_total used for current (log_year, log_period) for Monthly logs
    if log["log_type"] == "Monthly":
        user_month_logs = [
            l for l in LOGS[user_id]
            if l["log_type"] == "Monthly"
            and int(l["log_year"]) == int(log["log_year"])
            and int(l["log_period"]) == int(log["log_period"])
        ]
        month_total = sum(l.get("co2_emitted") or 0 for l in user_month_logs)
        _maybe_create_alert(user_id, month_total, int(log["log_period"]), int(log["log_year"]))

    return jsonify({"message": "Activity logged", "log": log}), 201


@app.route("/api/logs", methods=["GET"])
@login_required
def get_logs():
    user_id = session["user_id"]
    _ensure_user_storage(user_id)

    out = list(LOGS.get(user_id, []))
    out.sort(key=lambda x: x.get("created_at", ""), reverse=True)
    return jsonify(out[:50])


@app.route("/api/logs/<log_id>", methods=["PUT"])
@login_required
def update_log(log_id: str):
    user_id = session["user_id"]
    data = request.json or {}

    log = _find_log_by_id(log_id, user_id)
    if not log:
        return _json_error("Log not found or access denied", 404)

    factor_id = int(data.get("factor_id", log["factor_id"]))
    quantity = float(data.get("quantity", log["quantity"]))
    log_type = data.get("log_type", log["log_type"])
    log_year = int(data.get("log_year", log["log_year"]))
    log_period = int(data.get("log_period", log["log_period"]))

    if quantity <= 0:
        return _json_error("Quantity must be positive", 400)

    factor = _factor_by_id(factor_id)
    if not factor:
        return _json_error("Invalid factor_id", 400)

    co2_emitted = round(quantity * float(factor["co2_per_unit"]), 4)

    log["factor_id"] = factor_id
    log["quantity"] = quantity
    log["log_type"] = log_type
    log["log_year"] = log_year
    log["log_period"] = log_period
    log["co2_emitted"] = co2_emitted
    log["emission_factors"] = {
        "activity_name": factor["activity_name"],
        "unit": factor["unit"],
        "emission_categories": {"category_name": factor["category_name"]},
    }
    log["updated_at"] = datetime.utcnow().isoformat()

    if log_type == "Monthly":
        _maybe_create_alert(user_id, _recalculate_monthly_total(user_id, log_year, log_period), log_period, log_year)

    return jsonify({"message": "Log updated", "log": log})


@app.route("/api/logs/<log_id>", methods=["DELETE"])
@login_required
def delete_log(log_id: str):
    user_id = session["user_id"]

    log = _find_log_by_id(log_id, user_id)
    if not log:
        return _json_error("Log not found or access denied", 404)

    owner_id = _find_log_owner(log_id)
    if owner_id and owner_id in LOGS:
        LOGS[owner_id] = [l for l in LOGS[owner_id] if l["log_id"] != log_id]

    return jsonify({"message": "Log deleted"})


# ══════════════════════════════════════════════════════════════════
# DASHBOARD STATS
# ══════════════════════════════════════════════════════════════════

@app.route("/api/dashboard", methods=["GET"])
@login_required
def get_dashboard():
    user_id = session["user_id"]

    # Ensure alerts exist for current month (if user already has logs)
    now = datetime.utcnow()
    month_logs = [
        l for l in LOGS.get(user_id, [])
        if l["log_type"] == "Monthly" and int(l["log_year"]) == now.year and int(l["log_period"]) == now.month
    ]
    month_total = sum(l.get("co2_emitted") or 0 for l in month_logs)
    _maybe_create_alert(user_id, month_total, now.month, now.year)

    return jsonify(_compute_dashboard(user_id))


# ══════════════════════════════════════════════════════════════════
# WEEKLY SUMMARY
# ══════════════════════════════════════════════════════════════════

@app.route("/api/summary/weekly", methods=["GET"])
@login_required
def get_weekly_summary():
    user_id = session["user_id"]
    _ensure_user_storage(user_id)
    now = datetime.utcnow()
    year = int(request.args.get("year", now.year))
    month = int(request.args.get("month", now.month))

    weekly_logs = [l for l in LOGS.get(user_id, [])
                   if l["log_type"] == "Weekly"
                   and int(l["log_year"]) == year]

    weeks_in_month = []
    for w in range(1, 6):
        week_logs = [l for l in weekly_logs if int(l["log_period"]) == w]
        if not week_logs:
            continue
        total_co2 = sum(l.get("co2_emitted") or 0 for l in week_logs)
        breakdown = {}
        for l in week_logs:
            ef = l.get("emission_factors", {})
            cat = "Transport"
            breakdown[cat] = breakdown.get(cat, 0) + (l.get("co2_emitted") or 0)
        weeks_in_month.append({
            "week": w,
            "total_co2": round(total_co2, 2),
            "breakdown": breakdown,
            "log_count": len(week_logs),
        })

    # Weekly trend for last 8 weeks
    all_weeks = sorted(set(int(l["log_period"]) for l in weekly_logs))
    weekly_trend = []
    for w in all_weeks[-8:]:
        w_logs = [l for l in weekly_logs if int(l["log_period"]) == w]
        weekly_trend.append({
            "week": w,
            "total_co2": round(sum(l.get("co2_emitted") or 0 for l in w_logs), 2),
        })

    return jsonify({
        "year": year,
        "month": month,
        "weeks": weeks_in_month,
        "weekly_trend": weekly_trend,
    })


# ══════════════════════════════════════════════════════════════════
# MONTHLY SUMMARY
# ══════════════════════════════════════════════════════════════════

@app.route("/api/summary/monthly", methods=["GET"])
@login_required
def get_monthly_summary():
    user_id = session["user_id"]
    _ensure_user_storage(user_id)
    now = datetime.utcnow()
    year = int(request.args.get("year", now.year))

    monthly_logs = [l for l in LOGS.get(user_id, [])
                    if l["log_type"] == "Monthly"
                    and int(l["log_year"]) == year]

    months = []
    for m in range(1, 13):
        m_logs = [l for l in monthly_logs if int(l["log_period"]) == m]
        if not m_logs:
            months.append({
                "month": m,
                "total_co2": 0,
                "breakdown": {},
                "log_count": 0,
            })
            continue
        total_co2 = sum(l.get("co2_emitted") or 0 for l in m_logs)
        breakdown = {}
        for l in m_logs:
            ef = l.get("emission_factors", {})
            cat = (ef.get("emission_categories") or {}).get("category_name", "Other")
            breakdown[cat] = breakdown.get(cat, 0) + (l.get("co2_emitted") or 0)
        months.append({
            "month": m,
            "total_co2": round(total_co2, 2),
            "breakdown": {k: round(v, 2) for k, v in breakdown.items()},
            "log_count": len(m_logs),
        })

    # Calculate yearly total
    yearly_total = sum(m["total_co2"] for m in months)

    # Get annual target
    target_obj = TARGETS.get((user_id, year))
    target_kg = target_obj["target_co2_kg"] if target_obj else None

    return jsonify({
        "year": year,
        "months": months,
        "yearly_total": round(yearly_total, 2),
        "target_kg": target_kg,
    })


# ══════════════════════════════════════════════════════════════════
# TARGETS
# ══════════════════════════════════════════════════════════════════

@app.route("/api/targets", methods=["POST"])
@login_required
def set_target():
    data = request.json or {}
    user_id = session["user_id"]
    year = int(data.get("target_year") or datetime.utcnow().year)
    if "target_co2_kg" not in data:
        return _json_error("Missing target_co2_kg", 400)

    TARGETS[(user_id, year)] = {
        "user_id": user_id,
        "target_year": year,
        "target_co2_kg": float(data["target_co2_kg"]),
    }
    return jsonify({"message": "Target set successfully"})


# ══════════════════════════════════════════════════════════════════
# ALERTS
# ══════════════════════════════════════════════════════════════════

@app.route("/api/alerts", methods=["GET"])
@login_required
def get_alerts():
    user_id = session["user_id"]
    _ensure_user_storage(user_id)
    out = list(ALERTS.get(user_id, []))
    out.sort(key=lambda x: x.get("created_at", ""), reverse=True)
    return jsonify(out)


@app.route("/api/alerts/read", methods=["POST"])
@login_required
def mark_alerts_read():
    user_id = session["user_id"]
    _ensure_user_storage(user_id)
    for a in ALERTS.get(user_id, []):
        a["is_read"] = True
    return jsonify({"message": "All alerts marked as read"})


# ══════════════════════════════════════════════════════════════════
# REPORTS
# ══════════════════════════════════════════════════════════════════

@app.route("/api/reports", methods=["POST"])
@login_required
def create_report():
    data = request.json or {}
    user_id = session["user_id"]

    if "from_date" not in data or "to_date" not in data:
        return _json_error("Missing from_date/to_date", 400)

    # Total CO2 for the user (all logs for demo simplicity)
    _ensure_user_storage(user_id)
    total_co2 = sum(l.get("co2_emitted") or 0 for l in LOGS.get(user_id, []))

    report_id = int(secrets.randbelow(10_000_000))
    report = {
        "report_id": report_id,
        "user_id": user_id,
        "report_type": data.get("report_type", "Monthly"),
        "from_date": data["from_date"],
        "to_date": data["to_date"],
        "total_co2_kg": round(total_co2, 4),
        "status": "Submitted",
        "created_at": datetime.utcnow().isoformat(),
    }
    REPORTS[user_id].append(report)
    return jsonify({"message": "Report submitted", "report": report}), 201


@app.route("/api/reports", methods=["GET"])
@login_required
def get_reports():
    user_id = session["user_id"]
    _ensure_user_storage(user_id)
    out = list(REPORTS.get(user_id, []))
    out.sort(key=lambda x: x.get("created_at", ""), reverse=True)
    return jsonify(out)


# ══════════════════════════════════════════════════════════════════
# RECOMMENDATIONS
# ══════════════════════════════════════════════════════════════════

@app.route("/api/recommendations", methods=["GET"])
def get_recommendations():
    out = []
    for r in DEMO_RECOMMENDATIONS:
        out.append({
            "recommendation_id": r["recommendation_id"],
            "title": r["title"],
            "description": r["description"],
            "saving_pct": r["saving_pct"],
            "emission_categories": {"category_name": r["category_name"]},
        })
    out.sort(key=lambda x: x.get("saving_pct", 0), reverse=True)
    return jsonify(out)


@app.route("/api/recommendations/personalized", methods=["GET"])
@login_required
def get_personalized_recommendations():
    user_id = session["user_id"]
    _ensure_user_storage(user_id)

    now = datetime.utcnow()
    year, month = now.year, now.month

    user_logs = LOGS.get(user_id, [])

    monthly_logs = [
        l for l in user_logs
        if l["log_type"] == "Monthly" and int(l["log_year"]) == year and int(l["log_period"]) == month
    ]

    weekly_logs = [
        l for l in user_logs
        if l["log_type"] == "Weekly" and int(l["log_year"]) == year
    ]

    # Compute emissions by category
    category_emissions: dict[str, float] = {}

    for l in monthly_logs + weekly_logs:
        ef = l.get("emission_factors", {})
        cat = (ef.get("emission_categories") or {}).get("category_name")
        if not cat:
            f = _factor_by_id(l.get("factor_id", 0))
            if f:
                cat = f["category_name"]
            else:
                continue
        category_emissions[cat] = category_emissions.get(cat, 0) + (l.get("co2_emitted") or 0)

    # Find highest emission category
    highest_category = max(category_emissions, key=category_emissions.get) if category_emissions else None

    # Sort recommendations: those matching highest category first, then by saving_pct
    recs = []
    for r in DEMO_RECOMMENDATIONS:
        is_match = highest_category and r["category_name"] == highest_category
        recs.append({
            "recommendation_id": r["recommendation_id"],
            "title": r["title"],
            "description": r["description"],
            "saving_pct": r["saving_pct"],
            "emission_categories": {"category_name": r["category_name"]},
            "is_focus": is_match,
        })

    # Sort: focus first, then by saving_pct
    recs.sort(key=lambda x: (0 if x["is_focus"] else 1, -x["saving_pct"]))

    return jsonify({
        "highest_category": highest_category,
        "recommendations": recs,
    })


# ══════════════════════════════════════════════════════════════════
# ADMIN ROUTES
# ══════════════════════════════════════════════════════════════════

@app.route("/api/admin/reports", methods=["GET"])
@admin_required
def admin_get_reports():
    # UI expects: fields + users(name,email) nesting
    # Only Submitted
    all_reports = []
    for user_id, reports in REPORTS.items():
        for r in reports:
            if r.get("status") == "Submitted":
                u = USERS.get(user_id) or {"name": "—", "email": "—"}
                all_reports.append({
                    **r,
                    "users": {"name": u.get("name"), "email": u.get("email")}
                })
    all_reports.sort(key=lambda x: x.get("created_at", ""), reverse=True)
    return jsonify(all_reports)


@app.route("/api/admin/reports/<int:report_id>/review", methods=["POST"])
@admin_required
def admin_review_report(report_id: int):
    # Update status for matching report
    for user_id, reports in REPORTS.items():
        for r in reports:
            if int(r.get("report_id")) == int(report_id):
                r["status"] = "Reviewed"
                r["reviewed_by"] = session.get("admin_id")
                return jsonify({"message": "Report marked as reviewed"})
    return _json_error("Report not found", 404)


@app.route("/api/admin/users", methods=["GET"])
@admin_required
def admin_get_users():
    out = []
    for u in USERS.values():
        out.append({
            "user_id": u["user_id"],
            "name": u["name"],
            "email": u["email"],
            "city": u.get("city"),
            "created_at": u.get("created_at"),
        })
    # Stable order
    out.sort(key=lambda x: x.get("created_at", ""), reverse=True)
    return jsonify(out)


@app.route("/api/admin/factors", methods=["POST"])
@admin_required
def admin_add_factor():
    global _factors_next_id
    data = request.json or {}
    required = ["activity_name", "unit", "co2_per_unit", "category_id"]
    if not all(k in data for k in required):
        return _json_error("Missing fields", 400)

    cat = next((c for c in DEMO_CATEGORIES if int(c["category_id"]) == int(data["category_id"])), None)
    if not cat:
        return _json_error("Invalid category_id", 400)

    factor = {
        "factor_id": _factors_next_id,
        "category_id": int(data["category_id"]),
        "activity_name": data["activity_name"],
        "unit": data["unit"],
        "co2_per_unit": float(data["co2_per_unit"]),
        "category_name": cat["category_name"],
    }
    DEMO_FACTORS.append(factor)
    _factors_next_id += 1
    return jsonify({"message": "Factor added", "factor": factor}), 201


@app.route("/api/admin/factors/<int:factor_id>", methods=["PUT"])
@admin_required
def admin_update_factor(factor_id: int):
    data = request.json or {}
    for f in DEMO_FACTORS:
        if int(f["factor_id"]) == factor_id:
            if "activity_name" in data:
                f["activity_name"] = data["activity_name"]
            if "unit" in data:
                f["unit"] = data["unit"]
            if "co2_per_unit" in data:
                f["co2_per_unit"] = float(data["co2_per_unit"])
            if "category_id" in data:
                cat = next((c for c in DEMO_CATEGORIES if int(c["category_id"]) == int(data["category_id"])), None)
                if cat:
                    f["category_id"] = int(data["category_id"])
                    f["category_name"] = cat["category_name"]
            return jsonify({"message": "Factor updated", "factor": f})
    return _json_error("Factor not found", 404)


@app.route("/api/admin/factors/<int:factor_id>", methods=["DELETE"])
@admin_required
def admin_delete_factor(factor_id: int):
    global DEMO_FACTORS
    for i, f in enumerate(DEMO_FACTORS):
        if int(f["factor_id"]) == factor_id:
            DEMO_FACTORS.pop(i)
            return jsonify({"message": "Factor deleted"})
    return _json_error("Factor not found", 404)


@app.route("/api/admin/logs", methods=["GET"])
@admin_required
def admin_get_all_logs():
    all_logs = []
    for user_id, logs in LOGS.items():
        u = USERS.get(user_id) or {"name": "—", "email": "—"}
        for l in logs:
            entry = {**l, "users": {"name": u.get("name"), "email": u.get("email")}}
            all_logs.append(entry)
    all_logs.sort(key=lambda x: x.get("created_at", ""), reverse=True)
    return jsonify(all_logs[:100])


@app.route("/api/admin/logs/<user_id>", methods=["GET"])
@admin_required
def admin_get_user_logs(user_id: str):
    u = USERS.get(user_id)
    if not u:
        return _json_error("User not found", 404)
    logs = LOGS.get(user_id, [])
    logs.sort(key=lambda x: x.get("created_at", ""), reverse=True)
    return jsonify({
        "user": {"user_id": u["user_id"], "name": u["name"], "email": u["email"]},
        "logs": logs[:100],
    })


@app.route("/api/admin/logs/<log_id>", methods=["PUT"])
@admin_required
def admin_update_log(log_id: str):
    data = request.json or {}

    log = _find_log_by_id(log_id)
    if not log:
        return _json_error("Log not found", 404)

    owner_id = _find_log_owner(log_id)

    factor_id = int(data.get("factor_id", log["factor_id"]))
    quantity = float(data.get("quantity", log["quantity"]))
    log_type = data.get("log_type", log["log_type"])
    log_year = int(data.get("log_year", log["log_year"]))
    log_period = int(data.get("log_period", log["log_period"]))

    if quantity <= 0:
        return _json_error("Quantity must be positive", 400)

    factor = _factor_by_id(factor_id)
    if not factor:
        return _json_error("Invalid factor_id", 400)

    co2_emitted = round(quantity * float(factor["co2_per_unit"]), 4)

    log["factor_id"] = factor_id
    log["quantity"] = quantity
    log["log_type"] = log_type
    log["log_year"] = log_year
    log["log_period"] = log_period
    log["co2_emitted"] = co2_emitted
    log["emission_factors"] = {
        "activity_name": factor["activity_name"],
        "unit": factor["unit"],
        "emission_categories": {"category_name": factor["category_name"]},
    }
    log["updated_at"] = datetime.utcnow().isoformat()

    if owner_id and log_type == "Monthly":
        _maybe_create_alert(owner_id, _recalculate_monthly_total(owner_id, log_year, log_period), log_period, log_year)

    return jsonify({"message": "Log updated", "log": log})


@app.route("/api/admin/logs/<log_id>", methods=["DELETE"])
@admin_required
def admin_delete_log(log_id: str):
    log = _find_log_by_id(log_id)
    if not log:
        return _json_error("Log not found", 404)

    owner_id = _find_log_owner(log_id)
    if owner_id and owner_id in LOGS:
        LOGS[owner_id] = [l for l in LOGS[owner_id] if l["log_id"] != log_id]

    return jsonify({"message": "Log deleted"})


# ══════════════════════════════════════════════════════════════════
# EXPORT
# ══════════════════════════════════════════════════════════════════

@app.route("/reports/export")
@page_login_required
def export_reports_csv():
    user_id = session["user_id"]
    _ensure_user_storage(user_id)

    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["Report Type", "From", "To", "Total CO2 (kg)", "Status", "Created"])

    for r in sorted(REPORTS.get(user_id, []), key=lambda x: x.get("created_at", ""), reverse=True):
        writer.writerow([
            r.get("report_type", ""),
            r.get("from_date", ""),
            r.get("to_date", ""),
            r.get("total_co2_kg", 0),
            r.get("status", ""),
            r.get("created_at", "")[:10],
        ])

    resp = make_response(output.getvalue())
    resp.headers["Content-Type"] = "text/csv"
    resp.headers["Content-Disposition"] = "attachment; filename=carbon_reports.csv"
    return resp


# ── Run ──────────────────────────────────────────────────────────
if __name__ == "__main__":
    app.run(debug=True, port=5000)
