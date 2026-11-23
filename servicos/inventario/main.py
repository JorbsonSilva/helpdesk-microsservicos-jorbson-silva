"""Ponto de entrada independente do Inventário."""
import os
from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.auth.identidade import TIMEOUT_IDENTIDADE, exigir_perfil, usuario_atual
from app.config import DOCS_ATIVA
from app.database import Base, SessionLocal, engine
from app.erros import NaoEncontrado, RegraDeNegocio
from app.inventario.api import criar_router
from app.inventario.modelos import Ativo
from app.seguranca_http import CabecalhosDeSeguranca

ATIVOS_EXEMPLO = (
    ("PAT-0001", "computador", "Desktop Dell OptiPlex", "Financeiro"),
    ("PAT-0002", "impressora", "Impressora HP LaserJet", "RH"),
    ("PAT-0003", "notebook", "Notebook Lenovo ThinkPad", "TI"),
)


@asynccontextmanager
async def ciclo_de_vida(app: FastAPI):
    if len(os.getenv("JWT_SEGREDO", "")) < 32:
        raise RuntimeError("Configure JWT_SEGREDO com pelo menos 32 caracteres, igual ao de Usuários.")
    Base.metadata.create_all(engine)
    if os.getenv("DADOS_EXEMPLO", "1") == "1":
        with SessionLocal.begin() as db:
            if db.scalar(select(Ativo.id).limit(1)) is None:
                db.add_all(
                    Ativo(patrimonio=patrimonio, tipo=tipo, descricao=descricao, setor=setor)
                    for patrimonio, tipo, descricao, setor in ATIVOS_EXEMPLO
                )
    with httpx.Client(timeout=TIMEOUT_IDENTIDADE, trust_env=False) as cliente:
        app.state.cliente = cliente
        yield


app = FastAPI(
    title="HelpDesk TI — Inventário",
    version="2.0.0",
    lifespan=ciclo_de_vida,
    docs_url="/docs" if DOCS_ATIVA else None,
    redoc_url=None,
    openapi_url="/openapi.json" if DOCS_ATIVA else None,
)
app.add_middleware(CabecalhosDeSeguranca)
app.include_router(criar_router(usuario_atual, exigir_perfil("tecnico", "admin")))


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
