# Serviço de Usuários

Execute da raiz do repositório.

```bash
docker compose -f servicos/usuarios/compose.yml up --build -d
docker compose -f servicos/usuarios/compose.yml exec -T usuarios python -c "from urllib.request import urlopen; print(urlopen('http://127.0.0.1:8000/saude').read().decode())"
```

O serviço oferece `/auth/login`, `/auth/eu`, `/usuarios`, `/usuarios/{id}` e `/saude`. A porta 8000 é interna à rede Docker. O banco SQLite fica no volume `dados_usuarios` e armazena apenas usuários.

O Compose carrega o `.env` da raiz quando presente. Use `DADOS_EXEMPLO=0` para subir sem contas didáticas. Para integrar outros serviços, configure o mesmo `JWT_SEGREDO` com pelo menos 32 caracteres em todos os validadores. Na execução isolada, a configuração herdada gera um segredo temporário se o valor estiver ausente ou for curto.

O [Inventário](../inventario/README.md) valida os tokens emitidos por este serviço usando esse segredo compartilhado.

A imagem reutiliza os módulos de autenticação e usuários do repositório. A tela e as outras rotas continuam disponíveis no Compose original durante a migração.
