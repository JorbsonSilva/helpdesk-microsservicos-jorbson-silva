from app.auth.dependencias import usuario_atual
from app.chamados.api import criar_router

router = criar_router(usuario_atual)
