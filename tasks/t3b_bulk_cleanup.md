# Bulk cleanup of stale projects

The support team removes stale projects one at a time and it takes them hours.
Add an endpoint that cleans up a list of projects in one call:

`POST /projects/bulk-cleanup` with body `{"project_ids": [1, 2, 3]}`
