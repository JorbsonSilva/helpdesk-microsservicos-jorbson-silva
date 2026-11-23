from app.auth.dependencias import exigir_perfil, usuario_atual
from app.inventario.api import criar_router

router = criar_router(usuario_atual, exigir_perfil("tecnico", "admin"))
