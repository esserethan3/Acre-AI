"""The integration layer between Acre AI (land, surface and water intelligence) and Renovo (Texas Mineral Desk:
minerals, title and county clerk records).

Both products stay independently operable. Nothing here is imported by either product's existing code unless the
integration is switched on (flags.enabled()): with every flag off, the portal mounts no integration route and no
call is made to a Renovo API. The layer reads each side through an adapter (sources/), keeps every finding with its
source, date and basis (provenance), and joins records only through an explicit identity crosswalk (identity),
which never merges an uncertain match on its own.

docs/integration/ holds the audit, the architecture, the plan and the progress of this work.
"""
