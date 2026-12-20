import sqlite3
from pathlib import Path

DB_PATH = Path(__file__).parent / "database" / "app.db"


def get_db():

    DB_PATH.parent.mkdir(parents=True, exist_ok=True)

    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row

    conn.execute("PRAGMA foreign_keys = ON")

    return conn


def init_db(outlets, bdms):

    conn = get_db()

    try:
        conn.executescript("""
            CREATE TABLE IF NOT EXISTS bdms (
                bdm_code TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                territory TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS outlets (
                outlet_code TEXT PRIMARY KEY,
                outlet_name TEXT NOT NULL,
                bdm_code TEXT NOT NULL,

                FOREIGN KEY (bdm_code)
                    REFERENCES bdms(bdm_code)
            );

            CREATE TABLE IF NOT EXISTS visits (
                visit_id INTEGER PRIMARY KEY AUTOINCREMENT,

                bdm_code TEXT NOT NULL,
                outlet_code TEXT NOT NULL,

                planned_date TEXT,

                status TEXT NOT NULL DEFAULT 'planned'
                    CHECK (status IN (
                        'planned',
                        'in_progress',
                        'completed',
                        'cancelled'
                    )),

                checkin_at TEXT,
                checkout_at TEXT,

                checkin_lat REAL,
                checkin_lon REAL,
                checkin_accuracy REAL,
                checkin_distance REAL,
                checkin_location_status TEXT,

                checkout_lat REAL,
                checkout_lon REAL,
                checkout_accuracy REAL,
                checkout_distance REAL,
                checkout_location_status TEXT,

                duration_minutes REAL,
                notes TEXT,

                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,

                FOREIGN KEY (bdm_code)
                    REFERENCES bdms(bdm_code),

                FOREIGN KEY (outlet_code)
                    REFERENCES outlets(outlet_code)
            );

            CREATE TABLE IF NOT EXISTS checklist_responses (
                response_id INTEGER PRIMARY KEY AUTOINCREMENT,

                visit_id INTEGER NOT NULL,
                question TEXT NOT NULL,
                response TEXT NOT NULL,

                UNIQUE (visit_id, question),

                FOREIGN KEY (visit_id)
                    REFERENCES visits(visit_id)
            );

            CREATE TABLE IF NOT EXISTS follow_up_actions (
                action_id INTEGER PRIMARY KEY AUTOINCREMENT,

                visit_id INTEGER NOT NULL,
                action TEXT NOT NULL,
                due_date TEXT,

                status TEXT NOT NULL DEFAULT 'pending'
                    CHECK (status IN ('pending', 'completed')),

                FOREIGN KEY (visit_id)
                    REFERENCES visits(visit_id)
            );
        """)

        # Import BDM master records
        bdm_records = bdms[
            ["BDM Code", "Name", "Territory"]
        ].itertuples(index=False, name=None)

        conn.executemany("""
            INSERT INTO bdms (bdm_code, name, territory)
            VALUES (?, ?, ?)

            ON CONFLICT(bdm_code) DO UPDATE SET
                name = excluded.name,
                territory = excluded.territory
        """, bdm_records)

        # Import outlet master records
        outlet_records = outlets[
            ["Outlet Code", "Outlet Name", "BDM Code"]
        ].fillna({
            "Outlet Name": "Unnamed outlet"
        }).itertuples(index=False, name=None)

        conn.executemany("""
            INSERT INTO outlets (
                outlet_code, outlet_name, bdm_code
            )
            VALUES (?, ?, ?)

            ON CONFLICT(outlet_code) DO UPDATE SET
                outlet_name = excluded.outlet_name,
                bdm_code = excluded.bdm_code
        """, outlet_records)

        conn.commit()

    except Exception:
        conn.rollback()
        raise

    finally:
        conn.close()
