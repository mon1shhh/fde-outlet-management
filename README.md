# OutletOps — BDM & Outlet Visit Management System

## Project Overview

OutletOps is a field operations and business intelligence
application designed for an iPhone distribution business
operating across Tamil Nadu.

The application helps Business Development Managers plan
outlet visits, review business performance, capture location
evidence, record discussions and complete visits.

A separate management interface provides visibility into
outlet billing, territory performance, BDM activity and
visit quality.

## Technology Stack

- Python 3.10+
- Flask and Jinja2
- HTML5, CSS3 and Vanilla JavaScript
- Bootstrap 5
- Pandas
- SQLite
- Chart.js
- Leaflet.js and OpenStreetMap
- Browser Geolocation API

## Dataset Overview

| Dataset | Records |
|---|---:|
| outlets.csv | 820 |
| billing-monthly.csv | 2,142 |
| visit-log.csv | 5,904 |
| bdms.csv | 12 |

The original datasets are preserved without modification.

Billing records cover February to July 2026.
Historical visit records cover May to July 2026.

## Features

### BDM Workspace

- BDM profile selection
- Territory-specific dashboard
- Outlet directory with search, filters and sorting
- Individual outlet profiles
- Six-month billing charts
- Visit planning
- GPS-enabled check-in and checkout
- Five-item outlet-specific checklist
- Discussion notes and follow-up actions
- SQLite visit persistence
- Visit history

### Management Dashboard

- Executive overview
- Billing trend analytics
- Active and non-billing outlet analysis
- Territory billing performance
- Top-performing and declining outlets
- BDM performance and visit coverage
- Outlet intelligence with search and filtering
- Map-based territory overview
- Application visit records and discussion evidence

## Architecture

Browser
  |
HTML, CSS, Bootstrap and JavaScript
  |
Flask and Jinja2
  |
Pandas for original CSV data
SQLite for new application records

## Installation and Setup

Place the four original assessment datasets inside
the data/ folder:

- outlets.csv
- billing-monthly.csv
- visit-log.csv
- bdms.csv

Create and activate a virtual environment:

```bash
python3 -m venv venv
source venv/bin/activate
```

Install dependencies:

```bash
pip install -r requirements.txt
```

Start the application:

```bash
python app.py
```

Open:

http://127.0.0.1:5001

The SQLite database is initialized automatically.

Management dashboard:

http://127.0.0.1:5001/management

## Business Rules

### Outlet Assignment

The outlet dataset does not contain an explicit BDM
assignment column. Assignments are inferred by normalizing
outlet towns and matching them with BDM territories.

Historical cross-territory visits are retained.

### Billing Status

An outlet is active if its latest available monthly
billing value is positive.

Explicit zero billing and missing billing records are
displayed separately.

A missing billing record is not automatically treated
as confirmed zero billing.

### Declining Billing

Decline is calculated by comparing the latest two
available billing months where both outlet records exist.

### Visit Coverage

Coverage measures unique outlets visited during the
stated historical period as a proportion of eligible
outlets.

### Completed Visit

A new visit is completed when check-in, all five
checklist responses, discussion notes and checkout
have been recorded.

Required follow-up actions must also be documented.

### Location Evidence

The Haversine formula calculates distance between the
captured browser coordinates and the outlet coordinates.

The initial prototype uses a 100-metre proximity radius
and a 100-metre maximum accuracy threshold.

Both are configurable assumptions, not company-approved
verification standards.

GPS evidence is classified using distance, reported
accuracy and possible ambiguity from nearby outlets.

GPS alone does not establish physical shop identity.

## Assumptions and Limitations

- BDM and management access are assessment-mode
  profile selectors, not production authentication.
- Territory assignments are inferred from town names.
- Historical records have no confirmed completion
  status, checkout timestamp or checklist evidence.
- The dataset does not contain outstanding payment amounts.
- Missing billing records do not establish confirmed
  inactivity.
- 108 outlets do not have mapped coordinates.
- 40 outlets share identical coordinates.
- Browser location readings may be inaccurate,
  unavailable or manipulated.
- The application does not claim conclusive GPS
  verification of an outlet visit.
- Frontend CDN dependencies and map tiles require
  an internet connection.
- SQLite is suitable for the assessment prototype.
- Checklist responses are saved at checkout rather
  than automatically saved as drafts.
- The supplied billing data is historical, not live.

## Testing

Run the automated tests:

```bash
python test_app.py
```

The test suite uses a temporary SQLite database and covers:

- Dataset integration
- BDM selection and territory restrictions
- Application routes
- Visit scheduling and duplicate prevention
- GPS-unavailable check-in
- Checklist validation
- Checkout and record persistence

All 18 automated checks passed during local development.
Rerun the tests after making changes.

## Data Privacy

The original assessment CSV files contain business
and personal contact information.

They are excluded from the source-code repository
unless explicit permission is obtained to share them.

The evaluator can place the original supplied files
inside the data/ folder.

## Future Improvements

- Production authentication and role-based authorization.
- Company-approved location verification rules.
- Outlet-specific confirmation methods where appropriate.
- Production database and audit controls.
- Integration with live billing and payment systems.

## Submission

The project supports local execution using:

python app.py

Public deployment is not required for local demonstration.
