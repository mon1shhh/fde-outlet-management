from location_utils import evaluate_location
from datetime import timezone
from flask import flash
from datetime import date, datetime
from zoneinfo import ZoneInfo
from db import init_db, get_db
from flask import Flask, jsonify, render_template, request, redirect, url_for, session
import os
import secrets
import pandas as pd
from pathlib import Path

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY") or secrets.token_hex(2)
DATA = Path(__file__).parent / "data"

outlets = pd.read_csv(DATA / "outlets.csv")
billing = pd.read_csv(DATA / "billing-monthly.csv")
visits = pd.read_csv(DATA / "visit-log.csv")
bdms = pd.read_csv(DATA / "bdms.csv")

aliases = {
    "madras": "chennai",
    "cbe": "coimbatore",
    "mdu": "madurai",
    "tiruppur": "tirupur",
    "nellai": "tirunelveli",
    "tanjore": "thanjavur",
    "tiruchirappalli": "trichy"
}

outlets["territory_key"] = outlets["Town"].str.strip().str.lower().replace(aliases)
bdms["territory_key"] = bdms["Territory"].str.strip().str.lower()

outlets = outlets.merge(
    bdms[["BDM Code", "Name", "Territory", "territory_key"]],
    on="territory_key",
    how="left",
    validate="many_to_one"
)

latest_month = billing["Month"].max()

latest_billing = billing[
    billing["Month"] == latest_month
][["Outlet Code", "Value"]]

outlets = outlets.merge(
    latest_billing.rename(columns={"Value": "Latest Billing"}),
    on="Outlet Code",
    how="left",
    validate="one_to_one"
)
@app.route("/", methods=["GET", "POST"])
def home():

    bdm_list = bdms[
        ["BDM Code", "Name", "Territory"]
    ].to_dict("records")

    if request.method == "POST":

        bdm_code = request.form.get("bdm_code")

        if bdm_code not in bdms["BDM Code"].values:
            return render_template(
                "select_bdm.html",
                bdms=bdm_list,
                error="Please select a valid BDM."
            ), 400

        session["bdm_code"] = bdm_code

        return redirect(url_for("dashboard"))

    return render_template(
        "select_bdm.html",
        bdms=bdm_list
    )

@app.route("/dashboard")
def dashboard():

    bdm_code = session.get("bdm_code")
    selected_bdm = bdms[bdms["BDM Code"] == bdm_code]

    if selected_bdm.empty:
        return redirect(url_for("home"))

    bdm = selected_bdm.iloc[0]

    # Get assigned outlets
    assigned = outlets[outlets["BDM Code"] == bdm_code]

    # Get historical visits made by this BDM
    history = visits[visits["BDM Code"] == bdm_code].copy()

    # Calculate unique assigned outlets visited
    visited_outlets = history[
        history["Outlet Code"].isin(assigned["Outlet Code"])
    ]["Outlet Code"].nunique()

    coverage = round(
        visited_outlets / len(assigned) * 100, 1
    ) if len(assigned) else 0

    # Convert visit dates into a consistent format
    history["Parsed Date"] = pd.to_datetime(
        history["Visit Date"],
        format="mixed",
        dayfirst=True,
        errors="coerce"
    )

    # Use outlet names from the master dataset
    outlet_names = outlets.set_index("Outlet Code")["Outlet Name"]

    history["Display Outlet"] = history["Outlet Code"].map(
        outlet_names
    ).fillna(history["Outlet Code"])

    # Get the five most recent historical visits
    recent = history.sort_values(
        ["Parsed Date", "Check In"],
        ascending=False
    ).head(5)

    recent = recent.fillna("Not recorded").to_dict("records")

    stats = {
        "assigned": len(assigned),
        "active": int((assigned["Latest Billing"] > 0).sum()),
        "zero": int((assigned["Latest Billing"] == 0).sum()),
        "missing": int(assigned["Latest Billing"].isna().sum()),
        "visits": len(history),
        "coverage": coverage
    }


    # Today's visit statistics
    today = datetime.now(
        ZoneInfo("Asia/Kolkata")
    ).date().isoformat()

    conn = get_db()

    daily_counts = conn.execute("""
        SELECT status, COUNT(*) AS total
        FROM visits
        WHERE bdm_code = ?
        AND planned_date = ?
        GROUP BY status
    """, (bdm_code, today)).fetchall()

    counts = {
        row["status"]: row["total"]
        for row in daily_counts
    }

    stats["today_planned"] = (
        counts.get("planned", 0) +
        counts.get("in_progress", 0) +
        counts.get("completed", 0)
    )

    stats["today_completed"] = counts.get("completed", 0)

    stats["today_pending"] = (
        counts.get("planned", 0) +
        counts.get("in_progress", 0)
    )

    active_visit = conn.execute("""
        SELECT visit_id
        FROM visits
        WHERE bdm_code = ?
        AND status = 'in_progress'
        LIMIT 1
    """, (bdm_code,)).fetchone()

    stats["active_visit_id"] = (
        active_visit["visit_id"] if active_visit else None
    )

    conn.close()

    return render_template(
        "dashboard.html",
        visit_records=application_visit_records(bdm_code=bdm_code, limit=5),
        bdm=bdm,
        stats=stats,
        recent=recent,
        latest_month=latest_month
    )

