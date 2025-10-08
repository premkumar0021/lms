
import mysql.connector
import pandas as pd

# Connect to MySQL
conn = mysql.connector.connect(
    host="localhost",
    user="prem",
    password="6203",
    database="library_db"
)

# Export Students table
students = pd.read_sql("SELECT * FROM Students", conn)
students.to_csv("students.csv", index=False)
print("✅ Students data exported to students.csv")

# Export Books table
books = pd.read_sql("SELECT * FROM Books", conn)
books.to_csv("books.csv", index=False)
print("✅ Books data exported to books.csv")

# Export IssueRecords table
issues = pd.read_sql("SELECT * FROM IssueRecords", conn)
issues.to_csv("issuerecords.csv", index=False)
print("✅ IssueRecords data exported to issuerecords.csv")

conn.close()