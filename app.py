from flask import Flask, render_template, request, redirect, url_for, flash
import mysql.connector
from datetime import date, timedelta

# ---- Config ----
app = Flask(__name__)
app.secret_key = "change-this-secret"

DB_CONFIG = {
    "host": "localhost",
    "user": "prem",
    "password": "6203",
    "database": "library_db"
}

# ---- DB helpers ----
def get_conn():
    return mysql.connector.connect(**DB_CONFIG)

def query_all(sql, params=None):
    conn = get_conn()
    cur = conn.cursor(dictionary=True)
    cur.execute(sql, params or ())
    rows = cur.fetchall()
    cur.close()
    conn.close()
    return rows

def query_one(sql, params=None):
    conn = get_conn()
    cur = conn.cursor(dictionary=True)
    cur.execute(sql, params or ())
    row = cur.fetchone()
    cur.close()
    conn.close()
    return row

def execute(sql, params=None):
    conn = get_conn()
    cur = conn.cursor()
    cur.execute(sql, params or ())
    conn.commit()
    cur.close()
    conn.close()

# ---- Routes ----
@app.route("/")
def index():
    counts = {
        "students": query_one("SELECT COUNT(*) AS c FROM Students")["c"],
        "books": query_one("SELECT COUNT(*) AS c FROM Books")["c"],
        "issued": query_one("SELECT COUNT(*) AS c FROM IssueRecords WHERE return_date IS NULL")["c"]
    }
    return render_template("index.html", counts=counts)

# --- Students ---
@app.route("/students", methods=["GET", "POST"])
def students():
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        dept = request.form.get("department", "").strip()
        phone = request.form.get("phone", "").strip()
        email = request.form.get("email", "").strip()

        if not name:
            flash("Name is required.", "danger")
        else:
            execute(
                "INSERT INTO Students (name, department, phone, email) VALUES (%s, %s, %s, %s)",
                (name, dept, phone, email)
            )
            flash("Student added.", "success")

        return redirect(url_for("students"))

    rows = query_all("SELECT * FROM Students ORDER BY student_id DESC")
    return render_template("students.html", students=rows)

# --- Books ---
@app.route("/books", methods=["GET", "POST"])
def books():
    if request.method == "POST":
        title = request.form.get("title", "").strip()
        author = request.form.get("author", "").strip()
        publication = request.form.get("publication", "").strip()
        qty_raw = request.form.get("quantity", "0").strip()

        try:
            qty = int(qty_raw)
        except ValueError:
            qty = -1  # force invalid

        if not title:
            flash("Title is required.", "danger")
        elif qty < 0:
            flash("Quantity must be a non-negative integer.", "danger")
        else:
            execute(
                "INSERT INTO Books (title, author, publication, quantity) VALUES (%s, %s, %s, %s)",
                (title, author, publication, qty)
            )
            flash("Book added.", "success")

        return redirect(url_for("books"))

    rows = query_all("SELECT * FROM Books ORDER BY book_id DESC")
    return render_template("books.html", books=rows)

