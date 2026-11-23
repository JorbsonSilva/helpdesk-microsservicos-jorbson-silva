"""Ponto de entrada independente para autenticação e usuários."""
import os
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from sqlalchemy.exc import IntegrityError

from app.auth.rotas import router as auth_router
from app.auth.senhas import gerar_hash
from app.config import DOCS_ATIVA
from app.database import Base, SessionLocal, engine
from app.erros import NaoEncontrado, RegraDeNegocio
from app.seguranca_http import CabecalhosDeSeguranca
from app.usuarios import servico
from app.usuarios.esquemas import UsuarioCriar
from app.usuarios.modelos import Usuario
from app.usuarios.rotas import router as usuarios_router

CONTAS_EXEMPLO = (
    ("Admin TI", "admin@empresa.com", "admin"),
    ("Ana Souza", "ana@empresa.com", "solicitante"),
    ("Bruno Lima", "bruno@empresa.com", "solicitante"),
    ("Carla Dias", "carla@empresa.com", "tecnico"),
    ("Diego Rocha", "diego@empresa.com", "tecnico"),
)


@asynccontextmanager
async def ciclo_de_vida(app: FastAPI):
    Base.metadata.create_all(engine)
    if os.getenv("DADOS_EXEMPLO", "1") == "1":
        with SessionLocal.begin() as db:
            if not servico.listar(db):
                senha = os.getenv("SENHA_EXEMPLO", "Helpdesk2026")
                for nome, email, perfil in CONTAS_EXEMPLO:
                    conta = UsuarioCriar(nome=nome, email=email, perfil=perfil, senha=senha)
                    db.add(Usuario(nome=conta.nome, email=conta.email, perfil=conta.perfil,
                                   senha_hash=gerar_hash(conta.senha)))
    yield


app = FastAPI(
    title="HelpDesk TI — Usuários",
    version="2.0.0",
    lifespan=ciclo_de_vida,
    docs_url="/docs" if DOCS_ATIVA else None,
    redoc_url=None,
    openapi_url="/openapi.json" if DOCS_ATIVA else None,
)
app.add_middleware(CabecalhosDeSeguranca)
app.include_router(auth_router)
app.include_router(usuarios_router)


@app.exception_handler(NaoEncontrado)
async def tratar_nao_encontrado(request: Request, erro: NaoEncontrado):
    return JSONResponse(status_code=404, content={"detail": str(erro)})


@app.exception_handler(RegraDeNegocio)
async def tratar_regra(request: Request, erro: RegraDeNegocio):
    return JSONResponse(status_code=422, content={"detail": str(erro)})


@app.exception_handler(IntegrityError)
async def tratar_conflito(request: Request, erro: IntegrityError):
    return JSONResponse(status_code=409, content={"detail": "O registro conflita com outro já existente."})


@app.get("/saude", tags=["Saúde"])
def saude():
    return {"status": "ok"}