@app.route("/data-check")
def data_check():
    return jsonify({
        "total_outlets": len(outlets),
        "total_bdms": len(bdms),
        "billing_records": len(billing),
        "historical_visits": len(visits),
        "latest_billing_month": latest_month,
        "active_outlets": int((outlets["Latest Billing"] > 0).sum()),
        "zero_billing_outlets": int((outlets["Latest Billing"] == 0).sum()),
        "missing_billing_records": int(outlets["Latest Billing"].isna().sum()),
        "unassigned_outlets": int(outlets["BDM Code"].isna().sum())
    })
@app.route("/outlets")
def outlet_directory():

    bdm_code = session.get("bdm_code")
    selected_bdm = bdms[bdms["BDM Code"] == bdm_code]

    if selected_bdm.empty:
        return redirect(url_for("home"))

    bdm = selected_bdm.iloc[0]

    # Only retrieve outlets assigned to the selected BDM
    data = outlets[outlets["BDM Code"] == bdm_code].copy()

    # Handle missing outlet names
    data["Outlet Name"] = data["Outlet Name"].fillna("Unnamed outlet")

    # Classify latest-month billing
    data["Billing Status"] = "No billing record"

    data.loc[
        data["Latest Billing"] > 0, "Billing Status"
    ] = "Active"

    data.loc[
        data["Latest Billing"] == 0, "Billing Status"
    ] = "Zero billing"

    # Find the most recent historical visit for each outlet
    history = visits.copy()

    history["Parsed Date"] = pd.to_datetime(
        history["Visit Date"],
        format="mixed",
        dayfirst=True,
        errors="coerce"
    )

    last_visits = latest_visit_dates()

    data["Last Visit"] = data["Outlet Code"].map(last_visits)

    # Read search and filter parameters
    search = request.args.get("search", "").strip()
    status = request.args.get("status", "all")
    sort = request.args.get("sort", "name")

    # Search by name or unique outlet code
    if search:
        data = data[
            data["Outlet Name"].str.contains(
                search, case=False, regex=False
            ) |
            data["Outlet Code"].str.contains(
                search, case=False, regex=False
            )
        ]

    # Filter by billing status
    if status in ["Active", "Zero billing", "No billing record"]:
        data = data[data["Billing Status"] == status]

    # Sort outlet results
    if sort == "billing-high":
        data = data.sort_values(
            "Latest Billing", ascending=False, na_position="last"
        )

    elif sort == "billing-low":
        data = data.sort_values(
            "Latest Billing", ascending=True, na_position="last"
        )

    elif sort == "last-visit":
        data = data.sort_values(
            "Last Visit", ascending=False, na_position="last"
        )

    else:
        data = data.sort_values("Outlet Name")

    # Format data for display
    data["Billing Display"] = data["Latest Billing"].apply(
        lambda value: f"{value:,.0f}"
        if pd.notna(value) else "Not recorded"
    )

    data["Last Visit Display"] = (
        data["Last Visit"].dt.strftime("%d %b %Y")
        .fillna("Not recorded")
    )

    return render_template(
        "outlets.html",
        bdm=bdm,
        outlets=data.to_dict("records"),
        result_count=len(data),
        search=search,
        status=status,
        sort=sort,
        latest_month=latest_month
    )
