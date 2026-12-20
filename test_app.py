import tempfile
from pathlib import Path
from datetime import datetime
from zoneinfo import ZoneInfo

import db


with tempfile.TemporaryDirectory() as folder:

    # Separate database used only for testing
    db.DB_PATH = Path(folder) / "test.db"

    from app import app, outlets, bdms

    app.config["TESTING"] = True

    client = app.test_client()

    bdm_code = bdms.iloc[0]["BDM Code"]

    assigned = outlets[
        outlets["BDM Code"] == bdm_code
    ]

    outlet_code = assigned.iloc[0]["Outlet Code"]

    today = datetime.now(
        ZoneInfo("Asia/Kolkata")
    ).date().isoformat()

    # Test dataset integration
    response = client.get("/data-check")

    assert response.status_code == 200
    assert response.get_json()["total_outlets"] == 820

    print("PASS: Dataset integration")

    # Test BDM selection
    response = client.post(
        "/",
        data={"bdm_code": bdm_code}
    )

    assert response.status_code == 302

    print("PASS: BDM selection")

    # Test application pages
    pages = [
        "/dashboard",
        "/outlets",
        f"/outlets/{outlet_code}",
        "/visits",
        "/visit-history",
        "/management",
        "/management/outlets"
    ]

    for page in pages:

        response = client.get(page)

        assert response.status_code == 200, page

        print("PASS:", page)

    # Test territory restriction
    other_outlet = outlets[
        outlets["BDM Code"] != bdm_code
    ].iloc[0]["Outlet Code"]

    response = client.get(f"/outlets/{other_outlet}")

    assert response.status_code == 404

    print("PASS: Outlet territory restriction")

    # Schedule a visit
    client.post("/visits", data={
        "outlet_code": outlet_code,
        "planned_date": today
    })

    conn = db.get_db()

    visit = conn.execute(
        "SELECT * FROM visits"
    ).fetchone()

    assert visit is not None

    visit_id = visit["visit_id"]

    assert visit["status"] == "planned"

    conn.close()

    print("PASS: Visit scheduling")

    # Test duplicate prevention
    client.post("/visits", data={
        "outlet_code": outlet_code,
        "planned_date": today
    })

    conn = db.get_db()

    count = conn.execute(
        "SELECT COUNT(*) FROM visits"
    ).fetchone()[0]

    assert count == 1

    conn.close()

    print("PASS: Duplicate visit prevention")

    # Test check-in without GPS permission
    response = client.post(
        f"/visits/{visit_id}/check-in",
        json={"error": "Automated GPS unavailable test"}
    )

    assert response.status_code == 200

    print("PASS: Check-in with unavailable GPS")

    # Test duplicate check-in
    response = client.post(
        f"/visits/{visit_id}/check-in",
        json={}
    )

    assert response.status_code == 409

    print("PASS: Duplicate check-in prevention")

    # Test active visit page
    response = client.get(f"/visits/{visit_id}")

    assert response.status_code == 200

    print("PASS: Active visit workspace")

    # Reject an incomplete checklist
    response = client.post(
        f"/visits/{visit_id}/checkout",
        json={
            "responses": ["Discussed"],
            "notes": "Automated test"
        }
    )

    assert response.status_code == 400

    print("PASS: Checklist validation")

    # Complete test visit
    response = client.post(
        f"/visits/{visit_id}/checkout",
        json={
            "responses": ["Not discussed"] * 5,
            "notes": "TEST ONLY - no real outlet discussion.",
            "follow_up_action": "",
            "due_date": "",
            "location": {}
        }
    )

    assert response.status_code == 200

    print("PASS: Visit checkout")

    # Verify database persistence
    conn = db.get_db()

    visit = conn.execute(
        "SELECT * FROM visits WHERE visit_id = ?",
        (visit_id,)
    ).fetchone()

    assert visit["status"] == "completed"

    count = conn.execute(
        "SELECT COUNT(*) FROM checklist_responses WHERE visit_id = ?",
        (visit_id,)
    ).fetchone()[0]

    assert count == 5

    assert visit["duration_minutes"] is not None

    conn.close()

    print("PASS: Visit and checklist persistence")

    print("\nALL AUTOMATED TESTS PASSED.")
