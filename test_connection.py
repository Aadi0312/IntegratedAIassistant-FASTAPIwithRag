import psycopg2

try:
    conn = psycopg2.connect(
        host="127.0.0.1",
        port=5432,
        database="assistant_orders",
        user="assistant_ro",
        password="MyNewPassword123"
    )

    print("PostgreSQL connection successful!")

    cur = conn.cursor()

    cur.execute("SELECT current_database(), current_user;")
    print(cur.fetchone())

    cur.close()
    conn.close()

except Exception as e:
    print("Connection failed:")
    print(e)