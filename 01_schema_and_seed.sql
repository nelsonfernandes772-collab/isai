-- ============================================================================
-- Jakarta Self-Drive (Lepas Kunci) Vehicle Rental Database Schema & Seed Data
-- Normalized to Third Normal Form (3NF) across 7 core tables.
-- ============================================================================

DROP DATABASE IF EXISTS jakarta_vehicle_rental;
CREATE DATABASE jakarta_vehicle_rental;
USE jakarta_vehicle_rental;

-- 1. Customer: Stores renter identity, credentials, and KYC verification status.
--    SIM A and KTP/NIK are UNIQUE to prevent duplicate customer accounts.
CREATE TABLE Customer (
    CustomerID VARCHAR(20) PRIMARY KEY,
    FullName VARCHAR(120) NOT NULL,
    Email VARCHAR(150) NOT NULL UNIQUE,
    PhoneNumber VARCHAR(30) NOT NULL,
    Password VARCHAR(255) NOT NULL,
    DriverLicenseNumber VARCHAR(30) NOT NULL UNIQUE,
    NationalIDNumber VARCHAR(30) NOT NULL UNIQUE,
    VerificationStatus VARCHAR(20) NOT NULL DEFAULT 'Pending'
        CHECK (VerificationStatus IN ('Pending', 'Verified', 'Flagged'))
);

-- 2. Employee: Staff and managers who verify KYC, handle handovers, and log fleet care.
CREATE TABLE Employee (
    EmployeeID VARCHAR(20) PRIMARY KEY,
    FullName VARCHAR(120) NOT NULL,
    Role VARCHAR(30) NOT NULL
        CHECK (Role IN ('Employee', 'Manager')),
    Email VARCHAR(150) NOT NULL UNIQUE
);

-- 3. Vehicle: Master fleet catalog. Catalog prices are snapshotted per transaction.
CREATE TABLE Vehicle (
    VehicleID VARCHAR(20) PRIMARY KEY,
    ModelName VARCHAR(120) NOT NULL,
    LicensePlate VARCHAR(25) NOT NULL UNIQUE,
    VehicleType VARCHAR(30) NOT NULL
        CHECK (VehicleType IN ('MPV', 'SUV', 'City Car', 'Electric')),
    PricePerHour DECIMAL(12, 2) NOT NULL CHECK (PricePerHour > 0),
    PricePerDay DECIMAL(12, 2) NOT NULL CHECK (PricePerDay > 0)
);

-- 4. RentalTransaction: Core booking & trip lifecycle record.
--    - EmployeeID is nullable until staff confirms/hands over the vehicle.
--    - HourlyRateApplied & DailyRateApplied preserve historical rates at booking time.
CREATE TABLE RentalTransaction (
    TransactionID VARCHAR(25) PRIMARY KEY,
    EmployeeID VARCHAR(20) NULL,
    CustomerID VARCHAR(20) NOT NULL,
    VehicleID VARCHAR(20) NOT NULL,
    StartDateTime DATETIME NOT NULL,
    EndDateTime DATETIME NOT NULL,
    ActualReturnDateTime DATETIME NULL,
    HourlyRateApplied DECIMAL(12, 2) NOT NULL CHECK (HourlyRateApplied > 0),
    DailyRateApplied DECIMAL(12, 2) NOT NULL CHECK (DailyRateApplied > 0),
    BaseAmount DECIMAL(12, 2) NOT NULL CHECK (BaseAmount >= 0),
    OrderStatus VARCHAR(30) NOT NULL DEFAULT 'Pending Payment'
        CHECK (OrderStatus IN ('Pending Payment', 'Confirmed', 'Ongoing', 'Completed', 'Cancelled')),
    CHECK (EndDateTime > StartDateTime),
    FOREIGN KEY (EmployeeID) REFERENCES Employee(EmployeeID),
    FOREIGN KEY (CustomerID) REFERENCES Customer(CustomerID),
    FOREIGN KEY (VehicleID) REFERENCES Vehicle(VehicleID)
);

