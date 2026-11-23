"""Entrada HTTP e interface web do HelpDesk distribuído."""
from asyncio import gather
from contextlib import asynccontextmanager
from pathlib import Path

import httpx
from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.openapi.docs import get_swagger_ui_html
from fastapi.responses import FileResponse, JSONResponse

from app.config import DOCS_ATIVA, TAMANHO_MAXIMO_REQUISICAO
from app.seguranca_http import CabecalhosDeSeguranca

WEB = Path(__file__).with_name("web")
ARQUIVOS = {"": "index.html", "app.js": "app.js", "estilo.css": "estilo.css"}
SERVICOS = {nome: httpx.URL(f"http://{nome}:8000") for nome in ("usuarios", "inventario", "chamados")}
ROTAS = {
    "/auth": "usuarios", "/usuarios": "usuarios", "/ativos": "inventario",
    "/chamados": "chamados", "/notificacoes": "chamados",
}
HOP_BY_HOP = {
    "connection", "keep-alive", "proxy-authenticate", "proxy-authorization",
    "proxy-connection", "te", "trailer", "transfer-encoding", "upgrade",
}


@asynccontextmanager
async def ciclo_de_vida(app: FastAPI):
    async with httpx.AsyncClient(timeout=httpx.Timeout(5.0, connect=2.0), trust_env=False) as cliente:
        app.state.cliente = cliente
        yield


app = FastAPI(lifespan=ciclo_de_vida, docs_url=None, redoc_url=None, openapi_url=None)
app.add_middleware(CabecalhosDeSeguranca)


def cabecalhos_repassados(cabecalhos, excluidos: set[str]) -> list[tuple[str, str]]:
    campos_conexao = {campo.strip().lower() for campo in cabecalhos.get("connection", "").split(",")}
    bloqueados = HOP_BY_HOP | campos_conexao | excluidos
    itens = cabecalhos.multi_items() if isinstance(cabecalhos, httpx.Headers) else cabecalhos.items()
    return [(nome, valor) for nome, valor in itens if nome.lower() not in bloqueados]


async def corpo_limitado(request: Request) -> bytes:
    corpo = bytearray()
    async for trecho in request.stream():
        if len(corpo) + len(trecho) > TAMANHO_MAXIMO_REQUISICAO:
            raise HTTPException(413, "Requisição grande demais.")
        corpo.extend(trecho)
    return bytes(corpo)


async def consultar_servicos(request: Request, caminho: str) -> dict:
    async def consultar(nome, url):
        try:
            resposta = await request.app.state.cliente.get(url.copy_with(path=caminho))
            resposta.raise_for_status()
            return nome, resposta.json()
        except (httpx.HTTPError, ValueError):
            return nome, None

    return dict(await gather(*(consultar(nome, url) for nome, url in SERVICOS.items())))


@app.get("/saude")
async def saude(request: Request):
    respostas = await consultar_servicos(request, "/saude")
    estados = {nome: "ok" if valor == {"status": "ok"} else "indisponivel" for nome, valor in respostas.items()}
    saudavel = all(estado == "ok" for estado in estados.values())
    return JSONResponse(
        {"status": "ok" if saudavel else "degradado", "servicos": estados},
        status_code=200 if saudavel else 503,
    )


if DOCS_ATIVA:
    @app.get("/docs")
    async def docs():
        return get_swagger_ui_html(openapi_url="/openapi.json", title="HelpDesk TI — API")

    @app.get("/openapi.json")
    async def openapi(request: Request):
        esquemas = await consultar_servicos(request, "/openapi.json")
        caminhos = {}
        componentes = {}
        for esquema in esquemas.values():
            if not isinstance(esquema, dict):
                raise HTTPException(503, "Documentação dos serviços temporariamente indisponível.")
            caminhos.update(esquema.get("paths", {}))
            for grupo, itens in esquema.get("components", {}).items():
                componentes.setdefault(grupo, {}).update(itens)
        return {
            "openapi": "3.1.0",
            "info": {"title": "HelpDesk TI", "version": "2.0.0"},
            "paths": caminhos,
            "components": componentes,
        }


@app.api_route("/{caminho:path}", methods=["GET", "HEAD", "POST", "PATCH", "PUT", "DELETE", "OPTIONS"])
async def encaminhar(caminho: str, request: Request):
    if caminho in ARQUIVOS and request.method in ("GET", "HEAD"):
        return FileResponse(WEB / ARQUIVOS[caminho])

    prefixo = "/" + caminho.split("/", 1)[0]
    servico = ROTAS.get(prefixo)
    if servico is None:
        raise HTTPException(404, "Not Found")

    destino = SERVICOS[servico].copy_with(path=request.url.path, query=request.scope["query_string"] or None)
    cabecalhos = cabecalhos_repassados(request.headers, {
        "host", "content-length", "forwarded", "x-real-ip", "x-forwarded-for",
        "x-forwarded-host", "x-forwarded-port", "x-forwarded-proto",
    })
    if request.client:
        cabecalhos.append(("X-Forwarded-For", request.client.host))
    corpo = await corpo_limitado(request)

    try:
        resposta = await request.app.state.cliente.request(
            request.method, destino, headers=cabecalhos, content=corpo or None,
        )
    except httpx.HTTPError:
        raise HTTPException(503, f"Serviço de {servico} temporariamente indisponível.") from None

    cabecalhos = cabecalhos_repassados(resposta.headers, {"content-length", "content-encoding", "location"})
    if "location" in resposta.headers:
        local = httpx.URL(resposta.headers["location"])
        valor = local.raw_path.decode("ascii") if local.host == destino.host else resposta.headers["location"]
        cabecalhos.append(("location", valor))
    retorno = Response(resposta.content, status_code=resposta.status_code)
    retorno.raw_headers.extend((nome.lower().encode("latin-1"), valor.encode("latin-1")) for nome, valor in cabecalhos)
    return retorno
