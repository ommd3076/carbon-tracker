-- ============================================
-- Carbon Emissions Calculator — Supabase Schema
-- Run this in Supabase SQL Editor
-- ============================================

-- 1. Admin
CREATE TABLE admin (
    admin_id    SERIAL PRIMARY KEY,
    name        VARCHAR(100),
    email       VARCHAR(100) UNIQUE NOT NULL,
    password    VARCHAR(255) NOT NULL,
    role        VARCHAR(20) DEFAULT 'Moderator' CHECK (role IN ('Super Admin', 'Moderator')),
    created_at  TIMESTAMP DEFAULT NOW()
);

-- 2. Users
CREATE TABLE users (
    user_id    SERIAL PRIMARY KEY,
    name       VARCHAR(100),
    email      VARCHAR(100) UNIQUE NOT NULL,
    password   VARCHAR(255) NOT NULL,
    city       VARCHAR(100),
    created_at TIMESTAMP DEFAULT NOW()
);

-- 3. Emission Categories
CREATE TABLE emission_categories (
    category_id   SERIAL PRIMARY KEY,
    category_name VARCHAR(100) NOT NULL
);

-- 4. Emission Factors
CREATE TABLE emission_factors (
    factor_id     SERIAL PRIMARY KEY,
    category_id   INT REFERENCES emission_categories(category_id),
    activity_name VARCHAR(100) NOT NULL,
    unit          VARCHAR(20)  NOT NULL,
    co2_per_unit  DECIMAL(10,4) NOT NULL
);

-- 5. Activity Logs
CREATE TABLE activity_logs (
    log_id       SERIAL PRIMARY KEY,
    user_id      INT REFERENCES users(user_id) ON DELETE CASCADE,
    factor_id    INT REFERENCES emission_factors(factor_id),
    quantity     DECIMAL(10,2) NOT NULL,
    log_type     VARCHAR(10) CHECK (log_type IN ('Weekly', 'Monthly')),
    log_year     INT NOT NULL,
    log_period   INT NOT NULL,
    co2_emitted  DECIMAL(10,4),
    created_at   TIMESTAMP DEFAULT NOW()
);

-- 6. Monthly Summary
CREATE TABLE monthly_summary (
    summary_id SERIAL PRIMARY KEY,
    user_id    INT REFERENCES users(user_id) ON DELETE CASCADE,
    month      INT NOT NULL,
    year       INT NOT NULL,
    total_co2  DECIMAL(10,4) DEFAULT 0,
    UNIQUE(user_id, month, year)
);

-- 7. User Targets
CREATE TABLE user_targets (
    target_id     SERIAL PRIMARY KEY,
    user_id       INT REFERENCES users(user_id) ON DELETE CASCADE,
    target_year   INT NOT NULL,
    target_co2_kg DECIMAL(10,2) NOT NULL
);

-- 8. Recommendations
CREATE TABLE recommendations (
    rec_id      SERIAL PRIMARY KEY,
    category_id INT REFERENCES emission_categories(category_id),
    title       VARCHAR(200),
    description TEXT,
    saving_pct  DECIMAL(5,2)
);

-- 9. Reports
CREATE TABLE reports (
    report_id    SERIAL PRIMARY KEY,
    user_id      INT REFERENCES users(user_id) ON DELETE CASCADE,
    reviewed_by  INT REFERENCES admin(admin_id),
    report_type  VARCHAR(20) CHECK (report_type IN ('Monthly', 'Annual', 'Custom')),
    from_date    DATE NOT NULL,
    to_date      DATE NOT NULL,
    total_co2_kg DECIMAL(10,4),
    status       VARCHAR(20) DEFAULT 'Draft' CHECK (status IN ('Draft', 'Submitted', 'Reviewed')),
    created_at   TIMESTAMP DEFAULT NOW()
);

-- 10. Alerts
CREATE TABLE alerts (
    alert_id     SERIAL PRIMARY KEY,
    user_id      INT REFERENCES users(user_id) ON DELETE CASCADE,
    category_id  INT REFERENCES emission_categories(category_id),
    alert_type   VARCHAR(30) CHECK (alert_type IN ('Threshold Exceeded', 'Target At Risk', 'Monthly Spike')),
    threshold_kg DECIMAL(10,4),
    actual_kg    DECIMAL(10,4),
    is_read      BOOLEAN DEFAULT FALSE,
    created_at   TIMESTAMP DEFAULT NOW()
);

-- ============================================
-- Trigger: Auto-calculate CO2 on insert
-- ============================================
CREATE OR REPLACE FUNCTION calc_co2()
RETURNS TRIGGER AS $$
DECLARE
    factor DECIMAL(10,4);
BEGIN
    SELECT co2_per_unit INTO factor
    FROM emission_factors WHERE factor_id = NEW.factor_id;
    NEW.co2_emitted := NEW.quantity * factor;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER trg_calc_co2
BEFORE INSERT ON activity_logs
FOR EACH ROW EXECUTE FUNCTION calc_co2();

-- ============================================
-- Trigger: Auto-raise alert if total > 100 kg
-- ============================================
CREATE OR REPLACE FUNCTION check_alert()
RETURNS TRIGGER AS $$
DECLARE
    monthly_total DECIMAL(10,4);
    threshold     DECIMAL(10,4) := 100.0;
BEGIN
    SELECT COALESCE(SUM(co2_emitted), 0) INTO monthly_total
    FROM activity_logs
    WHERE user_id = NEW.user_id
      AND log_year = NEW.log_year
      AND EXTRACT(MONTH FROM created_at) = EXTRACT(MONTH FROM NOW());

    IF monthly_total > threshold THEN
        INSERT INTO alerts (user_id, alert_type, threshold_kg, actual_kg)
        VALUES (NEW.user_id, 'Threshold Exceeded', threshold, monthly_total)
        ON CONFLICT DO NOTHING;
    END IF;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER trg_check_alert
AFTER INSERT ON activity_logs
FOR EACH ROW EXECUTE FUNCTION check_alert();

-- ============================================
-- Seed Data
-- ============================================
INSERT INTO emission_categories (category_name) VALUES
('Transport'), ('Home Energy');

INSERT INTO emission_factors (category_id, activity_name, unit, co2_per_unit) VALUES
(1, 'Vehicle - Petrol',  'km',  0.2100),
(1, 'Vehicle - Diesel',  'km',  0.1700),
(1, 'Vehicle - EV',      'km',  0.0500),
(2, 'Electricity',       'kWh', 0.7160),
(2, 'LPG Cylinder',      'kg',  2.9800);

INSERT INTO recommendations (category_id, title, description, saving_pct) VALUES
(1, 'Switch to EV',   'Replace petrol/diesel vehicle with an electric vehicle', 75.00),
(1, 'Carpool',        'Share rides to reduce per-person emissions',             50.00),
(2, 'LED bulbs',      'Replace all bulbs with LED to cut electricity usage',    20.00),
(2, 'Solar panels',   'Install rooftop solar to reduce grid dependence',        60.00);

INSERT INTO admin (name, email, password, role) VALUES
('Super Admin', 'admin@carbontracker.com', 'changeme123', 'Super Admin');