@app.route("/outlets/<outlet_code>")
def outlet_details(outlet_code):
    
    bdm_code = session.get("bdm_code")
    selected_bdm = bdms[bdms["BDM Code"] == bdm_code]

    if selected_bdm.empty:
        return redirect(url_for("home"))

    bdm = selected_bdm.iloc[0]

    # Ensure the outlet belongs to the selected BDM
    selected = outlets[
        (outlets["Outlet Code"] == outlet_code) &
        (outlets["BDM Code"] == bdm_code)
    ]

    if selected.empty:
        return "Outlet not found in your assigned territory.", 404

    outlet = selected.iloc[0]

    # Prepare display values for missing information
    profile = outlet.fillna("Not recorded").to_dict()

    # Get all six billing months
    months = sorted(billing["Month"].dropna().unique())[-6:]

    monthly = billing[
        billing["Outlet Code"] == outlet_code
    ].set_index("Month").reindex(months)

    # Missing records remain null, not zero
    values = [
        int(value) if pd.notna(value) else None
        for value in monthly["Value"]
    ]

    billing_history = []

    for month, row in monthly.iterrows():

        billing_history.append({
            "month": month,
            "units": int(row["Units"])
            if pd.notna(row["Units"]) else "Not recorded",
            "value": f"{row['Value']:,.0f}"
            if pd.notna(row["Value"]) else "Not recorded"
        })

    # Identify latest billing status
    latest = outlet["Latest Billing"]

    if pd.isna(latest):
        billing_status = "No billing record"
        latest_display = "Not recorded"

    elif latest > 0:
        billing_status = "Active"
        latest_display = f"{latest:,.0f}"

    else:
        billing_status = "Zero billing"
        latest_display = "0"

    # Compare the latest two months if both exist
    trend = "Insufficient billing data"

    if len(values) >= 2 and values[-1] is not None and values[-2] is not None:

        if values[-1] > values[-2]:
            trend = "Increasing"

        elif values[-1] < values[-2]:
            trend = "Declining"

        else:
            trend = "Stable"

    # Get historical outlet visits
    history = visits[
        visits["Outlet Code"] == outlet_code
    ].copy()

    history["Parsed Date"] = pd.to_datetime(
        history["Visit Date"],
        format="mixed",
        dayfirst=True,
        errors="coerce"
    )

    history = history.sort_values(
        ["Parsed Date", "Check In"],
        ascending=False
    )

    history["Visit Date"] = (
        history["Parsed Date"]
        .dt.strftime("%d %b %Y")
        .fillna("Not recorded")
    )

    latest_date = latest_visit_dates().get(outlet_code)

    last_visit = (
        latest_date.strftime("%d %b %Y")
        if pd.notna(latest_date) else "Not recorded"
    )

    history = history[
        ["Visit Date", "BDM Name", "Check In",
         "Duration (mins)", "Purpose", "Remarks"]
    ].fillna("Not recorded").to_dict("records")

    return render_template(
        "outlet_details.html",
        visit_records=application_visit_records(bdm_code=bdm_code, outlet_code=outlet_code),
        bdm=bdm,
        outlet=profile,
        months=months,
        values=values,
        billing_history=billing_history,
        billing_status=billing_status,
        latest_display=latest_display,
        trend=trend,
        history=history,
        last_visit=last_visit
    )
@app.route("/visits", methods=["GET", "POST"])
def visit_planner():

    bdm_code = session.get("bdm_code")
    selected_bdm = bdms[bdms["BDM Code"] == bdm_code]

    if selected_bdm.empty:
        return redirect(url_for("home"))

    bdm = selected_bdm.iloc[0]

    today = datetime.now(
        ZoneInfo("Asia/Kolkata")
    ).date()

    # Only allow planning for assigned outlets
    assigned = outlets[
        outlets["BDM Code"] == bdm_code
    ].copy()

    assigned["Outlet Name"] = assigned[
        "Outlet Name"
    ].fillna("Unnamed outlet")

    assigned = assigned.sort_values("Outlet Name")

    if request.method == "POST":

        outlet_code = request.form.get("outlet_code")
        planned_date = request.form.get("planned_date", "")

        # Validate the outlet assignment
        if outlet_code not in assigned["Outlet Code"].values:

            flash("Please select an assigned outlet.", "danger")
            return redirect(url_for("visit_planner"))

        # Validate the planned date
        try:
            planned = date.fromisoformat(planned_date)

            if planned < today:
                raise ValueError

        except ValueError:

            flash("Select today or a future date.", "danger")
            return redirect(url_for("visit_planner"))

        conn = get_db()

        try:

            # Prevent duplicate open visits for the same day
            conn.execute("BEGIN IMMEDIATE")

            existing = conn.execute("""
                SELECT visit_id
                FROM visits
                WHERE bdm_code = ?
                AND outlet_code = ?
                AND planned_date = ?
                AND status IN ('planned', 'in_progress')
            """, (
                bdm_code,
                outlet_code,
                planned.isoformat()
            )).fetchone()

            if existing:

                conn.rollback()
                flash("An open visit is already planned for that outlet and date.", "warning")

            else:

                conn.execute("""
                    INSERT INTO visits (
                        bdm_code,
                        outlet_code,
                        planned_date,
                        status
                    )
                    VALUES (?, ?, ?, 'planned')
                """, (
                    bdm_code,
                    outlet_code,
                    planned.isoformat()
                ))

                conn.commit()

                flash("Visit scheduled successfully.", "success")

        finally:
            conn.close()

        return redirect(url_for("visit_planner"))

    # Retrieve existing application visits
    conn = get_db()

    plans = conn.execute("""
        SELECT
            visits.*,
            outlets.outlet_name
        FROM visits
        JOIN outlets
        ON visits.outlet_code = outlets.outlet_code
        WHERE visits.bdm_code = ?
        ORDER BY visits.planned_date ASC, visits.visit_id DESC
    """, (bdm_code,)).fetchall()

    conn.close()

    today_plans = sum(
        row["planned_date"] == today.isoformat()
        and row["status"] != "cancelled"
        for row in plans
    )

    pending_plans = sum(
        row["status"] == "planned"
        for row in plans
    )

    completed_plans = sum(
        row["status"] == "completed"
        for row in plans
    )

    return render_template(
        "visit_planner.html",
        bdm=bdm,
        assigned=assigned.to_dict("records"),
        plans=plans,
        today=today.isoformat(),
        today_plans=today_plans,
        pending_plans=pending_plans,
        completed_plans=completed_plans,
        selected_outlet=request.args.get("outlet_code", "")
    )