-- 5. Payment: Audit trail of rental payments, penalty settlements, and refunds.
--    Supports multiple payment events per transaction (1:N with RentalTransaction).
CREATE TABLE Payment (
    PaymentID VARCHAR(25) PRIMARY KEY,
    TransactionID VARCHAR(25) NOT NULL,
    PaymentDateTime DATETIME NOT NULL,
    AmountPaid DECIMAL(12, 2) NOT NULL CHECK (AmountPaid >= 0),
    PaymentMethod VARCHAR(30) NOT NULL
        CHECK (PaymentMethod IN ('QRIS', 'Credit Card', 'Virtual Account', 'GoPay', 'Cash')),
    PaymentType VARCHAR(30) NOT NULL
        CHECK (PaymentType IN ('Rental Payment', 'Penalty Fee', 'Refund')),
    PaymentStatus VARCHAR(20) NOT NULL DEFAULT 'Pending'
        CHECK (PaymentStatus IN ('Pending', 'Paid', 'Refunded', 'Failed')),
    FOREIGN KEY (TransactionID) REFERENCES RentalTransaction(TransactionID)
);

-- 6. Penalty: Itemized post-return charges (late overtime, fuel shortage, damage, cleaning).
CREATE TABLE Penalty (
    ChargeID VARCHAR(25) PRIMARY KEY,
    TransactionID VARCHAR(25) NOT NULL,
    ChargeType VARCHAR(40) NOT NULL
        CHECK (ChargeType IN ('Late Return Overtime', 'Fuel Shortage', 'Damage', 'Cleaning')),
    Amount DECIMAL(12, 2) NOT NULL CHECK (Amount > 0),
    RecordedAt DATETIME NOT NULL,
    Notes VARCHAR(255) NOT NULL,
    FOREIGN KEY (TransactionID) REFERENCES RentalTransaction(TransactionID)
);

-- 7. VehicleLog: Blocks vehicle availability during 2-hour turnaround cleaning or maintenance.
CREATE TABLE VehicleLog (
    LogID VARCHAR(25) PRIMARY KEY,
    VehicleID VARCHAR(20) NOT NULL,
    EmployeeID VARCHAR(20) NOT NULL,
    StartDateTime DATETIME NOT NULL,
    EndDateTime DATETIME NOT NULL,
    ActionType VARCHAR(40) NOT NULL
        CHECK (ActionType IN ('Turnaround Cleaning', 'Maintenance')),
    Description VARCHAR(255) NOT NULL,
    CHECK (EndDateTime > StartDateTime),
    FOREIGN KEY (VehicleID) REFERENCES Vehicle(VehicleID),
    FOREIGN KEY (EmployeeID) REFERENCES Employee(EmployeeID)
);

-- ============================================================================
-- Seed Dataset (Ready for Live Demonstration)
-- ============================================================================

-- Seed customers (CUST-0001..0004 Verified; CUST-0005 Pending for KYC demo; password: demo123)
INSERT INTO Customer (CustomerID, FullName, Email, PhoneNumber, Password, DriverLicenseNumber, NationalIDNumber, VerificationStatus) VALUES
('CUST-0001', 'Bagas Pratama Wijaya', 'bagas.wijaya@gmail.com', '+6281288419201', '$2b$12$K9xL2mQp8vR4tY7wZ1nB0u', '940831710412', '3174041508940003', 'Verified'),
('CUST-0002', 'Nadia Putri Maharani', 'nadia.maharani@outlook.co.id', '+6285719043382', '$2b$12$P3qW8eR5tY2uI9oP4aS7dF', '961131740829', '3171075211960001', 'Verified'),
('CUST-0003', 'Reza Kurniawan Santoso', 'reza.ksantoso@yahoo.com', '+6281399204510', '$2b$12$M7nB4vC1xZ8lK5jH2gF9dS', '910332750194', '3275031003910008', 'Verified'),
('CUST-0004', 'Clara Jessica Tanuwijaya', 'clarajessica.t@gmail.com', '+6287855120944', '$2b$12$Q1wE2rT3yU4iO5pA6sD7fG', '980531730655', '3173064505980002', 'Verified'),
('CUST-0005', 'Dimas Aditya Nugroho', 'dimas.nugroho99@gmail.com', '+6282144708819', '$2b$12$Z9xC8vB7nM6aS5dF4gH3jK', '990936710301', '3671092109990005', 'Pending');

-- Seed staff and manager accounts
INSERT INTO Employee (EmployeeID, FullName, Role, Email) VALUES
('EMP-0001', 'Raka Mahendra Putra', 'Manager', 'raka.mahendra@jakartarent.id'),
('EMP-0002', 'Sinta Dewi Lestari', 'Employee', 'sinta.lestari@jakartarent.id'),
('EMP-0003', 'Fajar Ramadhan', 'Employee', 'fajar.ramadhan@jakartarent.id');

