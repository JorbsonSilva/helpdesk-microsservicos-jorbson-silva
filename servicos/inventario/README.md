# Serviço de Inventário

Na raiz do repositório, configure `JWT_SEGREDO` no `.env` ou exporte a variável no shell. Use o mesmo valor, com pelo menos 32 caracteres, em Usuários e Inventário.

```bash
docker compose -f compose.servicos.yml up --build -d usuarios inventario
docker compose -f compose.servicos.yml exec -T inventario python -c "from urllib.request import urlopen; print(urlopen('http://127.0.0.1:8000/saude').read().decode())"
```

Inventário valida localmente o JWT e confirma a conta e o perfil atual em `GET /auth/eu` de Usuários pela rede Docker. Qualquer perfil autenticado pode listar e consultar ativos. Apenas técnicos e administradores podem cadastrar. Conta desativada recebe `401`. Falha na confirmação da conta recebe `503`. O Compose standalone permite iniciar e checar a saúde do processo isolado.

O SQLite fica no volume `dados_inventario`. O contêiner oferece `/ativos`, `/ativos/{id}` e `/saude` somente na rede Docker. Use `DADOS_EXEMPLO=0` para iniciar um banco novo sem ativos de demonstração.
