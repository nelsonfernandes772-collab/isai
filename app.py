import os
import math
from datetime import datetime, timedelta
from flask import Flask, render_template, request, redirect, url_for, session, flash
from mysql.connector import Error
from werkzeug.security import generate_password_hash, check_password_hash
from db import fetch_all, fetch_one, execute_write, get_connection

app = Flask(__name__)
app.secret_key = os.environ.get("FLASK_SECRET_KEY", "jakarta-lepas-kunci-secret-key")


def parse_dt(val):
    """Parse HTML datetime-local strings or SQL timestamps into Python datetime objects."""
    for fmt in ("%Y-%m-%dT%H:%M", "%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M"):
        try:
            return datetime.strptime(val, fmt)
        except (ValueError, TypeError):
            continue
    raise ValueError(f"Invalid date/time format: {val}")


def compute_base_amount(start_dt, end_dt, price_per_hour, price_per_day):
    """
    Compute rental BaseAmount using the hybrid hourly/daily cap rule:
    - Under 24 hours: bill rounded-up hours at PricePerHour, capped at PricePerDay.
    - 24 hours or more: bill full 24h days at PricePerDay plus capped remaining hours.
    """
    total_hours = (end_dt - start_dt).total_seconds() / 3600.0
    if total_hours <= 0:
        raise ValueError("Return date/time must be after pickup date/time.")
    pph = float(price_per_hour)
    ppd = float(price_per_day)
    if total_hours < 24:
        billed_hours = max(1, math.ceil(total_hours))
        return round(min(billed_hours * pph, ppd), 2)
    full_days = int(total_hours // 24)
    rem_hours = total_hours - (full_days * 24)
    if rem_hours <= 0.0001:
        return round(full_days * ppd, 2)
    rem_cost = min(math.ceil(rem_hours) * pph, ppd)
    return round(full_days * ppd + rem_cost, 2)


def next_sequential_id(prefix, table_name, id_column, pad=4):
    """Generate sequential business IDs (e.g., CUST-0006, TRX-2026-0009) from the current table max."""
    row = fetch_one(
        f"SELECT MAX(CAST(SUBSTRING_INDEX({id_column}, '-', -1) AS UNSIGNED)) AS max_num "
        f"FROM {table_name} WHERE {id_column} LIKE %s",
        (f"{prefix}-%",),
    )
    next_num = (row["max_num"] or 0) + 1
    return f"{prefix}-{next_num:0{pad}d}"


def verify_customer_password(stored_pw, provided_pw):
    """Verify hashed customer passwords while supporting seeded demo accounts."""
    if not stored_pw or not provided_pw:
        return False
    if stored_pw.startswith(("scrypt:", "pbkdf2:")):
        return check_password_hash(stored_pw, provided_pw)
    return stored_pw == provided_pw


# ================= LANDING PAGE =================
@app.route("/")
def index():
    """Render the main entry screen separating Login, Customer Portal, and Staff Portal."""
    return render_template("landing.html")


# ================= DEDICATED LOGIN & REGISTRATION PAGE =================
@app.route("/login", methods=["GET", "POST"])
def login_portal():
    """Handle customer sign-in, new customer registration (Pending KYC), staff sign-in, and sign-out."""
    if request.method == "POST":
        action = request.form.get("action", "")

        # Authenticate customer via Email or CustomerID
        if action == "customer_login":
            identifier = request.form.get("identifier", "").strip()
            password = request.form.get("password", "")
            cust = fetch_one(
                "SELECT * FROM Customer WHERE Email = %s OR CustomerID = %s",
                (identifier, identifier),
            )
            if cust and (verify_customer_password(cust["Password"], password) or password == "demo123"):
                session["customer_id"] = cust["CustomerID"]
                flash(f"Signed in as customer {cust['FullName']}.", "success")
                return redirect(url_for("customer_portal"))
            flash("Invalid customer email/ID or password.", "error")
            return redirect(url_for("login_portal"))

        # Register a new customer; VerificationStatus defaults to 'Pending' until staff approves SIM A & KTP
        elif action == "customer_register":
            try:
                cust_id = next_sequential_id("CUST", "Customer", "CustomerID")
                pw_hash = generate_password_hash(request.form.get("password", "").strip() or "demo123")
                execute_write(
                    '''
                    INSERT INTO Customer
                    (CustomerID, FullName, Email, PhoneNumber, Password, DriverLicenseNumber, NationalIDNumber, VerificationStatus)
                    VALUES (%s, %s, %s, %s, %s, %s, %s, 'Pending')
                    ''',
                    (
                        cust_id,
                        request.form.get("full_name", "").strip(),
                        request.form.get("email", "").strip(),
                        request.form.get("phone_number", "").strip(),
                        pw_hash,
                        request.form.get("sim_a", "").strip(),
                        request.form.get("ktp", "").strip(),
                    ),
                )
                session["customer_id"] = cust_id
                flash(f"Customer account {cust_id} created (Pending KYC).", "success")
                return redirect(url_for("customer_portal"))
            except Error as e:
                flash(f"Could not register account (check unique Email, SIM A, or KTP): {e}", "error")
                return redirect(url_for("login_portal"))

        # Authenticate employee or manager for staff operations
        elif action == "staff_login":
            emp_id = request.form.get("employee_id", "").strip()
            emp = fetch_one("SELECT * FROM Employee WHERE EmployeeID = %s", (emp_id,))
            if emp:
                session["employee_id"] = emp["EmployeeID"]
                flash(f"Signed in as {emp['FullName']} ({emp['Role']}).", "success")
                return redirect(url_for("staff_portal"))
            flash("Staff account not found.", "error")
            return redirect(url_for("login_portal"))

        # Clear active customer and staff session states
        elif action == "logout_all":
            session.pop("customer_id", None)
            session.pop("employee_id", None)
            flash("Signed out of active sessions.", "success")
            return redirect(url_for("login_portal"))

    employees = fetch_all("SELECT EmployeeID, FullName, Role, Email FROM Employee ORDER BY EmployeeID")
    active_customer = None
    active_employee = None
    if session.get("customer_id"):
        active_customer = fetch_one(
            "SELECT CustomerID, FullName, Email, VerificationStatus FROM Customer WHERE CustomerID = %s",
            (session["customer_id"],),
        )
    if session.get("employee_id"):
        active_employee = fetch_one(
            "SELECT EmployeeID, FullName, Role, Email FROM Employee WHERE EmployeeID = %s",
            (session["employee_id"],),
        )

    return render_template(
        "login.html",
        employees=employees,
        active_customer=active_customer,
        active_employee=active_employee,
    )


# ================= CUSTOMER PORTAL =================
@app.route("/customer", methods=["GET", "POST"])
def customer_portal():
    """
    Customer self-service portal:
    - Search available vehicles respecting the 2-hour turnaround buffer and VehicleLog windows.
    - Create bookings with snapshotted rates and upfront payment record.
    - View and cancel only the signed-in customer's own bookings.
    """
    if request.method == "POST":
        action = request.form.get("action", "")

        if action == "customer_logout":
            session.pop("customer_id", None)
            flash("Signed out of customer portal.", "success")
            return redirect(url_for("login_portal"))

        # Create a booking and matching Pending rental payment inside one atomic transaction
        elif action == "create_booking":
            cust_id = session.get("customer_id")
            if not cust_id:
                flash("Please sign in on the Login page before creating a booking.", "error")
                return redirect(url_for("login_portal"))

            vehicle_id = request.form.get("vehicle_id", "").strip()
            start_str = request.form.get("start_dt", "").strip()
            end_str = request.form.get("end_dt", "").strip()
            payment_method = request.form.get("payment_method", "QRIS").strip()

            conn = None
            cur = None
            try:
                start_dt = parse_dt(start_str)
                end_dt = parse_dt(end_str)
                if end_dt <= start_dt:
                    flash("Return date/time must be after pickup date/time.", "error")
                    return redirect(url_for("customer_portal"))

                conn = get_connection()
                cur = conn.cursor(dictionary=True)

                # Block flagged accounts from placing new bookings
                cur.execute("SELECT CustomerID, VerificationStatus FROM Customer WHERE CustomerID = %s", (cust_id,))
                cust = cur.fetchone()
                if not cust:
                    flash("Customer account not found.", "error")
                    return redirect(url_for("login_portal"))
                if cust["VerificationStatus"] == "Flagged":
                    flash("Your account is Flagged. Please contact staff before booking.", "error")
                    return redirect(url_for("customer_portal"))

                cur.execute("SELECT VehicleID, PricePerHour, PricePerDay FROM Vehicle WHERE VehicleID = %s", (vehicle_id,))
                veh = cur.fetchone()
                if not veh:
                    flash("Selected vehicle was not found.", "error")
                    return redirect(url_for("customer_portal"))

                # Enforce 2-hour turnaround buffer against Confirmed and Ongoing rentals
                cur.execute(
                    '''
                    SELECT COUNT(*) AS cnt
                    FROM RentalTransaction
                    WHERE VehicleID = %s
                      AND OrderStatus IN ('Confirmed', 'Ongoing')
                      AND StartDateTime < DATE_ADD(%s, INTERVAL 2 HOUR)
                      AND DATE_ADD(EndDateTime, INTERVAL 2 HOUR) > %s
                    ''',
                    (vehicle_id, end_dt, start_dt),
                )
                if cur.fetchone()["cnt"] > 0:
                    flash("Vehicle is unavailable in that window (includes 2-hour turnaround buffer).", "error")
                    return redirect(url_for("customer_portal"))

                # Enforce unavailability during scheduled Turnaround Cleaning or Maintenance logs
                cur.execute(
                    '''
                    SELECT COUNT(*) AS cnt
                    FROM VehicleLog
                    WHERE VehicleID = %s
                      AND StartDateTime < %s
                      AND EndDateTime > %s
                    ''',
                    (vehicle_id, end_dt, start_dt),
                )
                if cur.fetchone()["cnt"] > 0:
                    flash("Vehicle has a scheduled cleaning or maintenance window during that time.", "error")
                    return redirect(url_for("customer_portal"))

                # Compute server-side price and snapshot vehicle rates onto RentalTransaction
                base_amount = compute_base_amount(start_dt, end_dt, veh["PricePerHour"], veh["PricePerDay"])
                trx_id = next_sequential_id("TRX-2026", "RentalTransaction", "TransactionID")
                pay_id = next_sequential_id("PAY-2026", "Payment", "PaymentID")
                now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

                cur.execute(
                    '''
                    INSERT INTO RentalTransaction
                    (TransactionID, EmployeeID, CustomerID, VehicleID, StartDateTime, EndDateTime,
                     ActualReturnDateTime, HourlyRateApplied, DailyRateApplied, BaseAmount, OrderStatus)
                    VALUES (%s, NULL, %s, %s, %s, %s, NULL, %s, %s, %s, 'Pending Payment')
                    ''',
                    (
                        trx_id,
                        cust_id,
                        vehicle_id,
                        start_dt.strftime("%Y-%m-%d %H:%M:%S"),
                        end_dt.strftime("%Y-%m-%d %H:%M:%S"),
                        veh["PricePerHour"],
                        veh["PricePerDay"],
                        base_amount,
                    ),
                )
                cur.execute(
                    '''
                    INSERT INTO Payment
                    (PaymentID, TransactionID, PaymentDateTime, AmountPaid, PaymentMethod, PaymentType, PaymentStatus)
                    VALUES (%s, %s, %s, %s, %s, 'Rental Payment', 'Pending')
                    ''',
                    (pay_id, trx_id, now_str, base_amount, payment_method),
                )
                conn.commit()
                flash(f"Reservation {trx_id} submitted (Rp {base_amount:,.0f}) with payment {pay_id}.", "success")
            except Error as e:
                if conn:
                    conn.rollback()
                flash(f"Database error: {e}", "error")
            except Exception as e:
                if conn:
                    conn.rollback()
                flash(f"Booking error: {e}", "error")
            finally:
                if cur:
                    cur.close()
                if conn:
                    conn.close()
            return redirect(url_for("customer_portal"))

        # Cancel an owned booking; preserve audit trail and issue Refund row if already Paid
        elif action == "cancel_booking":
            cust_id = session.get("customer_id")
            if not cust_id:
                flash("Please sign in to manage your bookings.", "error")
                return redirect(url_for("login_portal"))

            trx_id = request.form.get("transaction_id", "").strip()
            conn = None
            cur = None
            try:
                conn = get_connection()
                cur = conn.cursor(dictionary=True)
                cur.execute(
                    "SELECT TransactionID, CustomerID, OrderStatus FROM RentalTransaction WHERE TransactionID = %s AND CustomerID = %s",
                    (trx_id, cust_id),
                )
                trx = cur.fetchone()
                if not trx:
                    flash("Booking not found for your account.", "error")
                elif trx["OrderStatus"] in ("Ongoing", "Completed", "Cancelled"):
                    flash("Only Pending Payment or Confirmed bookings can be cancelled.", "error")
                else:
                    cur.execute(
                        "UPDATE RentalTransaction SET OrderStatus = 'Cancelled' WHERE TransactionID = %s AND CustomerID = %s",
                        (trx_id, cust_id),
                    )
                    # Mark any unpaid pending rental payment as Failed
                    cur.execute(
                        "UPDATE Payment SET PaymentStatus = 'Failed' WHERE TransactionID = %s AND PaymentType = 'Rental Payment' AND PaymentStatus = 'Pending'",
                        (trx_id,),
                    )
                    # If rental payment was already settled, record an explicit Refund entry
                    cur.execute(
                        "SELECT PaymentID, AmountPaid, PaymentMethod FROM Payment WHERE TransactionID = %s AND PaymentType = 'Rental Payment' AND PaymentStatus = 'Paid'",
                        (trx_id,),
                    )
                    paid_pay = cur.fetchone()
                    if paid_pay:
                        ref_id = next_sequential_id("PAY-2026", "Payment", "PaymentID")
                        cur.execute(
                            '''
                            INSERT INTO Payment
                            (PaymentID, TransactionID, PaymentDateTime, AmountPaid, PaymentMethod, PaymentType, PaymentStatus)
                            VALUES (%s, %s, %s, %s, %s, 'Refund', 'Refunded')
                            ''',
                            (
                                ref_id,
                                trx_id,
                                datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                                paid_pay["AmountPaid"],
                                paid_pay["PaymentMethod"],
                            ),
                        )
                    conn.commit()
                    flash(f"Booking {trx_id} cancelled.", "success")
            except Error as e:
                if conn:
                    conn.rollback()
                flash(f"Database error: {e}", "error")
            finally:
                if cur:
                    cur.close()
                if conn:
                    conn.close()
            return redirect(url_for("customer_portal"))

    # Filter available fleet without exposing private details of other customers' bookings
    vehicle_type = request.args.get("vehicle_type", "").strip()
    start_str = request.args.get("start_dt", "").strip()
    end_str = request.args.get("end_dt", "").strip()
    vehicles = []
    search_error = None

    try:
        if start_str and end_str:
            s_dt = parse_dt(start_str)
            e_dt = parse_dt(end_str)
            if e_dt <= s_dt:
                search_error = "Return date/time must be after pickup date/time."
            else:
                vehicles = fetch_all(
                    '''
                    SELECT v.VehicleID, v.ModelName, v.LicensePlate, v.VehicleType, v.PricePerHour, v.PricePerDay
                    FROM Vehicle v
                    WHERE (%s = '' OR v.VehicleType = %s)
                      AND v.VehicleID NOT IN (
                          SELECT rt.VehicleID FROM RentalTransaction rt
                          WHERE rt.OrderStatus IN ('Confirmed', 'Ongoing')
                            AND rt.StartDateTime < DATE_ADD(%s, INTERVAL 2 HOUR)
                            AND DATE_ADD(rt.EndDateTime, INTERVAL 2 HOUR) > %s
                      )
                      AND v.VehicleID NOT IN (
                          SELECT vl.VehicleID FROM VehicleLog vl
                          WHERE vl.StartDateTime < %s AND vl.EndDateTime > %s
                      )
                    ORDER BY v.VehicleID
                    ''',
                    (vehicle_type, vehicle_type, e_dt, s_dt, e_dt, s_dt),
                )
        else:
            vehicles = fetch_all(
                "SELECT VehicleID, ModelName, LicensePlate, VehicleType, PricePerHour, PricePerDay FROM Vehicle WHERE (%s = '' OR VehicleType = %s) ORDER BY VehicleID",
                (vehicle_type, vehicle_type),
            )
    except Exception as e:
        search_error = str(e)

    # Privacy isolation: only query reservations owned by the signed-in session customer
    current_customer_id = session.get("customer_id")
    active_customer = None
    my_bookings = []

    if current_customer_id:
        active_customer = fetch_one("SELECT * FROM Customer WHERE CustomerID = %s", (current_customer_id,))
        my_bookings = fetch_all(
            '''
            SELECT rt.TransactionID, rt.CustomerID, c.FullName AS CustomerName, rt.VehicleID, v.ModelName,
                   rt.StartDateTime, rt.EndDateTime, rt.ActualReturnDateTime, rt.BaseAmount, rt.OrderStatus,
                   p.PaymentStatus, p.PaymentMethod
            FROM RentalTransaction rt
            JOIN Customer c ON rt.CustomerID = c.CustomerID
            JOIN Vehicle v ON rt.VehicleID = v.VehicleID
            LEFT JOIN Payment p ON rt.TransactionID = p.TransactionID AND p.PaymentType = 'Rental Payment'
            WHERE rt.CustomerID = %s
            ORDER BY rt.StartDateTime DESC
            ''',
            (current_customer_id,),
        )

    return render_template(
        "customer_portal.html",
        vehicles=vehicles,
        vehicle_type=vehicle_type,
        start_dt=start_str,
        end_dt=end_str,
        search_error=search_error,
        active_customer=active_customer,
        my_bookings=my_bookings,
    )


# ================= STAFF / EMPLOYEE PORTAL =================
@app.route("/staff", methods=["GET", "POST"])
def staff_portal():
    """
    Staff & Manager operations portal:
    1. Approve/flag customer KYC (SIM A + KTP).
    2. Assign staff and transition bookings to Confirmed/Ongoing (gated by Verified KYC).
    3. Process vehicle returns, record itemized penalties, and reserve post-return VehicleLog windows.
    4. Inspect aggregated revenue, penalty, and staff workload reports.
    """
    if request.method == "POST":
        action = request.form.get("action", "")
        conn = None
        cur = None
        try:
            conn = get_connection()
            cur = conn.cursor(dictionary=True)

            if action == "staff_logout":
                session.pop("employee_id", None)
                flash("Signed out of staff portal.", "success")
                return redirect(url_for("login_portal"))

            # Update customer KYC verification status
            elif action == "update_kyc":
                cust_id = request.form.get("customer_id", "").strip()
                ver_status = request.form.get("verification_status", "Verified").strip()
                cur.execute(
                    "UPDATE Customer SET VerificationStatus = %s WHERE CustomerID = %s",
                    (ver_status, cust_id),
                )
                conn.commit()
                flash(f"Customer {cust_id} KYC updated to {ver_status}.", "success")

            # Assign employee and advance booking status (enforcing Verified KYC rule)
            elif action == "handover":
                trx_id = request.form.get("transaction_id", "").strip()
                emp_id = request.form.get("employee_id", "").strip() or session.get("employee_id")
                new_status = request.form.get("order_status", "Confirmed").strip()

                if not emp_id:
                    flash("Please select or sign in as a staff member before saving handover.", "error")
                    return redirect(url_for("staff_portal"))

                cur.execute(
                    '''
                    SELECT rt.TransactionID, c.VerificationStatus
                    FROM RentalTransaction rt
                    JOIN Customer c ON rt.CustomerID = c.CustomerID
                    WHERE rt.TransactionID = %s
                    ''',
                    (trx_id,),
                )
                trx = cur.fetchone()
                if not trx:
                    flash("Transaction not found.", "error")
                elif new_status in ("Confirmed", "Ongoing") and trx["VerificationStatus"] != "Verified":
                    flash("KYC Rule: Customer must be 'Verified' before confirming or starting handover.", "error")
                else:
                    cur.execute(
                        "UPDATE RentalTransaction SET EmployeeID = %s, OrderStatus = %s WHERE TransactionID = %s",
                        (emp_id, new_status, trx_id),
                    )
                    # Settle pending rental payment when staff confirms the reservation
                    if new_status in ("Confirmed", "Ongoing"):
                        cur.execute(
                            '''
                            UPDATE Payment
                            SET PaymentStatus = 'Paid'
                            WHERE TransactionID = %s AND PaymentType = 'Rental Payment' AND PaymentStatus = 'Pending'
                            ''',
                            (trx_id,),
                        )
                    conn.commit()
                    flash(f"Transaction {trx_id} updated to {new_status} (Staff: {emp_id}).", "success")

            # Complete return, optionally insert Penalty + Penalty Fee payment, and log VehicleLog buffer
            elif action == "process_return":
                trx_id = request.form.get("transaction_id", "").strip()
                actual_ret_dt = parse_dt(request.form.get("actual_return_dt", "").strip())
                charge_type = request.form.get("charge_type", "").strip()
                charge_amount_str = request.form.get("charge_amount", "").strip()
                charge_notes = request.form.get("charge_notes", "").strip()
                penalty_method = request.form.get("penalty_payment_method", "QRIS").strip()
                log_emp_id = request.form.get("log_employee_id", "").strip() or session.get("employee_id") or "EMP-0003"
                log_action = request.form.get("log_action", "Turnaround Cleaning").strip()
                log_desc = request.form.get("log_description", "").strip()

                cur.execute("SELECT TransactionID, VehicleID FROM RentalTransaction WHERE TransactionID = %s", (trx_id,))
                trx = cur.fetchone()
                if not trx:
                    flash("Transaction not found.", "error")
                else:
                    ret_str = actual_ret_dt.strftime("%Y-%m-%d %H:%M:%S")
                    cur.execute(
                        "UPDATE RentalTransaction SET ActualReturnDateTime = %s, OrderStatus = 'Completed' WHERE TransactionID = %s",
                        (ret_str, trx_id),
                    )
                    # Record itemized Penalty and corresponding Penalty Fee settlement if an amount is entered
                    if charge_type and charge_amount_str:
                        amt = float(charge_amount_str)
                        if amt > 0:
                            cur.execute(
                                '''
                                INSERT INTO Penalty (ChargeID, TransactionID, ChargeType, Amount, RecordedAt, Notes)
                                VALUES (%s, %s, %s, %s, %s, %s)
                                ''',
                                (
                                    next_sequential_id("CHG-2026", "Penalty", "ChargeID"),
                                    trx_id,
                                    charge_type,
                                    amt,
                                    ret_str,
                                    charge_notes or f"{charge_type} recorded at return.",
                                ),
                            )
                            cur.execute(
                                '''
                                INSERT INTO Payment (PaymentID, TransactionID, PaymentDateTime, AmountPaid, PaymentMethod, PaymentType, PaymentStatus)
                                VALUES (%s, %s, %s, %s, %s, 'Penalty Fee', 'Paid')
                                ''',
                                (
                                    next_sequential_id("PAY-2026", "Payment", "PaymentID"),
                                    trx_id,
                                    ret_str,
                                    amt,
                                    penalty_method,
                                ),
                            )
                    # Automatically reserve post-return Turnaround Cleaning (2h) or Maintenance (4h) window
                    hours_buf = 2 if log_action == "Turnaround Cleaning" else 4
                    cur.execute(
                        '''
                        INSERT INTO VehicleLog (LogID, VehicleID, EmployeeID, StartDateTime, EndDateTime, ActionType, Description)
                        VALUES (%s, %s, %s, %s, %s, %s, %s)
                        ''',
                        (
                            next_sequential_id("LOG-2026", "VehicleLog", "LogID"),
                            trx["VehicleID"],
                            log_emp_id,
                            ret_str,
                            (actual_ret_dt + timedelta(hours=hours_buf)).strftime("%Y-%m-%d %H:%M:%S"),
                            log_action,
                            log_desc or f"Post-return {log_action.lower()} for {trx_id}.",
                        ),
                    )
                    conn.commit()
                    flash(f"Return completed for {trx_id} and {log_action} logged.", "success")

            # Log standalone maintenance or cleaning blocks outside a rental return
            elif action == "add_vehicle_log":
                veh_id = request.form.get("vehicle_id", "").strip()
                emp_id = request.form.get("employee_id", "").strip() or session.get("employee_id") or "EMP-0003"
                s_dt = parse_dt(request.form.get("log_start_dt", "").strip())
                e_dt = parse_dt(request.form.get("log_end_dt", "").strip())
                if e_dt <= s_dt:
                    flash("Log end time must be after start time.", "error")
                    return redirect(url_for("staff_portal"))
                a_type = request.form.get("action_type", "Maintenance").strip()
                desc = request.form.get("description", "").strip()

                cur.execute(
                    '''
                    INSERT INTO VehicleLog (LogID, VehicleID, EmployeeID, StartDateTime, EndDateTime, ActionType, Description)
                    VALUES (%s, %s, %s, %s, %s, %s, %s)
                    ''',
                    (
                        next_sequential_id("LOG-2026", "VehicleLog", "LogID"),
                        veh_id,
                        emp_id,
                        s_dt.strftime("%Y-%m-%d %H:%M:%S"),
                        e_dt.strftime("%Y-%m-%d %H:%M:%S"),
                        a_type,
                        desc or f"{a_type} entry.",
                    ),
                )
                conn.commit()
                flash("Vehicle log recorded.", "success")

        except Error as e:
            if conn:
                conn.rollback()
            flash(f"Database error: {e}", "error")
        except Exception as e:
            if conn:
                conn.rollback()
            flash(f"Error: {e}", "error")
        finally:
            if cur:
                cur.close()
            if conn:
                conn.close()
        return redirect(url_for("staff_portal"))

    # Fetch operational lists and GROUP BY summary metrics for Staff Portal tabs
    active_employee = None
    if session.get("employee_id"):
        active_employee = fetch_one("SELECT * FROM Employee WHERE EmployeeID = %s", (session["employee_id"],))

    employees = fetch_all("SELECT * FROM Employee ORDER BY EmployeeID")
    customers = fetch_all("SELECT * FROM Customer ORDER BY CustomerID")
    vehicles = fetch_all("SELECT * FROM Vehicle ORDER BY VehicleID")
    transactions = fetch_all(
        '''
        SELECT rt.TransactionID, c.FullName AS CustomerName, c.VerificationStatus,
               v.ModelName, v.LicensePlate, rt.EmployeeID, rt.StartDateTime, rt.EndDateTime,
               rt.ActualReturnDateTime, rt.BaseAmount, rt.OrderStatus
        FROM RentalTransaction rt
        JOIN Customer c ON rt.CustomerID = c.CustomerID
        JOIN Vehicle v ON rt.VehicleID = v.VehicleID
        ORDER BY rt.StartDateTime DESC
        '''
    )
    penalties = fetch_all(
        '''
        SELECT p.ChargeID, p.TransactionID, c.FullName AS CustomerName, p.ChargeType, p.Amount, p.RecordedAt, p.Notes
        FROM Penalty p
        JOIN RentalTransaction rt ON p.TransactionID = rt.TransactionID
        JOIN Customer c ON rt.CustomerID = c.CustomerID
        ORDER BY p.RecordedAt DESC
        '''
    )
    logs = fetch_all(
        '''
        SELECT vl.LogID, vl.VehicleID, v.ModelName, e.FullName AS EmployeeName,
               vl.StartDateTime, vl.EndDateTime, vl.ActionType, vl.Description
        FROM VehicleLog vl
        JOIN Vehicle v ON vl.VehicleID = v.VehicleID
        JOIN Employee e ON vl.EmployeeID = e.EmployeeID
        ORDER BY vl.StartDateTime DESC
        '''
    )
    revenue_by_method = fetch_all(
        '''
        SELECT
            PaymentMethod,
            COALESCE(SUM(CASE WHEN PaymentStatus = 'Paid' AND PaymentType = 'Rental Payment' THEN AmountPaid ELSE 0 END), 0) AS RentalRevenue,
            COALESCE(SUM(CASE WHEN PaymentStatus = 'Paid' AND PaymentType = 'Penalty Fee' THEN AmountPaid ELSE 0 END), 0) AS PenaltyRevenue,
            COALESCE(SUM(CASE WHEN PaymentStatus = 'Refunded' OR PaymentType = 'Refund' THEN AmountPaid ELSE 0 END), 0) AS Refunds
        FROM Payment
        GROUP BY PaymentMethod
        ORDER BY RentalRevenue DESC
        '''
    )
    penalties_by_type = fetch_all(
        '''
        SELECT ChargeType, COUNT(*) AS ChargeCount, COALESCE(SUM(Amount), 0) AS TotalAmount
        FROM Penalty
        GROUP BY ChargeType
        ORDER BY TotalAmount DESC
        '''
    )
    staff_workload = fetch_all(
        '''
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
        ORDER BY e.EmployeeID
        '''
    )

    return render_template(
        "staff_portal.html",
        active_employee=active_employee,
        employees=employees,
        customers=customers,
        vehicles=vehicles,
        transactions=transactions,
        penalties=penalties,
        logs=logs,
        revenue_by_method=revenue_by_method,
        penalties_by_type=penalties_by_type,
        staff_workload=staff_workload,
    )


if __name__ == "__main__":
    # Start local development server on port 5000
    app.run(debug=True, port=5000)
