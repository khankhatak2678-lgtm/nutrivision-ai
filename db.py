"""Storage layer. SQLite by default; PostgreSQL when DATABASE_URL is set."""
import hashlib, hmac, json, os, sqlite3
from contextlib import contextmanager

DATABASE_URL = os.getenv("DATABASE_URL", "")
SQLITE_PATH = os.getenv("SQLITE_PATH", "data/nutrivision.db")
PG = DATABASE_URL.startswith("postgres")
PH = "%s" if PG else "?"
PK = "SERIAL PRIMARY KEY" if PG else "INTEGER PRIMARY KEY AUTOINCREMENT"
BLOB = "BYTEA" if PG else "BLOB"

SCHEMA = [
    f"""CREATE TABLE IF NOT EXISTS users (id {PK}, nickname TEXT UNIQUE NOT NULL,
        pin_hash TEXT NOT NULL, salt TEXT NOT NULL, profile TEXT NOT NULL DEFAULT '{{}}')""",
    f"""CREATE TABLE IF NOT EXISTS analyses (id {PK}, user_id INTEGER NOT NULL,
        created_at TEXT NOT NULL, result TEXT NOT NULL, thumb {BLOB})""",
    f"""CREATE TABLE IF NOT EXISTS saved_ideas (id {PK}, user_id INTEGER NOT NULL,
        idea TEXT NOT NULL)""",
]

@contextmanager
def conn():
    if PG:
        import psycopg2
        c = psycopg2.connect(DATABASE_URL)
    else:
        os.makedirs(os.path.dirname(SQLITE_PATH) or ".", exist_ok=True)
        c = sqlite3.connect(SQLITE_PATH)
    try:
        yield c
        c.commit()
    finally:
        c.close()

def _q(sql, params=(), one=False, many=False, returning=False):
    with conn() as c:
        cur = c.cursor()
        cur.execute(sql, params)
        if one: return cur.fetchone()
        if many: return cur.fetchall()
        if returning: return cur.fetchone()[0]

def init_db():
    for s in SCHEMA: _q(s)

def _hash(pin, salt):
    return hashlib.pbkdf2_hmac("sha256", pin.encode(), bytes.fromhex(salt), 200_000).hex()

def create_user(nickname, pin, profile):
    nickname = nickname.strip()
    if not nickname or len(pin) < 4:
        raise ValueError("Enter a nickname and a PIN of at least 4 characters.")
    if _q(f"SELECT id FROM users WHERE nickname={PH}", (nickname,), one=True):
        raise ValueError("That nickname is taken. Choose another.")
    salt = os.urandom(16).hex()
    sql = f"INSERT INTO users (nickname,pin_hash,salt,profile) VALUES ({PH},{PH},{PH},{PH})"
    if PG: sql += " RETURNING id"
    with conn() as c:
        cur = c.cursor(); cur.execute(sql, (nickname, _hash(pin, salt), salt, json.dumps(profile)))
        return cur.fetchone()[0] if PG else cur.lastrowid

def login(nickname, pin):
    row = _q(f"SELECT id,pin_hash,salt FROM users WHERE nickname={PH}", (nickname.strip(),), one=True)
    if row and hmac.compare_digest(row[1], _hash(pin, row[2])):
        return row[0]
    return None

def get_profile(uid):
    r = _q(f"SELECT nickname,profile FROM users WHERE id={PH}", (uid,), one=True)
    return {**json.loads(r[1]), "nickname": r[0]} if r else {}

def update_profile(uid, profile):
    _q(f"UPDATE users SET profile={PH} WHERE id={PH}", (json.dumps(profile), uid))

def save_analysis(uid, created_at, result, thumb):
    _q(f"INSERT INTO analyses (user_id,created_at,result,thumb) VALUES ({PH},{PH},{PH},{PH})",
       (uid, created_at, json.dumps(result), thumb))

def list_analyses(uid, limit=50):
    rows = _q(f"SELECT id,created_at,result,thumb FROM analyses WHERE user_id={PH} ORDER BY id DESC LIMIT {int(limit)}",
              (uid,), many=True)
    return [{"id": r[0], "created_at": r[1], "result": json.loads(r[2]), "thumb": bytes(r[3]) if r[3] else None} for r in rows]

def delete_analysis(uid, aid):
    _q(f"DELETE FROM analyses WHERE id={PH} AND user_id={PH}", (aid, uid))

def save_idea(uid, idea):
    _q(f"INSERT INTO saved_ideas (user_id,idea) VALUES ({PH},{PH})", (uid, idea))

def list_ideas(uid):
    return [r[0] for r in _q(f"SELECT idea FROM saved_ideas WHERE user_id={PH} ORDER BY id DESC", (uid,), many=True)]

def delete_account(uid):
    """Removes the user, every analysis (including stored photo thumbnails) and saved ideas."""
    for t, col in (("analyses", "user_id"), ("saved_ideas", "user_id"), ("users", "id")):
        _q(f"DELETE FROM {t} WHERE {col}={PH}", (uid,))