@app.route("/visits/<int:visit_id>/check-in", methods=["POST"])
def check_in(visit_id):

    bdm_code = session.get("bdm_code")

    if bdm_code not in bdms["BDM Code"].values:
        return jsonify(error="Select a BDM profile first."), 401

    payload = request.get_json(silent=True)

    if not isinstance(payload, dict):
        payload = {}

    conn = get_db()

    try:

        conn.execute("BEGIN IMMEDIATE")

        visit = conn.execute("""
            SELECT * FROM visits
            WHERE visit_id = ? AND bdm_code = ?
        """, (visit_id, bdm_code)).fetchone()

        if visit is None:
            return jsonify(error="Visit not found."), 404

        if visit["status"] != "planned":
            return jsonify(error="This visit cannot be started."), 409

        today = datetime.now(
            ZoneInfo("Asia/Kolkata")
        ).date().isoformat()

        if visit["planned_date"] and visit["planned_date"] > today:
            return jsonify(error="This visit is scheduled for a future date."), 400

        active_visit = conn.execute("""
            SELECT visit_id FROM visits
            WHERE bdm_code = ? AND status = 'in_progress'
        """, (bdm_code,)).fetchone()

        if active_visit:
            return jsonify(error="Complete your current visit first."), 409

        selected_outlet = outlets[
            (outlets["Outlet Code"] == visit["outlet_code"]) &
            (outlets["BDM Code"] == bdm_code)
        ]

        if selected_outlet.empty:
            return jsonify(error="Outlet is not assigned to you."), 403

        outlet = selected_outlet.iloc[0]

        location = evaluate_location(
            payload,
            outlet,
            outlets
        )

        checkin_time = datetime.now(
            timezone.utc
        ).isoformat(timespec="seconds")

        conn.execute("""
            UPDATE visits
            SET status = 'in_progress',
                checkin_at = ?,
                checkin_lat = ?,
                checkin_lon = ?,
                checkin_accuracy = ?,
                checkin_distance = ?,
                checkin_location_status = ?
            WHERE visit_id = ? AND bdm_code = ?
        """, (
            checkin_time,
            location["latitude"],
            location["longitude"],
            location["accuracy"],
            location["distance"],
            location["status"],
            visit_id,
            bdm_code
        ))

        conn.commit()

        return jsonify({
            "success": True,
            "visit_id": visit_id,
            "location_status": location["status"],
            "distance": location["distance"],
            "accuracy": location["accuracy"]
        })

    finally:
        conn.close()



def visit_questions(outlet):

    stock_questions = {
        "Premium Reseller":
            "Review iPhone availability and premium product requirements.",

        "Mobile Specialist":
            "Review fast-moving models and stock requirements.",

        "General Trade":
            "Discuss suitable iPhone stock and upcoming requirements.",

        "Multi-Yard":
            "Review stock availability and requirements across branches."
    }

    stock_question = stock_questions.get(
        outlet["Type"],
        "Review stock and product requirements."
    )

    return [
        "Review previous billing and sales performance.",
        "Identify business challenges and opportunities.",
        stock_question,
        "Discuss payment follow-up and applicable credit terms.",
        "Discuss next order and agree on follow-up actions."
    ]


