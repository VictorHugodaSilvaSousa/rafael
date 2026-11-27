"""Primitivas para segredos gerados localmente (tokens de sessão, login, aprovação).

Só guardamos **hashes** de tokens. Os tokens têm 256 bits aleatórios, então SHA-256 sem sal
é suficiente: não há espaço para força bruta, ao contrário de senhas escolhidas por humanos.
"""

from __future__ import annotations

import hashlib
import hmac
import secrets

TOKEN_BYTES = 32


def generate_token() -> str:
    return secrets.token_urlsafe(TOKEN_BYTES)


def hash_token(token: str) -> str:
    return "sha256:" + hashlib.sha256(token.encode("utf-8")).hexdigest()


def verify_token(candidate: str, expected_hash: str) -> bool:
    return hmac.compare_digest(hash_token(candidate), expected_hash)
