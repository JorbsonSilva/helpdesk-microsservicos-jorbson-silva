from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.database import get_db
from app.inventario import servico
from app.inventario.esquemas import AtivoCriar, AtivoSaida


def criar_router(usuario_atual, exigir_equipe) -> APIRouter:
    router = APIRouter(prefix="/ativos", tags=["Inventário"])

    @router.post("", response_model=AtivoSaida, status_code=201, dependencies=[Depends(exigir_equipe)])
    def criar_ativo(dados: AtivoCriar, db: Session = Depends(get_db)):
        return servico.criar(db, dados)

    @router.get("", response_model=list[AtivoSaida], dependencies=[Depends(usuario_atual)])
    def listar_ativos(setor: str | None = Query(None, max_length=80), db: Session = Depends(get_db)):
        return servico.listar(db, setor)

    @router.get("/{ativo_id}", response_model=AtivoSaida, dependencies=[Depends(usuario_atual)])
    def obter_ativo(ativo_id: int, db: Session = Depends(get_db)):
        return servico.obter(db, ativo_id)

    return router