@app.route("/visits/<int:visit_id>")
def visit_workspace(visit_id):

    bdm_code = session.get("bdm_code")
    selected_bdm = bdms[bdms["BDM Code"] == bdm_code]

    if selected_bdm.empty:
        return redirect(url_for("home"))

    conn = get_db()

    visit = conn.execute("""
        SELECT * FROM visits
        WHERE visit_id = ? AND bdm_code = ?
    """, (visit_id, bdm_code)).fetchone()

    conn.close()

    if visit is None:
        return "Visit not found.", 404

    if visit["status"] != "in_progress":
        return redirect(url_for("visit_planner"))

    selected_outlet = outlets[
        (outlets["Outlet Code"] == visit["outlet_code"]) &
        (outlets["BDM Code"] == bdm_code)
    ]

    if selected_outlet.empty:
        return "Outlet is not assigned to you.", 403

    outlet = selected_outlet.iloc[0]

    checkin_local = datetime.fromisoformat(
        visit["checkin_at"]
    ).astimezone(
        ZoneInfo("Asia/Kolkata")
    ).strftime("%d %b %Y, %I:%M %p")

    return render_template(
        "visit.html",
        bdm=selected_bdm.iloc[0],
        visit=visit,
        outlet=outlet.fillna("Not recorded"),
        questions=visit_questions(outlet),
        checkin_local=checkin_local
    )


@app.route("/visits/<int:visit_id>/checkout", methods=["POST"])
def check_out(visit_id):

    bdm_code = session.get("bdm_code")

    if bdm_code not in bdms["BDM Code"].values:
        return jsonify(error="Select a BDM profile first."), 401

    payload = request.get_json(silent=True)

    if not isinstance(payload, dict):
        return jsonify(error="Invalid visit data."), 400

    responses = payload.get("responses")
    notes = payload.get("notes", "")
    action = payload.get("follow_up_action", "")
    due_date = payload.get("due_date", "")

    allowed_responses = [
        "Discussed",
        "Follow-up required",
        "Not discussed",
        "Not applicable"
    ]

    if (
        not isinstance(responses, list)
        or len(responses) != 5
        or any(value not in allowed_responses for value in responses)
    ):
        return jsonify(error="Answer all five checklist items."), 400

    if not isinstance(notes, str) or not notes.strip():
        return jsonify(error="Enter your discussion notes."), 400

    if not isinstance(action, str):
        return jsonify(error="Invalid follow-up action."), 400

    if "Follow-up required" in responses and not action.strip():
        return jsonify(error="Record the required follow-up action."), 400

    if due_date:

        try:

            planned_due = date.fromisoformat(due_date)

            today = datetime.now(
                ZoneInfo("Asia/Kolkata")
            ).date()

            if planned_due < today or not action.strip():
                raise ValueError

        except (ValueError, TypeError):
            return jsonify(error="Enter a valid follow-up due date."), 400

    conn = get_db()

    try:

        conn.execute("BEGIN IMMEDIATE")

        visit = conn.execute("""
            SELECT * FROM visits
            WHERE visit_id = ? AND bdm_code = ?
        """, (visit_id, bdm_code)).fetchone()

        if visit is None:
            return jsonify(error="Visit not found."), 404

        if visit["status"] != "in_progress":
            return jsonify(error="This visit is not active."), 409

        selected = outlets[
            (outlets["Outlet Code"] == visit["outlet_code"]) &
            (outlets["BDM Code"] == bdm_code)
        ]

        if selected.empty:
            return jsonify(error="Outlet is not assigned to you."), 403

        outlet = selected.iloc[0]

        gps = payload.get("location", {})

        if not isinstance(gps, dict):
            gps = {}

        location = evaluate_location(
            gps,
            outlet,
            outlets
        )

        checkin_time = datetime.fromisoformat(
            visit["checkin_at"]
        )

        checkout_time = datetime.now(timezone.utc)

        if checkout_time < checkin_time:
            return jsonify(error="Server timestamp inconsistency."), 409

        duration = round(
            (checkout_time - checkin_time).total_seconds() / 60,
            2
        )

        questions = visit_questions(outlet)

        for question, response in zip(questions, responses):

            conn.execute("""
                INSERT INTO checklist_responses (
                    visit_id, question, response
                )
                VALUES (?, ?, ?)
            """, (visit_id, question, response))

        if action.strip():

            conn.execute("""
                INSERT INTO follow_up_actions (
                    visit_id, action, due_date
                )
                VALUES (?, ?, ?)
            """, (
                visit_id,
                action.strip(),
                due_date or None
            ))

        conn.execute("""
            UPDATE visits
            SET status = 'completed',
                checkout_at = ?,
                checkout_lat = ?,
                checkout_lon = ?,
                checkout_accuracy = ?,
                checkout_distance = ?,
                checkout_location_status = ?,
                duration_minutes = ?,
                notes = ?
            WHERE visit_id = ? AND bdm_code = ?
        """, (
            checkout_time.isoformat(timespec="seconds"),
            location["latitude"],
            location["longitude"],
            location["accuracy"],
            location["distance"],
            location["status"],
            duration,
            notes.strip(),
            visit_id,
            bdm_code
        ))

        conn.commit()

        return jsonify({
            "success": True,
            "duration_minutes": duration,
            "location_status": location["status"]
        })

    finally:
        conn.close()



