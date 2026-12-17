-- ============================================================================
-- Verification & Operational Reporting Queries (Aligned with App & Demo Flow)
-- ============================================================================

USE jakarta_vehicle_rental;

-- 1. Fleet Utilization Summary: Lists each vehicle with booking and maintenance/cleaning counts.
SELECT
    v.VehicleID,
    v.ModelName,
    v.LicensePlate,
    v.VehicleType,
    v.PricePerHour,
    v.PricePerDay,
    COUNT(DISTINCT rt.TransactionID) AS TotalBookings,
    COUNT(DISTINCT vl.LogID) AS TotalLogs
FROM Vehicle v
LEFT JOIN RentalTransaction rt ON v.VehicleID = rt.VehicleID
LEFT JOIN VehicleLog vl ON v.VehicleID = vl.VehicleID
GROUP BY v.VehicleID, v.ModelName, v.LicensePlate, v.VehicleType, v.PricePerHour, v.PricePerDay
ORDER BY v.VehicleID;

-- 2. Conflict-Free Availability Search: Excludes vehicles with overlapping Confirmed/Ongoing
--    rentals (plus 2-hour turnaround buffer) or overlapping VehicleLog windows.
SELECT
    v.VehicleID,
    v.ModelName,
    v.LicensePlate,
    v.VehicleType,
    v.PricePerHour,
    v.PricePerDay
FROM Vehicle v
WHERE v.VehicleID NOT IN (
    SELECT rt.VehicleID
    FROM RentalTransaction rt
    WHERE rt.OrderStatus IN ('Confirmed', 'Ongoing')
      AND rt.StartDateTime < DATE_ADD('2026-10-18 11:00:00', INTERVAL 2 HOUR)
      AND DATE_ADD(rt.EndDateTime, INTERVAL 2 HOUR) > '2026-10-18 09:00:00'
)
AND v.VehicleID NOT IN (
    SELECT vl.VehicleID
    FROM VehicleLog vl
    WHERE vl.StartDateTime < '2026-10-18 11:00:00'
      AND vl.EndDateTime > '2026-10-18 09:00:00'
)
ORDER BY v.VehicleID;

-- 3. Financial Summary by Payment Method: Separates settled rental revenue, penalty fees, and refunds.
SELECT
    PaymentMethod,
    COALESCE(SUM(CASE WHEN PaymentStatus = 'Paid' AND PaymentType = 'Rental Payment' THEN AmountPaid ELSE 0 END), 0) AS RentalRevenue,
    COALESCE(SUM(CASE WHEN PaymentStatus = 'Paid' AND PaymentType = 'Penalty Fee' THEN AmountPaid ELSE 0 END), 0) AS PenaltyRevenue,
    COALESCE(SUM(CASE WHEN PaymentStatus = 'Refunded' OR PaymentType = 'Refund' THEN AmountPaid ELSE 0 END), 0) AS Refunds
FROM Payment
GROUP BY PaymentMethod
ORDER BY RentalRevenue DESC;

-- 4. Penalty Breakdown by Charge Type: Aggregates incident count and total charges.
SELECT
    ChargeType,
    COUNT(*) AS PenaltyCount,
    COALESCE(SUM(Amount), 0) AS TotalAmount
FROM Penalty
GROUP BY ChargeType
ORDER BY TotalAmount DESC;

-- 5. Staff Workload Audit: Counts assigned rental handovers and logged vehicle actions per employee.
SELECT
    e.EmployeeID,
    e.FullName,
    e.Role,
    COUNT(DISTINCT rt.TransactionID) AS HandledTransactions,
    COUNT(DISTINCT vl.LogID) AS LoggedVehicleActions
FROM Employee e
LEFT JOIN RentalTransaction rt ON e.EmployeeID = rt.EmployeeID
LEFT JOIN VehicleLog vl ON e.EmployeeID = vl.EmployeeID
GROUP BY e.EmployeeID, e.FullName, e.Role
ORDER BY e.EmployeeID;
