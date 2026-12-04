"""Password hashing (PBKDF2-SHA256) and JWT helpers."""
import hashlib, hmac, os, time
from .config import SECRET, TOKEN_HOURS


def hash_pw(pw: str, salt: str | None = None) -> str:
    salt = salt or os.urandom(16).hex()
    h = hashlib.pbkdf2_hmac("sha256", pw.encode(), bytes.fromhex(salt), 120_000).hex()
    return f"{salt}${h}"


def verify_pw(pw: str, stored: str) -> bool:
    try:
        salt, h = stored.split("$")
    except ValueError:
        return False
    return hmac.compare_digest(hash_pw(pw, salt).split("$")[1], h)


def make_token(user: dict) -> str:
    import jwt  # lazy: only the FastAPI service needs PyJWT
    return jwt.encode({"sub": str(user["id"]), "role": user["role"], "exp": int(time.time()) + TOKEN_HOURS * 3600},
                      SECRET, algorithm="HS256")


def decode_token(token: str) -> dict:
    import jwt
    return jwt.decode(token, SECRET, algorithms=["HS256"])