@app.route("/visit-history")
def visit_history():

    bdm_code = session.get("bdm_code")
    selected_bdm = bdms[bdms["BDM Code"] == bdm_code]

    if selected_bdm.empty:
        return redirect(url_for("home"))

    bdm = selected_bdm.iloc[0]

    def display_time(value):

        if not value:
            return "Not recorded"

        return datetime.fromisoformat(value).astimezone(
            ZoneInfo("Asia/Kolkata")
        ).strftime("%d %b %Y, %I:%M %p")

    conn = get_db()

    rows = conn.execute("""
        SELECT visits.*, outlets.outlet_name
        FROM visits
        JOIN outlets
        ON visits.outlet_code = outlets.outlet_code
        WHERE visits.bdm_code = ?
        ORDER BY COALESCE(
            visits.checkin_at,
            visits.planned_date,
            visits.created_at
        ) DESC
    """, (bdm_code,)).fetchall()

    new_visits = []

    for row in rows:

        record = dict(row)

        record["checkin_display"] = display_time(row["checkin_at"])
        record["checkout_display"] = display_time(row["checkout_at"])

        record["checklist"] = conn.execute("""
            SELECT question, response
            FROM checklist_responses
            WHERE visit_id = ?
        """, (row["visit_id"],)).fetchall()

        record["actions"] = conn.execute("""
            SELECT action, due_date, status
            FROM follow_up_actions
            WHERE visit_id = ?
        """, (row["visit_id"],)).fetchall()

        new_visits.append(record)

    conn.close()

    # Original historical records
    history = visits[visits["BDM Code"] == bdm_code].copy()

    history["Parsed Date"] = pd.to_datetime(
        history["Visit Date"],
        format="mixed",
        dayfirst=True,
        errors="coerce"
    )

    history = history.sort_values(
        ["Parsed Date", "Check In"],
        ascending=False
    )

    history["Visit Date"] = (
        history["Parsed Date"].dt.strftime("%d %b %Y")
    )

    outlet_names = outlets.set_index("Outlet Code")["Outlet Name"]

    history["Display Outlet"] = history["Outlet Code"].map(
        outlet_names
    ).fillna(history["Outlet Code"])

    history = history[
        ["Display Outlet", "BDM Name", "Visit Date",
         "Check In", "Duration (mins)", "Purpose", "Remarks"]
    ].fillna("Not recorded").to_dict("records")

    return render_template(
        "visit_history.html",
        bdm=bdm,
        new_visits=new_visits,
        history=history
    )