-- Seed Jakarta fleet catalog across MPV, SUV, City Car, and Electric segments
INSERT INTO Vehicle (VehicleID, ModelName, LicensePlate, VehicleType, PricePerHour, PricePerDay) VALUES
('VEH-0001', 'Toyota Avanza 1.5 G CVT', 'B 1842 KZR', 'MPV', 65000.00, 380000.00),
('VEH-0002', 'Honda HR-V SE', 'B 2491 PXY', 'SUV', 95000.00, 550000.00),
('VEH-0003', 'Toyota Innova Zenix V Hybrid', 'B 1075 TGH', 'MPV', 130000.00, 750000.00),
('VEH-0004', 'Honda Brio RS CVT', 'B 2934 MNS', 'City Car', 50000.00, 300000.00),
('VEH-0005', 'Mitsubishi Xpander Cross', 'B 1628 WDQ', 'MPV', 80000.00, 460000.00),
('VEH-0006', 'Hyundai Ioniq 5 Prime', 'B 1109 EVB', 'Electric', 160000.00, 950000.00);

-- Seed transactions covering Completed, Cancelled, Ongoing, Confirmed, and Pending Payment
INSERT INTO RentalTransaction (TransactionID, EmployeeID, CustomerID, VehicleID, StartDateTime, EndDateTime, ActualReturnDateTime, HourlyRateApplied, DailyRateApplied, BaseAmount, OrderStatus) VALUES
('TRX-2026-0001', 'EMP-0002', 'CUST-0001', 'VEH-0001', '2026-10-10 08:00:00', '2026-10-10 13:00:00', '2026-10-10 14:05:00', 65000.00, 380000.00, 325000.00, 'Completed'),
('TRX-2026-0002', 'EMP-0002', 'CUST-0002', 'VEH-0003', '2026-10-11 09:00:00', '2026-10-13 13:00:00', '2026-10-13 13:10:00', 130000.00, 750000.00, 2020000.00, 'Completed'),
('TRX-2026-0003', 'EMP-0002', 'CUST-0003', 'VEH-0002', '2026-10-12 07:00:00', '2026-10-12 21:00:00', '2026-10-12 20:50:00', 95000.00, 550000.00, 550000.00, 'Completed'),
('TRX-2026-0004', 'EMP-0003', 'CUST-0001', 'VEH-0006', '2026-10-13 08:00:00', '2026-10-14 08:00:00', '2026-10-14 07:55:00', 160000.00, 950000.00, 950000.00, 'Completed'),
('TRX-2026-0005', 'EMP-0002', 'CUST-0004', 'VEH-0004', '2026-10-15 09:00:00', '2026-10-15 15:00:00', NULL, 50000.00, 300000.00, 300000.00, 'Cancelled'),
('TRX-2026-0006', 'EMP-0003', 'CUST-0002', 'VEH-0005', '2026-10-16 08:00:00', '2026-10-17 08:00:00', NULL, 80000.00, 460000.00, 460000.00, 'Ongoing'),
('TRX-2026-0007', 'EMP-0002', 'CUST-0001', 'VEH-0004', '2026-10-18 10:00:00', '2026-10-19 10:00:00', NULL, 50000.00, 300000.00, 300000.00, 'Confirmed'),
('TRX-2026-0008', NULL, 'CUST-0005', 'VEH-0001', '2026-10-20 08:00:00', '2026-10-20 14:00:00', NULL, 65000.00, 380000.00, 380000.00, 'Pending Payment');

