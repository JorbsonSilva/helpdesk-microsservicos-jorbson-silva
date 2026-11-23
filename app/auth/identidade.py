"""Validação de JWT e confirmação da conta pela API de Usuários."""
import os
from dataclasses import dataclass

from fastapi import Depends, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.auth import tokens

esquema = HTTPBearer(auto_error=False)
PERFIS = ("solicitante", "tecnico", "admin")
USUARIOS_URL = os.getenv("USUARIOS_URL", "http://usuarios:8000").rstrip("/")
TIMEOUT_IDENTIDADE = 2.0


@dataclass(frozen=True)
class Identidade:
    id: int
    perfil: str


def nao_autenticado() -> HTTPException:
    return HTTPException(
        status_code=401, detail="Faça login para continuar.", headers={"WWW-Authenticate": "Bearer"},
    )


def usuario_atual(
    request: Request, credenciais: HTTPAuthorizationCredentials | None = Depends(esquema),
) -> Identidade:
    import httpx  # Usado apenas na implantação distribuída.

    try:
        if credenciais is None:
            raise tokens.TokenInvalido()
        dados = tokens.ler_dados(credenciais.credentials)
        usuario_id = int(dados["sub"])
        if usuario_id <= 0 or dados.get("perfil") not in PERFIS:
            raise tokens.TokenInvalido()
    except tokens.TokenInvalido:
        raise nao_autenticado() from None

    try:
        resposta = request.app.state.cliente.get(
            f"{USUARIOS_URL}/auth/eu",
            headers={"Authorization": request.headers["Authorization"]},
            timeout=TIMEOUT_IDENTIDADE,
        )
        if resposta.status_code == 401:
            raise nao_autenticado()
        resposta.raise_for_status()
        conta = resposta.json()
        if (
            not isinstance(conta, dict)
            or type(conta.get("id")) is not int
            or conta["id"] != usuario_id
            or conta.get("perfil") not in PERFIS
        ):
            raise ValueError("Resposta de identidade inconsistente.")
        return Identidade(usuario_id, conta["perfil"])
    except (httpx.HTTPError, ValueError):
        raise HTTPException(503, "Não foi possível confirmar a conta em Usuários.") from None


def exigir_perfil(*perfis: str):
    def verificar(usuario: Identidade = Depends(usuario_atual)) -> Identidade:
        if usuario.perfil not in perfis:
            raise HTTPException(status_code=403, detail="Você não tem permissão para esta ação.")
        return usuario

    return verificar