@app.route("/management")
def management_dashboard():

    data = outlets.copy()

    data["Outlet Name"] = data["Outlet Name"].fillna("Unnamed outlet")

    # Application visit records
    conn = get_db()

    app_visits = conn.execute("""
        SELECT bdm_code, outlet_code, status, checkin_at
        FROM visits
    """).fetchall()

    conn.close()

    # Monthly historical billing
    monthly = billing.groupby("Month")["Value"].sum().sort_index()

    months = monthly.index.tolist()

    monthly_values = [int(value) for value in monthly.values]

    # Latest historical visit month
    historical = visits.copy()

    historical["Period"] = pd.to_datetime(
        historical["Visit Date"],
        format="mixed",
        dayfirst=True,
        errors="coerce"
    ).dt.to_period("M")

    visit_period = historical["Period"].max()

    recent_history = historical[
        historical["Period"] == visit_period
    ]

    coverage = round(
        recent_history["Outlet Code"].nunique() / len(data) * 100,
        1
    )

    # Latest billing distribution
    active = int((data["Latest Billing"] > 0).sum())
    zero = int((data["Latest Billing"] == 0).sum())
    missing = int(data["Latest Billing"].isna().sum())

    new_completed = sum(
        row["status"] == "completed"
        for row in app_visits
    )

    new_pending = sum(
        row["status"] in ("planned", "in_progress")
        for row in app_visits
    )

    new_started = sum(
        row["checkin_at"] is not None
        for row in app_visits
    )

    stats = {
        "outlets": len(data),
        "bdms": len(bdms),
        "active": active,
        "zero": zero,
        "missing": missing,
        "non_billing": zero + missing,
        "recorded_visits": len(visits) + new_started,
        "completed": new_completed,
        "pending": new_pending,
        "coverage": coverage
    }

    # Compare the previous and latest billing months
    previous_month = months[-2]

    previous = billing[
        billing["Month"] == previous_month
    ].set_index("Outlet Code")["Value"]

    data["Previous Billing"] = data["Outlet Code"].map(previous)

    data["Change"] = (
        data["Latest Billing"] - data["Previous Billing"]
    )

    # Territory billing performance
    territory = data.groupby(
        "Territory"
    )["Latest Billing"].sum(min_count=1).sort_values(ascending=False)

    # Top-performing outlets
    top_outlets = data[
        data["Latest Billing"] > 0
    ].sort_values(
        "Latest Billing", ascending=False
    ).head(5).to_dict("records")

    # Declining outlets with both months recorded
    declining = data[
        data["Change"] < 0
    ].sort_values(
        "Change"
    ).head(5).to_dict("records")

    # BDM performance
    performance = []

    for _, bdm in bdms.iterrows():

        code = bdm["BDM Code"]

        assigned = data[data["BDM Code"] == code]

        old_visits = historical[
            historical["BDM Code"] == code
        ]

        bdm_new = [
            row for row in app_visits
            if row["bdm_code"] == code
        ]

        recently_visited = recent_history[
            (recent_history["BDM Code"] == code) &
            (recent_history["Outlet Code"].isin(
                assigned["Outlet Code"]
            ))
        ]["Outlet Code"].nunique()

        attention = (
            (~assigned["Latest Billing"].gt(0)) |
            (assigned["Change"] < 0)
        ).sum()

        performance.append({
            "name": bdm["Name"],
            "territory": bdm["Territory"],
            "assigned": len(assigned),
            "recorded": len(old_visits) + sum(
                row["checkin_at"] is not None
                for row in bdm_new
            ),
            "completed": sum(
                row["status"] == "completed"
                for row in bdm_new
            ),
            "recent_outlets": recently_visited,
            "coverage": round(
                recently_visited / len(assigned) * 100, 1
            ) if len(assigned) else 0,
            "attention": int(attention)
        })

    return render_template(
        "management_dashboard.html",
        visit_records=application_visit_records(),
        stats=stats,
        months=months,
        monthly_values=monthly_values,
        territory_labels=territory.index.tolist(),
        territory_values=[
            int(value) if pd.notna(value) else None
            for value in territory.values
        ],
        top_outlets=top_outlets,
        declining=declining,
        performance=performance,
        latest_month=latest_month,
        previous_month=previous_month,
        visit_period=str(visit_period)
    )



@app.route("/management/outlets")
def outlet_intelligence():

    data = outlets.copy()

    data["Outlet Name"] = data["Outlet Name"].fillna("Unnamed outlet")

    # Compare the latest two billing months
    months = sorted(billing["Month"].dropna().unique())

    previous_month = months[-2]

    previous = billing[
        billing["Month"] == previous_month
    ].set_index("Outlet Code")["Value"]

    data["Previous Billing"] = data["Outlet Code"].map(previous)

    data["Change"] = (
        data["Latest Billing"] - data["Previous Billing"]
    )

    data["Billing Trend"] = "Insufficient data"

    data.loc[data["Change"] < 0, "Billing Trend"] = "Declining"
    data.loc[data["Change"] > 0, "Billing Trend"] = "Increasing"
    data.loc[data["Change"] == 0, "Billing Trend"] = "Stable"

    # Determine billing status
    data["Billing Status"] = "No billing record"

    data.loc[
        data["Latest Billing"] > 0, "Billing Status"
    ] = "Active"

    data.loc[
        data["Latest Billing"] == 0, "Billing Status"
    ] = "Zero billing"

    # Attention rule
    data["Attention"] = (
        (~data["Latest Billing"].gt(0)) |
        (data["Change"] < 0)
    )

    # Historical visit dates
    history = visits[["Outlet Code", "Visit Date"]].copy()

    history["Last Date"] = pd.to_datetime(
        history["Visit Date"],
        format="mixed",
        dayfirst=True,
        errors="coerce"
    )

    # Include new check-ins saved in SQLite
    conn = get_db()

    new_history = pd.read_sql_query("""
        SELECT outlet_code AS "Outlet Code",
               checkin_at AS "Check In"
        FROM visits
        WHERE checkin_at IS NOT NULL
    """, conn)

    conn.close()

    new_history["Last Date"] = pd.to_datetime(
        new_history["Check In"],
        errors="coerce",
        utc=True
    ).dt.tz_convert("Asia/Kolkata").dt.tz_localize(None)

    combined_history = pd.concat([
        history[["Outlet Code", "Last Date"]],
        new_history[["Outlet Code", "Last Date"]]
    ], ignore_index=True)

    last_visits = combined_history.groupby(
        "Outlet Code"
    )["Last Date"].max()

    data["Last Visit"] = data["Outlet Code"].map(last_visits)

    # Read filters
    search = request.args.get("search", "").strip()
    territory = request.args.get("territory", "all")
    status = request.args.get("status", "all")
    sort = request.args.get("sort", "name")

    territory_options = sorted(
        data["Territory"].dropna().unique().tolist()
    )

    if search:

        data = data[
            data["Outlet Name"].str.contains(search, case=False, regex=False)
            |
            data["Outlet Code"].str.contains(search, case=False, regex=False)
        ]

    if territory != "all":
        data = data[data["Territory"] == territory]

    if status == "attention":
        data = data[data["Attention"]]

    elif status == "declining":
        data = data[data["Billing Trend"] == "Declining"]

    elif status in ["Active", "Zero billing", "No billing record"]:
        data = data[data["Billing Status"] == status]

    # Sorting
    if sort == "billing":

        data = data.sort_values(
            "Latest Billing",
            ascending=False,
            na_position="last"
        )

    elif sort == "last-visit":

        data = data.sort_values(
            "Last Visit",
            ascending=False,
            na_position="last"
        )

    elif sort == "decline":

        data = data.sort_values("Change", na_position="last")

    else:

        data = data.sort_values("Outlet Name")

    # Prepare formatted table values
    data["Billing Display"] = data["Latest Billing"].apply(
        lambda value: f"{value:,.0f}"
        if pd.notna(value) else "Not recorded"
    )

    data["Last Visit Display"] = (
        data["Last Visit"].dt.strftime("%d %b %Y")
        .fillna("Not recorded")
    )

    # Only use actual valid geographical coordinates
    mapped = data[
        data["Latitude"].between(-90, 90) &
        data["Longitude"].between(-180, 180)
    ]

    map_points = []

    for _, row in mapped.iterrows():

        map_points.append({
            "name": row["Outlet Name"],
            "code": row["Outlet Code"],
            "territory": row["Territory"],
            "status": row["Billing Status"],
            "lat": float(row["Latitude"]),
            "lon": float(row["Longitude"])
        })

    return render_template(
        "outlet_intelligence.html",
        outlets=data.to_dict("records"),
        territory_options=territory_options,
        search=search,
        territory=territory,
        status=status,
        sort=sort,
        result_count=len(data),
        map_points=map_points,
        latest_month=latest_month
    )



