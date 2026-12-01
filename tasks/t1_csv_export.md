# Add CSV export

Some users want to open exports in a spreadsheet. Add CSV as an export format next to JSON.

Both export endpoints take a `format` query parameter:

- `GET /projects/{project_id}/export?format=csv`
- `GET /export?format=csv`

JSON stays the default, and `format=json` returns the same thing.

CSV details:

- Content type `text/csv`.
- Header row: `project_id,project_name,owner,record_id,title,body`
- One row per record. A project with no records gets a single row with
  `record_id`, `title` and `body` left empty.
