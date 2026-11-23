"""Criação e validação dos tokens JWT."""
from datetime import datetime, timedelta, timezone

import jwt

from app.config import JWT_ALGORITMO, JWT_EMISSOR, JWT_SEGREDO, TOKEN_MINUTOS


class TokenInvalido(Exception):
    pass


def criar(usuario_id: int, perfil: str) -> tuple[str, datetime]:
    agora = datetime.now(timezone.utc)
    expira = agora + timedelta(minutes=TOKEN_MINUTOS)
    dados = {"sub": str(usuario_id), "perfil": perfil, "iat": agora, "exp": expira, "iss": JWT_EMISSOR}
    return jwt.encode(dados, JWT_SEGREDO, algorithm=JWT_ALGORITMO), expira


def ler(token: str) -> int:
    """Devolve o id do usuário do token, ou lança TokenInvalido."""
    return int(ler_dados(token)["sub"])


def ler_dados(token: str) -> dict:
    """Valida a assinatura e as claims comuns antes de devolver o conteúdo."""
    try:
        dados = jwt.decode(
            token, JWT_SEGREDO, algorithms=[JWT_ALGORITMO], issuer=JWT_EMISSOR,
            options={"require": ["exp", "iat", "sub", "iss"]},
        )
        int(dados["sub"])
        return dados
    except (jwt.PyJWTError, ValueError) as erro:
        raise TokenInvalido() from erro
