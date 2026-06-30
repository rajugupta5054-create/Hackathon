import pymysql

conn = pymysql.connect(host='localhost', user='root', password='root', database='digital_thread')
c = conn.cursor()

# Check if column already exists
c.execute("SHOW COLUMNS FROM user LIKE 'phone'")
if c.fetchone():
    print("phone column already exists — skipping.")
else:
    c.execute("ALTER TABLE user ADD COLUMN phone VARCHAR(15) NULL")
    conn.commit()
    print("phone column added to user table successfully.")

conn.close()