# --- Issue a Book ---
@app.route("/issue", methods=["GET", "POST"])
def issue():
    students = query_all("SELECT student_id, name FROM Students ORDER BY name")
    books = query_all("SELECT book_id, title, quantity FROM Books ORDER BY title")

    if request.method == "POST":
        try:
            student_id = int(request.form.get("student_id"))
            book_id = int(request.form.get("book_id"))
        except (TypeError, ValueError):
            flash("Invalid student or book.", "danger")
            return redirect(url_for("issue"))

        # Check existence & quantity
        book = query_one("SELECT * FROM Books WHERE book_id = %s", (book_id,))
        student = query_one("SELECT * FROM Students WHERE student_id = %s", (student_id,))

        if not student:
            flash("Student not found.", "danger")
            return redirect(url_for("issue"))
        if not book:
            flash("Book not found.", "danger")
            return redirect(url_for("issue"))
        if book["quantity"] <= 0:
            flash("No copies available to issue.", "warning")
            return redirect(url_for("issue"))

        iss_date = date.today()
        due_date = iss_date + timedelta(days=15)

        # Transaction: insert issue + decrement stock
        conn = get_conn()
        try:
            cur = conn.cursor()
            cur.execute(
                "INSERT INTO IssueRecords (student_id, book_id, issue_date, due_date) VALUES (%s, %s, %s, %s)",
                (student_id, book_id, iss_date, due_date)
            )
            cur.execute("UPDATE Books SET quantity = quantity - 1 WHERE book_id = %s", (book_id,))
            conn.commit()
            flash("Book issued successfully.", "success")
        except Exception as e:
            conn.rollback()
            flash(f"Failed to issue book: {e}", "danger")
        finally:
            cur.close()
            conn.close()

        return redirect(url_for("issue"))

    return render_template("issue.html", students=students, books=books)

# --- Return a Book ---
@app.route("/return", methods=["GET", "POST"])
def return_book():
    # show only currently issued (not returned)
    active = query_all("""
        SELECT ir.issue_id, s.name AS student_name, b.title AS book_title,
               ir.issue_date, ir.due_date
        FROM IssueRecords ir
        JOIN Students s ON ir.student_id = s.student_id
        JOIN Books b ON ir.book_id = b.book_id
        WHERE ir.return_date IS NULL
        ORDER BY ir.issue_id DESC
    """)

    if request.method == "POST":
        try:
            issue_id = int(request.form.get("issue_id"))
        except (TypeError, ValueError):
            flash("Invalid Issue ID.", "danger")
            return redirect(url_for("return_book"))

        # Get the record and book id
        record = query_one("SELECT * FROM IssueRecords WHERE issue_id = %s", (issue_id,))
        if not record or record["return_date"] is not None:
            flash("Issue record not found or already returned.", "warning")
            return redirect(url_for("return_book"))

        conn = get_conn()
        try:
            cur = conn.cursor()
            cur.execute("UPDATE IssueRecords SET return_date = %s WHERE issue_id = %s", (date.today(), issue_id))
            cur.execute("UPDATE Books SET quantity = quantity + 1 WHERE book_id = %s", (record["book_id"],))
            conn.commit()
            flash("Book returned successfully.", "success")
        except Exception as e:
            conn.rollback()
            flash(f"Failed to return: {e}", "danger")
        finally:
            cur.close()
            conn.close()

        return redirect(url_for("return_book"))

    return render_template("return.html", active=active)

# --- Issued Records (all) ---
@app.route("/issued")
def issued():
    rows = query_all("""
        SELECT ir.issue_id, s.name AS student_name, b.title AS book_title,
               ir.issue_date, ir.due_date, ir.return_date
        FROM IssueRecords ir
        JOIN Students s ON ir.student_id = s.student_id
        JOIN Books b ON ir.book_id = b.book_id
        ORDER BY ir.issue_id DESC
    """)
    return render_template("issued.html", rows=rows)

# --- Delete endpoints ---
@app.post("/students/<int:student_id>/delete")
def delete_student(student_id):
    # First remove related IssueRecords
    execute("DELETE FROM IssueRecords WHERE student_id = %s", (student_id,))
    execute("DELETE FROM Students WHERE student_id = %s", (student_id,))
    flash("Student deleted (and their issue records).", "info")
    return redirect(url_for("students"))

@app.post("/books/<int:book_id>/delete")
def delete_book(book_id):
    # First remove related IssueRecords
    execute("DELETE FROM IssueRecords WHERE book_id = %s", (book_id,))
    execute("DELETE FROM Books WHERE book_id = %s", (book_id,))
    flash("Book deleted (and its issue records).", "info")
    return redirect(url_for("books"))

if __name__ == "__main__":
    app.run(debug=True)
