import sqlite3
import pandas as pd
from flask import (
    Flask, render_template, request,
    redirect, session, url_for
)


# ======================================================
# APP SETUP
# ======================================================
app = Flask(__name__)
app.secret_key = "road_safety_secret"
DB_NAME = "database.db"


# ======================================================
# DATABASE
# ======================================================
def get_db():
    conn = sqlite3.connect(DB_NAME, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn


# ======================================================
# AUTH
# ======================================================
@app.route("/", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        conn = get_db()
        user = conn.execute(
            """
            SELECT username, role
            FROM users
            WHERE username=? AND password=? AND blocked=0
            """,
            (request.form["username"], request.form["password"])
        ).fetchone()
        conn.close()

        if user:
            session["user"] = user["username"]
            session["role"] = user["role"]
            return redirect("/admin" if user["role"] == "admin" else "/user")

    return render_template("login.html")


@app.route("/logout")
def logout():
    session.clear()
    return redirect("/")


# ======================================================
# USER DASHBOARD
# ======================================================
@app.route("/user")
def dashboard_user():
    if session.get("role") != "user":
        return redirect("/")

    open_section = request.args.get("open_section")
    import_message = request.args.get("msg")
    start_date = request.args.get("start_date")
    end_date = request.args.get("end_date")

    conn = get_db()
    
    # Base query
    query = "SELECT * FROM accidents WHERE submitted_by = ?"
    params = [session["user"]]

    # Apply date filters
    if start_date:
        query += " AND date >= ?"
        params.append(start_date)
    if end_date:
        query += " AND date <= ?"
        params.append(end_date)

    from preprocessing import preprocess_accidents_df

    df = pd.read_sql(query, conn, params=params)
    df = preprocess_accidents_df(df)


    if df.empty:
        conn.close()
        return render_template(
            "dashboard_user.html",
            no_data=True,
            total_accidents=0,
            total_locations=0,
            date_range="No data",
            monthly_trend={},
            day_night_risk={},
            road_type_risk={},
            weather_risk={},
            age_risk={},
            barangay_impact={},
            barangay_risk={},
            hourly_accidents={},
            hourly_casualties={},
            my_accidents=[],
            open_section=open_section,
            import_message=import_message,
            total_casualties=0,
            most_dangerous_hour="N/A"
        )

    # Parse dates
    df["date_parsed"] = pd.to_datetime(df["date"], errors="coerce")

    # KPIs
    total_casualties = int(df["num_casualties"].fillna(0).sum())
    most_dangerous_hour_row = conn.execute(f"""
        SELECT time_of_day_hour
        FROM accidents
        WHERE submitted_by = ?
        {"AND date >= ? AND date <= ?" if start_date and end_date else ""}
        {"AND date >= ?" if start_date and not end_date else ""}
        {"AND date <= ?" if end_date and not start_date else ""}
        GROUP BY time_of_day_hour
        ORDER BY COUNT(*) DESC
        LIMIT 1
    """, params).fetchone()
    most_dangerous_hour = f"{most_dangerous_hour_row['time_of_day_hour']}:00" if most_dangerous_hour_row else "N/A"

    # Charts: convert to dicts for JS
    monthly_trend = df.dropna(subset=["date_parsed"]).groupby(df["date_parsed"].dt.strftime("%Y-%m")).size().to_dict()
    day_night_risk = df["day_night"].value_counts().to_dict()
    road_type_risk = df["type_of_road"].value_counts().to_dict()
    weather_risk = df["weather_conditions"].value_counts().to_dict()
    age_risk = df["driver_age_group"].value_counts().to_dict()
    barangay_risk = df["barangay"].value_counts().head(5).to_dict()
    vehicle_category_risk = df["vehicle_category"].value_counts().to_dict()

    vehicles_flat = (
        df["vehicles_involved"]
        .dropna()
        .str.split(",")
        .explode()
        .str.strip()
    )

    vehicles_involved_risk = vehicles_flat.value_counts().to_dict()

    total_vehicles_dist = (
        df["total_vehicles"]
        .fillna(0)
        .astype(int)
        .value_counts()
        .sort_index()
        .to_dict()
    )


    # Hourly data as dicts
    hourly_accidents = [
    {"hour": int(r["hour"]), "count": int(r["count"])}
    for r in conn.execute(f"""
        SELECT time_of_day_hour AS hour, COUNT(*) AS count
        FROM accidents
        WHERE time_of_day_hour IS NOT NULL
          AND submitted_by = ?
          {'' if not start_date else 'AND date >= ?'}
          {'' if not end_date else 'AND date <= ?'}
        GROUP BY time_of_day_hour
        ORDER BY hour
    """, params).fetchall()
]
    hourly_casualties = [
        {"hour": int(r["hour"]), "casualties": int(r["casualties"] or 0)}
        for r in conn.execute(f"""
            SELECT time_of_day_hour AS hour, SUM(num_casualties) AS casualties
            FROM accidents
            WHERE time_of_day_hour IS NOT NULL
              AND submitted_by = ?
              {'' if not start_date else 'AND date >= ?'}
              {'' if not end_date else 'AND date <= ?'}
            GROUP BY time_of_day_hour
            ORDER BY hour
        """, params).fetchall()
]

    
    barangay_impact = (
        df.groupby("barangay")["num_casualties"]
        .sum()
        .sort_values(ascending=False)
        .head(5)
        .to_dict()
    )


    conn.close()

    return render_template(
        "dashboard_user.html",
        no_data=False,
        total_accidents=len(df),
        total_locations=df[["barangay", "municipality"]].drop_duplicates().shape[0],
        date_range=(
            f"{df['date_parsed'].min():%m/%d/%Y} → {df['date_parsed'].max():%m/%d/%Y}"
            if df["date_parsed"].notna().any() else "No valid dates"
        ),
        monthly_trend=monthly_trend,
        day_night_risk=day_night_risk,
        road_type_risk=road_type_risk,
        weather_risk=weather_risk,
        age_risk=age_risk,
        my_accidents=df.drop(columns=["date_parsed"]).to_dict("records"),
        hourly_accidents=hourly_accidents,
        hourly_casualties=hourly_casualties,
        open_section=open_section,
        import_message=import_message,
        total_casualties=total_casualties,
        most_dangerous_hour=most_dangerous_hour,
        barangay_impact=barangay_impact,
        barangay_risk=barangay_risk,
        vehicle_category_risk=vehicle_category_risk,
        vehicles_involved_risk=vehicles_involved_risk,
        total_vehicles_dist=total_vehicles_dist,

    )


# ======================================================
# IMPORT ACCIDENTS  ✅ THIS ENDPOINT NOW EXISTS
# ======================================================
@app.route("/import_accidents", methods=["POST"])
def import_accidents():
    if session.get("role") != "user":
        return redirect("/")

    file = request.files.get("file")
    if not file:
        return redirect(url_for(
            "dashboard_user",
            open_section="import_accidents",
            msg="No file uploaded"
        ))

    try:
        df = (
            pd.read_excel(file)
            if file.filename.endswith((".xlsx", ".xls"))
            else pd.read_csv(file)
        )

        # normalize columns
        df.columns = (
            df.columns.str.strip()
                      .str.lower()
                      .str.replace(" ", "_")
        )

        REQUIRED = [
            "barangay",
            "municipality",
            "date",
            "type_of_road",
            "type_of_accident"
        ]

        if not all(col in df.columns for col in REQUIRED):
            raise ValueError("Missing required columns")

        # optional fields (safe defaults)
        df["day_night"] = df.get("day_night", "")
        df["time_of_day_hour"] = df.get("time_of_day_hour")
        df["weather_conditions"] = df.get("weather_conditions", "")
        df["road_conditions"] = df.get("road_conditions", "")
        df["light_conditions"] = df.get("light_conditions", "")
        df["driver_age_group"] = df.get("driver_age_group", "")
        df["num_casualties"] = df.get("num_casualties", 0)

        # force date → string
        df["date"] = pd.to_datetime(df["date"], errors="coerce") \
                        .dt.strftime("%Y-%m-%d")

        conn = get_db()

        for _, r in df.iterrows():
            conn.execute("""
                INSERT INTO accidents (
                    user,
                    submitted_by,
                    barangay,
                    municipality,
                    date,
                    time_of_day_hour,
                    day_night,
                    weather_conditions,
                    road_conditions,
                    light_conditions,
                    type_of_road,
                    type_of_accident,
                    driver_age_group,
                    num_casualties
                ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)
            """, (
                session["user"],
                session["user"],
                str(r["barangay"]).strip(),
                str(r["municipality"]).strip(),
                r["date"],
                int(r["time_of_day_hour"]) if pd.notna(r["time_of_day_hour"]) else None,
                str(r["day_night"]).strip(),
                str(r["weather_conditions"]).strip(),
                str(r["road_conditions"]).strip(),
                str(r["light_conditions"]).strip(),
                str(r["type_of_road"]).strip(),
                str(r["type_of_accident"]).strip(),
                str(r["driver_age_group"]).strip(),
                int(r["num_casualties"]) if pd.notna(r["num_casualties"]) else 0
            ))

        conn.commit()
        conn.close()

        msg = "Import successful ✅"

    except Exception as e:
        msg = f"Import failed: {e}"

    return redirect(url_for(
        "dashboard_user",
        open_section="import_accidents",
        msg=msg
    ))


# ======================================================
# ADMIN DASHBOARD
# ======================================================
@app.route("/admin")
def dashboard_admin():
    if session.get("role") != "admin":
        return redirect("/")

    # === DATE FILTER PARAMS ===
    start_date = request.args.get("start_date")
    end_date = request.args.get("end_date")

    conn = get_db()

    # === USERS LIST (UNCHANGED) ===
    users = conn.execute("""
        SELECT id, username, role, blocked
        FROM users
        ORDER BY username
    """).fetchall()
    users = [dict(u) for u in users]

    # === BASE QUERY ===
    query = "SELECT * FROM accidents WHERE 1=1"
    params = []

    if start_date:
        query += " AND date >= ?"
        params.append(start_date)

    if end_date:
        query += " AND date <= ?"
        params.append(end_date)

    from preprocessing import preprocess_accidents_df

    df = pd.read_sql(query, conn, params=params)
    df = preprocess_accidents_df(df)


    if df.empty:
        conn.close()
        return render_template(
            "dashboard_admin.html",
            no_data=True,
            users=users
        )

    # === DATE PARSE ===
    df["date_parsed"] = pd.to_datetime(df["date"], errors="coerce")

    date_range = (
        f"{df['date_parsed'].min():%m/%d/%Y} → "
        f"{df['date_parsed'].max():%m/%d/%Y}"
        if df["date_parsed"].notna().any()
        else "No valid dates"
    )

    # === KPIs ===
    total_casualties = int(df["num_casualties"].fillna(0).sum())

    most_dangerous_hour_row = conn.execute(f"""
        SELECT time_of_day_hour
        FROM accidents
        WHERE time_of_day_hour IS NOT NULL
        {'' if not start_date else 'AND date >= ?'}
        {'' if not end_date else 'AND date <= ?'}
        GROUP BY time_of_day_hour
        ORDER BY COUNT(*) DESC
        LIMIT 1
    """, params).fetchone()

    most_dangerous_hour = (
        f"{most_dangerous_hour_row['time_of_day_hour']}:00"
        if most_dangerous_hour_row else "N/A"
    )

    # === HOURLY ACCIDENTS ===
    hourly_accidents = [
        {"hour": int(r["hour"]), "count": int(r["count"])}
        for r in conn.execute(f"""
            SELECT time_of_day_hour AS hour, COUNT(*) AS count
            FROM accidents
            WHERE time_of_day_hour IS NOT NULL
            {'' if not start_date else 'AND date >= ?'}
            {'' if not end_date else 'AND date <= ?'}
            GROUP BY time_of_day_hour
            ORDER BY hour
        """, params).fetchall()
    ]

    # === HOURLY CASUALTIES ===
    hourly_casualties = [
        {"hour": int(r["hour"]), "casualties": int(r["casualties"] or 0)}
        for r in conn.execute(f"""
            SELECT time_of_day_hour AS hour, SUM(num_casualties) AS casualties
            FROM accidents
            WHERE time_of_day_hour IS NOT NULL
            {'' if not start_date else 'AND date >= ?'}
            {'' if not end_date else 'AND date <= ?'}
            GROUP BY time_of_day_hour
            ORDER BY hour
        """, params).fetchall()
    ]

    # === MONTHLY TREND ===
    monthly = (
        df.dropna(subset=["date_parsed"])
        .groupby(df["date_parsed"].dt.to_period("M"))
        .size()
        .reset_index(name="accidents")
    )

    monthly_trend = [
        {
            "year": int(r["date_parsed"].year),
            "month": int(r["date_parsed"].month),
            "accidents": int(r["accidents"])
        }
        for _, r in monthly.iterrows()
    ]

    # === RISK ANALYTICS ===
    weather_risk = df["weather_conditions"].value_counts().to_dict()
    age_risk = df["driver_age_group"].value_counts().to_dict()
    barangay_risk = df["barangay"].value_counts().head(5).to_dict()
    municipal_risk=df["municipality"].value_counts().to_dict()
    vehicle_category_risk = df["vehicle_category"].value_counts().to_dict()

    vehicles_flat = (
        df["vehicles_involved"]
        .dropna()
        .str.split(",")
        .explode()
        .str.strip()
    )

    vehicles_involved_risk = vehicles_flat.value_counts().to_dict()
    
    total_vehicles_dist = (
        df["total_vehicles"]
        .fillna(0)
        .astype(int)
        .value_counts()
        .sort_index()
        .to_dict()
    )



    barangay_impact = (
        df.groupby("barangay")["num_casualties"]
        .sum()
        .sort_values(ascending=False)
        .head(5)
        .to_dict()
    )
    
    conn.close()
    

    return render_template(
        "dashboard_admin.html",
        no_data=False,

        # KPIs
        total_accidents=len(df),
        total_users=df["submitted_by"].nunique(),
        total_locations=df[["barangay", "municipality"]].drop_duplicates().shape[0],
        total_casualties=total_casualties,
        most_dangerous_hour=most_dangerous_hour,
        date_range=date_range,
        hourly_accidents=hourly_accidents,
        hourly_casualties=hourly_casualties,
        

        # Charts
        monthly_trend=monthly_trend,
        municipal_risk=municipal_risk,
        day_night_risk=[
            {"day_night": k, "count": int(v)}
            for k, v in df["day_night"].value_counts().items()
        ],
        road_type_risk=[
            {"type_of_road": k, "count": int(v)}
            for k, v in df["type_of_road"].value_counts().items()
        ],
        weather_risk=weather_risk,
        age_risk=age_risk,
        barangay_impact=barangay_impact,
        barangay_risk=barangay_risk,
        vehicle_category_risk=vehicle_category_risk,
    vehicles_involved_risk=vehicles_involved_risk,
    total_vehicles_dist=total_vehicles_dist,


        users=users,
        accidents=df.drop(columns=["date_parsed"], errors="ignore").to_dict("records")

    )

@app.route("/admin/create_user", methods=["POST"])
def admin_create_user():
    if session.get("role") != "admin":
        return redirect("/")

    conn = get_db()
    try:
        conn.execute("""
            INSERT INTO users (username, password, role, blocked)
            VALUES (?, ?, ?, 0)
        """, (
            request.form["username"].strip(),
            request.form["password"].strip(),
            request.form.get("role", "user")
        ))
        conn.commit()
    except sqlite3.IntegrityError:
        pass
    finally:
        conn.close()

    return redirect(url_for("dashboard_admin"))

@app.route("/admin/update_user/<int:user_id>", methods=["POST"])
def admin_update_user(user_id):
    if session.get("role") != "admin":
        return redirect("/")

    conn = get_db()
    if request.form["password"]:
        conn.execute("""
            UPDATE users
            SET username=?, password=?, role=?
            WHERE id=?
        """, (
            request.form["username"],
            request.form["password"],
            request.form["role"],
            user_id
        ))
    else:
        conn.execute("""
            UPDATE users
            SET username=?, role=?
            WHERE id=?
        """, (
            request.form["username"],
            request.form["role"],
            user_id
        ))

    conn.commit()
    conn.close()

    if session.get("user_id") == user_id:
        session["user"] = request.form["username"]
        session["role"] = request.form["role"]

    return redirect(url_for("dashboard_admin"))

@app.route("/admin/toggle_block/<int:user_id>")
def admin_toggle_block(user_id):
    if session.get("role") != "admin":
        return redirect("/")

    conn = get_db()
    conn.execute("""
        UPDATE users
        SET blocked = CASE blocked WHEN 1 THEN 0 ELSE 1 END
        WHERE id=?
    """, (user_id,))
    conn.commit()
    conn.close()

    return redirect(url_for("dashboard_admin"))

@app.route("/admin/delete_user/<int:user_id>")
def admin_delete_user(user_id):
    if session.get("role") != "admin":
        return redirect("/")

    conn = get_db()

    admins = conn.execute(
        "SELECT COUNT(*) FROM users WHERE role='admin'"
    ).fetchone()[0]

    role = conn.execute(
        "SELECT role FROM users WHERE id=?", (user_id,)
    ).fetchone()

    if role and role["role"] == "admin" and admins <= 1:
        conn.close()
        return redirect(url_for("dashboard_admin"))

    conn.execute("DELETE FROM users WHERE id=?", (user_id,))
    conn.commit()
    conn.close()

    return redirect(url_for("dashboard_admin"))

# ======================================================
# USER MANUAL UPLOAD
# ======================================================
@app.route("/user/upload", methods=["POST"])
def user_upload():
    if session.get("role") != "user":
        return redirect("/")

    conn = get_db()

    # NEW FIELDS
    vehicle_category = request.form.get("categories", "")
    vehicles_involved = request.form.get("vehicles", "")
    total_vehicles = request.form.get("total_vehicles", 0)

    conn.execute("""
        INSERT INTO accidents (
            user,
            submitted_by,
            municipality,
            barangay,
            date,
            time_of_day_hour,
            day_night,
            weather_conditions,
            road_conditions,
            light_conditions,
            type_of_road,
            type_of_accident,
            driver_age_group,
            num_casualties,
            vehicle_category,
            vehicles_involved,
            total_vehicles
        ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
    """, (
        session["user"],
        session["user"],
        session["user"],
        request.form.get("barangay"),
        request.form.get("date"),
        request.form.get("time_of_day_hour"),
        request.form.get("day_night"),
        request.form.get("weather_conditions"),
        request.form.get("road_conditions"),
        request.form.get("light_conditions"),
        request.form.get("type_of_road"),
        request.form.get("type_of_accident"),
        request.form.get("driver_age_group"),
        request.form.get("num_casualties", 0),
        vehicle_category,
        vehicles_involved,
        total_vehicles
    ))

    conn.commit()
    conn.close()

    return redirect(url_for(
        "dashboard_user",
        open_section="upload",
        msg="Upload successful ✅"
    ))

from flask import send_file
import csv
import sqlite3
import os

@app.route("/admin/export/csv")
def admin_export_csv():

    # Security: only admin can export
    if session.get("role") != "admin":
        return redirect("/")

    conn = sqlite3.connect("database.db")
    c = conn.cursor()

    c.execute("""
        SELECT 
            municipality,
            barangay,
            date,
            day_night,
            time_of_day_hour,
            weather_conditions,
            road_conditions,
            light_conditions,
            type_of_road,
            type_of_accident,
            driver_age_group,
            num_casualties
        FROM accidents
    """)

    rows = c.fetchall()

    conn.close()

    # File path
    filename = "accident_data.csv"

    # Write CSV
    with open(filename, "w", newline="", encoding="utf-8") as file:
        writer = csv.writer(file)

        # Header
        writer.writerow([
            "Municipality",
            "Barangay",
            "Date",
            "Day/Night",
            "Hour",
            "Weather",
            "Road Condition",
            "Light Condition",
            "Road Type",
            "Accident Type",
            "Driver Age Group",
            "Casualties"
        ])

        # Data
        writer.writerows(rows)

    return send_file(
        filename,
        as_attachment=True,
        download_name="accident_dataset.csv"
    )


# ======================================================
# RUN
# ======================================================
if __name__ == "__main__":
    app.run(debug=True)
