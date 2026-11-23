"""Aplicação independente de Chamados e Notificações."""
import os
from contextlib import asynccontextmanager

import httpx
from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.auth.identidade import PERFIS, USUARIOS_URL, Identidade, nao_autenticado, usuario_atual
from app.chamados.api import criar_router
from app.config import CHAMADOS_ISOLADO, DOCS_ATIVA
from app.database import Base, engine, get_db
from app.erros import NaoEncontrado, RegraDeNegocio, SemPermissao
from app.notificacoes import servico as notificacoes
from app.notificacoes.esquemas import NotificacaoSaida
from app.seguranca_http import CabecalhosDeSeguranca

INVENTARIO_URL = os.getenv("INVENTARIO_URL", "http://inventario:8000").rstrip("/")
TIMEOUT_HTTP = 2.0


@asynccontextmanager
async def ciclo_de_vida(app: FastAPI):
    if not CHAMADOS_ISOLADO:
        raise RuntimeError("Configure CHAMADOS_ISOLADO=1 para iniciar o banco exclusivo de Chamados.")
    if len(os.getenv("JWT_SEGREDO", "")) < 32:
        raise RuntimeError("Configure JWT_SEGREDO com pelo menos 32 caracteres, igual ao de Usuários.")
    Base.metadata.create_all(engine)
    with httpx.Client(timeout=TIMEOUT_HTTP, trust_env=False) as cliente:
        app.state.cliente = cliente
        yield


def consultar(request: Request, url: str, servico: str, recurso: str, identificador: int) -> dict:
    try:
        resposta = request.app.state.cliente.get(url, headers={"Authorization": request.headers["Authorization"]})
        if resposta.status_code == 401:
            raise nao_autenticado()
        if resposta.status_code == 404:
            raise NaoEncontrado(f"{recurso} {identificador} não encontrado.")
        resposta.raise_for_status()
        dados = resposta.json()
        if not isinstance(dados, dict) or type(dados.get("id")) is not int or dados["id"] != identificador:
            raise ValueError("Identificador inesperado na resposta.")
        return dados
    except (httpx.HTTPError, ValueError):
        raise HTTPException(503, f"Serviço de {servico} temporariamente indisponível.") from None


def conferir_ativo(request: Request, ativo_id: int) -> None:
    consultar(request, f"{INVENTARIO_URL}/ativos/{ativo_id}", "Inventário", "Ativo", ativo_id)


def conferir_tecnico(request: Request, tecnico_id: int) -> None:
    dados = consultar(request, f"{USUARIOS_URL}/usuarios/{tecnico_id}", "Usuários", "Usuário", tecnico_id)
    perfil = dados.get("perfil")
    if perfil not in PERFIS:
        raise HTTPException(503, "Serviço de Usuários temporariamente indisponível.")
    if perfil != "tecnico":
        raise RegraDeNegocio(f"Usuário {tecnico_id} não é técnico.")


app = FastAPI(
    title="HelpDesk TI — Chamados",
    version="2.0.0",
    lifespan=ciclo_de_vida,
    docs_url="/docs" if DOCS_ATIVA else None,
    redoc_url=None,
    openapi_url="/openapi.json" if DOCS_ATIVA else None,
)
app.add_middleware(CabecalhosDeSeguranca)
app.include_router(criar_router(usuario_atual, conferir_ativo=conferir_ativo, conferir_tecnico=conferir_tecnico))


@app.exception_handler(NaoEncontrado)
async def tratar_nao_encontrado(request: Request, erro: NaoEncontrado):
    return JSONResponse(status_code=404, content={"detail": str(erro)})


@app.exception_handler(RegraDeNegocio)
async def tratar_regra(request: Request, erro: RegraDeNegocio):
    return JSONResponse(status_code=422, content={"detail": str(erro)})


@app.exception_handler(SemPermissao)
async def tratar_sem_permissao(request: Request, erro: SemPermissao):
    return JSONResponse(status_code=403, content={"detail": str(erro)})


@app.exception_handler(IntegrityError)
async def tratar_conflito(request: Request, erro: IntegrityError):
    return JSONResponse(status_code=409, content={"detail": "O registro conflita com outro já existente."})


@app.get("/notificacoes", tags=["Notificações"], response_model=list[NotificacaoSaida])
def minhas_notificacoes(usuario: Identidade = Depends(usuario_atual), db: Session = Depends(get_db)):
    return notificacoes.listar(db, usuario.id)


@app.get("/saude", tags=["Saúde"])
def saude():
    return {"status": "ok"}
