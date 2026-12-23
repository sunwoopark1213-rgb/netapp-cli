"""로그인 처리. 기본 계정: admin / qwer1234 (PBKDF2 해시로 저장).

비밀번호를 바꾸려면:
    python -m ontap_sim.auth 새비밀번호
출력된 (salt, hash) 튜플을 USERS 에 붙여넣으세요.
"""
from __future__ import annotations

import getpass
import hashlib
import hmac
import sys

ITERATIONS = 120_000

# user -> (salt_hex, pbkdf2_sha256_hex)
USERS = {
    "admin": ("a1b2c3d4e5f60718", "9d05d389797f7258468c777e52199ec90b8018a5e0abbd1150ed5228638da1bd"),
}

BANNER = [
    "******************************************************",
    "* This is a serial console session. Output from this *",
    "* session is mirrored on the SP console session.     *",
    "******************************************************",
]


def make_hash(password: str, salt_hex: str) -> str:
    return hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt_hex),
                               ITERATIONS).hex()


def verify(user: str, password: str) -> bool:
    rec = USERS.get(user)
    salt, expected = rec if rec else ("00" * 8, "0" * 64)   # 없는 계정도 같은 연산 수행
    ok = hmac.compare_digest(make_hash(password, salt), expected)
    return bool(rec) and ok


def login(state, logger, input_fn=input, getpass_fn=getpass.getpass):
    """성공하면 사용자 이름, Ctrl+C / Ctrl+D 로 중단하면 None."""
    while True:
        try:
            user = input_fn("login: ").strip()
            if not user:
                continue
            logger.write(f"login: {user}")
            password = getpass_fn("Password: ")
            logger.write("Password:")
        except (EOFError, KeyboardInterrupt):
            print()
            return None
        if verify(user, password):
            for line in BANNER:
                print(line)
                logger.write(line)
            print()
            return user
        print("\nLogin incorrect\n")
        logger.write("\nLogin incorrect\n")
        state.add_event(state.nodes[-1], "ALERT", "security.invalid.login",
                        f"Failed to authenticate login attempt to Vserver: "
                        f"{state.cluster_name}, username: {user}, application: console.")
        state.save()


if __name__ == "__main__":
    import os
    if len(sys.argv) != 2:
        sys.exit("usage: python -m ontap_sim.auth <password>")
    salt = os.urandom(8).hex()
    print(f'("{salt}", "{make_hash(sys.argv[1], salt)}")')