-- Seed payment records (rental payments, penalty settlements, and refund audit)
INSERT INTO Payment (PaymentID, TransactionID, PaymentDateTime, AmountPaid, PaymentMethod, PaymentType, PaymentStatus) VALUES
('PAY-2026-0001', 'TRX-2026-0001', '2026-10-08 19:22:10', 325000.00, 'QRIS', 'Rental Payment', 'Paid'),
('PAY-2026-0002', 'TRX-2026-0001', '2026-10-10 14:20:05', 240000.00, 'QRIS', 'Penalty Fee', 'Paid'),
('PAY-2026-0003', 'TRX-2026-0002', '2026-10-09 14:15:40', 2020000.00, 'Credit Card', 'Rental Payment', 'Paid'),
('PAY-2026-0004', 'TRX-2026-0002', '2026-10-13 13:25:12', 60000.00, 'Virtual Account', 'Penalty Fee', 'Paid'),
('PAY-2026-0005', 'TRX-2026-0003', '2026-10-10 11:05:19', 550000.00, 'GoPay', 'Rental Payment', 'Paid'),
('PAY-2026-0006', 'TRX-2026-0003', '2026-10-12 21:05:44', 120000.00, 'QRIS', 'Penalty Fee', 'Paid'),
('PAY-2026-0007', 'TRX-2026-0004', '2026-10-11 20:10:00', 950000.00, 'Virtual Account', 'Rental Payment', 'Paid'),
('PAY-2026-0008', 'TRX-2026-0005', '2026-10-12 10:15:00', 300000.00, 'QRIS', 'Rental Payment', 'Paid'),
('PAY-2026-0009', 'TRX-2026-0005', '2026-10-13 18:30:00', 300000.00, 'QRIS', 'Refund', 'Refunded'),
('PAY-2026-0010', 'TRX-2026-0006', '2026-10-14 15:45:00', 460000.00, 'Credit Card', 'Rental Payment', 'Paid'),
('PAY-2026-0011', 'TRX-2026-0007', '2026-10-15 16:40:00', 300000.00, 'Virtual Account', 'Rental Payment', 'Paid'),
('PAY-2026-0012', 'TRX-2026-0008', '2026-10-16 09:12:30', 380000.00, 'QRIS', 'Rental Payment', 'Pending');

-- Seed itemized post-return penalties
INSERT INTO Penalty (ChargeID, TransactionID, ChargeType, Amount, RecordedAt, Notes) VALUES
('CHG-2026-0001', 'TRX-2026-0001', 'Late Return Overtime', 195000.00, '2026-10-10 14:10:00', 'Returned 65 mins past EndDateTime (exceeded 15-min grace period; grace forfeited and billed 2 hrs at 1.5x Rp 65,000).'),
('CHG-2026-0002', 'TRX-2026-0001', 'Fuel Shortage', 45000.00, '2026-10-10 14:10:00', 'Returned at 5/8 fuel bars vs 6/8 at handover (missing 3 liters Pertamax @ Rp 15,000/L).'),
('CHG-2026-0003', 'TRX-2026-0002', 'Fuel Shortage', 60000.00, '2026-10-13 13:15:00', 'Returned at 5/8 fuel bars vs 6/8 at handover (missing 4 liters Pertamax @ Rp 15,000/L).'),
('CHG-2026-0004', 'TRX-2026-0003', 'Fuel Shortage', 120000.00, '2026-10-12 20:55:00', 'Returned at 4/8 fuel bars vs 6/8 at handover (missing 8 liters Pertamax @ Rp 15,000/L).');

-- Seed 2-hour turnaround cleaning buffers and scheduled vehicle maintenance
INSERT INTO VehicleLog (LogID, VehicleID, EmployeeID, StartDateTime, EndDateTime, ActionType, Description) VALUES
('LOG-2026-0001', 'VEH-0001', 'EMP-0003', '2026-10-10 14:05:00', '2026-10-10 16:05:00', 'Turnaround Cleaning', 'Shifted 2-hr buffer due to 65-min late return on TRX-2026-0001; interior sanitization & wash completed.'),
('LOG-2026-0002', 'VEH-0003', 'EMP-0003', '2026-10-13 13:10:00', '2026-10-13 15:10:00', 'Turnaround Cleaning', 'Standard 2-hour post-trip wash, cabin vacuum, and hybrid system check.'),
('LOG-2026-0003', 'VEH-0002', 'EMP-0003', '2026-10-12 21:00:00', '2026-10-12 23:00:00', 'Turnaround Cleaning', 'Standard 2-hour turnaround cleaning and fuel top-up to 6/8 bars.'),
('LOG-2026-0004', 'VEH-0006', 'EMP-0003', '2026-10-14 08:00:00', '2026-10-14 10:00:00', 'Turnaround Cleaning', 'Post-rental EV high-voltage battery health check, cabin vacuum, and exterior wash.'),
('LOG-2026-0005', 'VEH-0004', 'EMP-0002', '2026-10-19 10:00:00', '2026-10-19 12:00:00', 'Turnaround Cleaning', 'Auto-reserved 2-hour turnaround cleaning buffer following TRX-2026-0007.'),
('LOG-2026-0006', 'VEH-0006', 'EMP-0003', '2026-10-15 08:00:00', '2026-10-15 17:00:00', 'Maintenance', 'Scheduled 10,000 km authorized Hyundai service, brake pad check, and battery calibration.');