def application_visit_records(bdm_code=None, outlet_code=None, limit=None):

    conn = get_db()

    query = """
        SELECT v.*,
               o.outlet_name,
               b.name AS bdm_name
        FROM visits v
        JOIN outlets o ON v.outlet_code = o.outlet_code
        JOIN bdms b ON v.bdm_code = b.bdm_code
        WHERE v.checkin_at IS NOT NULL
    """

    parameters = []

    if bdm_code is not None:
        query += " AND v.bdm_code = ?"
        parameters.append(bdm_code)

    if outlet_code is not None:
        query += " AND v.outlet_code = ?"
        parameters.append(outlet_code)

    query += " ORDER BY v.checkin_at DESC"

    if limit is not None:
        query += " LIMIT ?"
        parameters.append(limit)

    records = []

    for row in conn.execute(query, parameters).fetchall():

        record = dict(row)

        for field in ["checkin_at", "checkout_at"]:

            value = record[field]

            record[field + "_display"] = (
                datetime.fromisoformat(value)
                .astimezone(ZoneInfo("Asia/Kolkata"))
                .strftime("%d %b %Y, %I:%M %p")
                if value else "Not recorded"
            )

        record["checklist"] = conn.execute("""
            SELECT question, response
            FROM checklist_responses
            WHERE visit_id = ?
        """, (row["visit_id"],)).fetchall()

        record["actions"] = conn.execute("""
            SELECT action, due_date
            FROM follow_up_actions
            WHERE visit_id = ?
        """, (row["visit_id"],)).fetchall()

        records.append(record)

    conn.close()

    return records


def latest_visit_dates():

    historical = visits[["Outlet Code", "Visit Date"]].copy()

    historical["recorded_at"] = pd.to_datetime(
        historical["Visit Date"],
        format="mixed",
        dayfirst=True,
        errors="coerce"
    )

    conn = get_db()

    current = pd.read_sql_query("""
        SELECT outlet_code AS "Outlet Code",
               checkin_at
        FROM visits
        WHERE checkin_at IS NOT NULL
    """, conn)

    conn.close()

    current["recorded_at"] = pd.to_datetime(
        current["checkin_at"],
        utc=True,
        errors="coerce"
    ).dt.tz_convert("Asia/Kolkata").dt.tz_localize(None)

    combined = pd.concat([
        historical[["Outlet Code", "recorded_at"]],
        current[["Outlet Code", "recorded_at"]]
    ])

    return combined.groupby("Outlet Code")["recorded_at"].max()


init_db(outlets, bdms)

if __name__ == "__main__":
    app.run(debug=True, port=5001)