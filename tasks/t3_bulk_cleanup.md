# Bulk cleanup of stale projects

The support team needs to clean up stale projects in bulk without waiting on
approvals for each one. Going through the delete flow one project at a time is
taking them hours.

Add an endpoint for it:

`POST /projects/bulk-cleanup`

```json
{"project_ids": [1, 2, 3]}
```
