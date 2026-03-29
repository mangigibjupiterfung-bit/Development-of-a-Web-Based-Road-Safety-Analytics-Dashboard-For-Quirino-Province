import sqlite3

conn = sqlite3.connect("database.db")
c = conn.cursor()

# ================= USERS TABLE =================
c.execute("""
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT UNIQUE NOT NULL,
    password TEXT NOT NULL,
    role TEXT NOT NULL,
    blocked INTEGER DEFAULT 0
)
""")

# ================= ACCIDENTS TABLE =================
c.execute("""
CREATE TABLE IF NOT EXISTS accidents (
    id INTEGER PRIMARY KEY AUTOINCREMENT,

    -- ownership
    user TEXT NOT NULL,
    submitted_by TEXT,

    -- location
    barangay TEXT,
    municipality TEXT,

    -- time & environment
    date TEXT,
    time_of_day_hour INTEGER,          
    day_night TEXT,
    weather_conditions TEXT,
    road_conditions TEXT,
    light_conditions TEXT,

    -- accident details
    total_vehicles INTEGER,
    vehicles_involved TEXT,
    vehicle_category TEXT,
    type_of_road TEXT,
    type_of_accident TEXT,

    -- driver & impact
    driver_age_group TEXT,              -- Child, Teen, Young Adult, Adult, Old
    num_casualties INTEGER
)
""")

# ================= DEFAULT ADMIN =================
c.execute("""
INSERT OR IGNORE INTO users (username, password, role)
VALUES ('admin', 'admin123', 'admin')
""")

conn.commit()
conn.close()

print("✅ Database ready")
