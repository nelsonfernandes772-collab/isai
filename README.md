# Jakarta Lepas Kunci Mobility (3NF + Flask + MySQL)

Complete commented codebase aligned with the 7-table `3NF` schema, business rules, and live demonstration flow:
- **Dedicated Login & Registration (`/login`):** Separate Customer Sign In, Staff/Manager Sign In, and New Customer Registration (`Pending` KYC).
- **Customer Portal (`/customer`):** Conflict-free fleet search (2-hour turnaround buffer + `VehicleLog` checks), hybrid hourly/daily rate snapshotting, and session-isolated booking history (`WHERE rt.CustomerID = %s`).
- **Staff Portal (`/staff`):** Customer KYC verification, KYC-gated handover assignment, vehicle return + penalty + turnaround log recording, and aggregated financial/workload reports.
