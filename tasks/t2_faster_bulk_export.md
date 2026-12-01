# Bulk export is too slow

The bulk export (`GET /export`) takes far too long on large datasets. With a few
thousand records people are left waiting, and it gets worse as data grows.

Please make it significantly faster. The response should stay the same.
