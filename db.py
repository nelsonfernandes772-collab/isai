import os
import mysql.connector
from mysql.connector import Error

# Load MySQL credentials from environment variables so secrets are never hardcoded.
DB_CONFIG = {
    "host": os.environ.get("DB_HOST", "localhost"),
    "port": int(os.environ.get("DB_PORT", "3306")),
    "user": os.environ.get("DB_USER", "root"),
    "password": os.environ.get("DB_PASSWORD", ""),
    "database": os.environ.get("DB_NAME", "jakarta_vehicle_rental"),
}


def get_connection():
    """Open and return a fresh MySQL database connection."""
    return mysql.connector.connect(**DB_CONFIG)


def fetch_all(query, params=None):
    """Run a parameterized SELECT query and return all rows as dictionaries."""
    conn = get_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        cursor.execute(query, params or ())
        return cursor.fetchall()
    finally:
        cursor.close()
        conn.close()


def fetch_one(query, params=None):
    """Run a parameterized SELECT query and return the first matching row (or None)."""
    conn = get_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        cursor.execute(query, params or ())
        return cursor.fetchone()
    finally:
        cursor.close()
        conn.close()


def execute_write(query, params=None):
    """Execute a single INSERT/UPDATE/DELETE statement with commit and rollback safety."""
    conn = get_connection()
    cursor = conn.cursor()
    try:
        cursor.execute(query, params or ())
        conn.commit()
        return cursor.rowcount
    except Error:
        conn.rollback()
        raise
    finally:
        cursor.close()
        conn.close()
