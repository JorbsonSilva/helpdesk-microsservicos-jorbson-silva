from collections.abc import Callable
from functools import partial

from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

from app.auth.identidade import Identidade
from app.chamados import servico
from app.chamados.esquemas import (
    Atribuicao, ChamadoCriar, ChamadoSaida, ComentarioCriar, ComentarioSaida, MudancaStatus, Painel, Status,
)
from app.database import get_db


def criar_router(
    usuario_atual: Callable,
    *,
    conferir_ativo: Callable[[Request, int], None] | None = None,
    conferir_tecnico: Callable[[Request, int], None] | None = None,
) -> APIRouter:
    router = APIRouter(prefix="/chamados", tags=["Chamados"])

    @router.post("", response_model=ChamadoSaida, status_code=201)
    def abrir_chamado(
        dados: ChamadoCriar,
        request: Request,
        usuario: Identidade = Depends(usuario_atual),
        db: Session = Depends(get_db),
    ):
        consulta = partial(conferir_ativo, request) if conferir_ativo is not None else None
        return servico.abrir(db, dados, usuario, conferir_ativo=consulta)

    @router.get("", response_model=list[ChamadoSaida])
    def listar_chamados(status: Status | None = None, tecnico_id: int | None = None,
                        usuario: Identidade = Depends(usuario_atual), db: Session = Depends(get_db)):
        return servico.listar(db, usuario, status, tecnico_id)

    @router.get("/painel", response_model=Painel)
    def painel(usuario: Identidade = Depends(usuario_atual), db: Session = Depends(get_db)):
        return servico.painel(db, usuario)

    @router.get("/{chamado_id}", response_model=ChamadoSaida)
    def obter_chamado(chamado_id: int, usuario: Identidade = Depends(usuario_atual), db: Session = Depends(get_db)):
        return servico.obter(db, chamado_id, usuario)

    @router.patch("/{chamado_id}/atribuir", response_model=ChamadoSaida)
    def atribuir_chamado(
        chamado_id: int,
        dados: Atribuicao,
        request: Request,
        usuario: Identidade = Depends(usuario_atual),
        db: Session = Depends(get_db),
    ):
        consulta = partial(conferir_tecnico, request) if conferir_tecnico is not None else None
        return servico.atribuir(db, chamado_id, dados.tecnico_id, usuario, conferir_tecnico=consulta)

    @router.patch("/{chamado_id}/status", response_model=ChamadoSaida)
    def mudar_status(chamado_id: int, dados: MudancaStatus, usuario: Identidade = Depends(usuario_atual), db: Session = Depends(get_db)):
        return servico.mudar_status(db, chamado_id, dados.status, usuario)

    @router.post("/{chamado_id}/comentarios", response_model=ComentarioSaida, status_code=201)
    def comentar(chamado_id: int, dados: ComentarioCriar, usuario: Identidade = Depends(usuario_atual), db: Session = Depends(get_db)):
        return servico.comentar(db, chamado_id, dados, usuario)

    return router
