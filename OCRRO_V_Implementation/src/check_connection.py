import oracledb
from db import connect

def main():
    print("python-oracledb version:", oracledb.__version__)

    try:
        with connect() as conn:
            print("Connected successfully!")
            print("Thin mode:", conn.thin)
            print("Database version:", conn.version)

            with conn.cursor() as cur:
                cur.execute("SELECT 1 FROM dual")
                print("Test query result:", cur.fetchone())

    except Exception as exc:
        print("Connection failed.")
        print("Error type:", type(exc).__name__)
        print("Full error:", str(exc))
        raise

if __name__ == "__main__":
    main()
