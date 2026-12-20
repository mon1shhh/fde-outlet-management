# AI Usage Disclosure

## AI Tool Used

ChatGPT was used as a technical mentor and development
assistant throughout the project.

## Contributions

AI assistance was used for:

- Interpreting the business requirements.
- Analysing the four supplied CSV datasets.
- Identifying missing values and inconsistent town names.
- Designing the application architecture.
- Generating Flask routes, SQL queries and HTML templates.
- Developing responsive CSS and JavaScript functionality.
- Implementing GPS distance and accuracy evaluation.
- Designing outlet-specific checklists.
- Creating automated backend tests.
- Debugging implementation errors.
- Preparing project documentation.

## Development Process

The application was developed incrementally.

Each stage was implemented locally and checked before
progressing to the next stage.

The developer ran the application, inspected browser
output, reported errors and executed automated tests.

## Example of Incorrect AI Output

The initial outlet directory and outlet profile logic
calculated the latest visit date using only historical
CSV records.

This was incomplete because visits created through the
application were stored separately in SQLite.

As a result, a newly recorded visit would not necessarily
appear as the latest visit on those pages.

During integration review, this limitation was identified.

The implementation was corrected by introducing a shared
latest_visit_dates function that combines historical visit
dates with newly recorded SQLite check-in timestamps.

The correction preserves the original data while ensuring
that new application activity is considered.

The test suite can be rerun to check for regressions.
The corrected last-visit behavior should also be verified
by recording a test visit and inspecting the outlet profile.

## Validation and Responsibility

AI-generated code was not assumed to be automatically
correct.

Errors were identified through local execution, browser
inspection, database verification and automated tests.

All historical business metrics are derived from the
original assessment datasets rather than fabricated data.

Test application visits are development records and
must not be represented as real business discussions.

The developer is responsible for understanding,
validating and explaining the submitted implementation.
