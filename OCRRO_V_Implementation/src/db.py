import oracledb
from config import ORACLE_USER, ORACLE_PASSWORD, ORACLE_DSN


def connect():
    if not ORACLE_USER or not ORACLE_PASSWORD:
        raise RuntimeError(
            "Set ORACLE_USER and ORACLE_PASSWORD in the .env file."
        )

    return oracledb.connect(
        user=ORACLE_USER,
        password=ORACLE_PASSWORD,
        dsn=ORACLE_DSN
    )