# HelpDesk TI

**Vídeo de apresentação:** https://drive.google.com/file/d/1HaIPjRNewaKv3vT9fc3MNZsMpih037xt/view?usp=sharing.

Sistema de chamados de TI (no estilo de um GLPI simplificado), feito em **Python + FastAPI**.
A aplicação original é a base monolítica da atividade de **Arquitetura de Software**.
O [desafio](DESAFIO.md) é migrá-la para microsserviços preservando suas funcionalidades.

## Arquitetura distribuída

O API Gateway FastAPI serve a interface e é o único contêiner com porta publicada. Inventário e Chamados validam o JWT e confirmam a conta e o perfil atual em `GET /auth/eu` de Usuários. Contas desativadas recebem `401`. Se Usuários estiver indisponível, as operações protegidas retornam `503`. Chamados consulta técnico e equipamento por HTTP, com timeout, e mantém comentários e notificações no próprio banco.

```mermaid
flowchart LR
    Tela[Navegador] --> Gateway[API Gateway :8000]
    Gateway --> Usuarios[Usuários]
    Gateway --> Inventario[Inventário]
    Gateway --> Chamados[Chamados e Notificações]
    Inventario -->|HTTP: confirma conta| Usuarios
    Chamados -->|HTTP| Usuarios
    Chamados -->|HTTP| Inventario
    Usuarios --> DBU[(SQLite Usuários)]
    Inventario --> DBI[(SQLite Inventário)]
    Chamados --> DBC[(SQLite Chamados)]
```

## Telas do monólito de referência

![Demonstração: entrar, abrir, atribuir, resolver e fechar um chamado](docs/demo.gif)

| Login | Painel do técnico | Chamado resolvido |
|---|---|---|
| ![Login](docs/01-login.png) | ![Painel](docs/02-painel.png) | ![Chamado resolvido](docs/03-chamado-resolvido.png) |

## O que o sistema faz

- **Login** com e-mail e senha; cada pessoa vê e faz só o que o seu perfil permite.
- Cadastra **usuários** e **equipamentos** (inventário de TI).
- **Abre chamados** com prioridade e calcula o prazo de atendimento (SLA): crítica 4 h, alta 8 h, média 24 h, baixa 72 h.
- **Atribui** chamados a técnicos, controla o **status** e aceita **comentários**.
- Registra **notificações** quando um chamado é aberto, atribuído ou resolvido.
- Mostra um **painel** com totais por status e chamados atrasados.

### Perfis e permissões

| Ação | Solicitante | Técnico | Administrador |
|---|:-:|:-:|:-:|
| Abrir chamado | ✅ | ✅ | ✅ |
| Ver chamados | só os seus | todos | todos |
| Comentar | nos seus | todos | todos |
| Atribuir e resolver | ❌ | ✅ | ✅ |
| Fechar ou reabrir um chamado resolvido | os seus | ✅ | ✅ |
| Cadastrar equipamentos | ❌ | ✅ | ✅ |
| Cadastrar usuários | ❌ | ❌ | ✅ |

## Como rodar

**Com Docker**

Copie `.env.example` para `.env` e defina em `JWT_SEGREDO` um valor aleatório de pelo menos 32 caracteres. O mesmo segredo é distribuído aos três serviços.

```bash
docker compose up --build
```

Para iniciar em segundo plano e aguardar as verificações de saúde, use `docker compose up --build -d --wait`. Consulte o estado dos contêineres com `docker compose ps`.

**Monólito de referência**

Para subir o monólito com Docker, use `docker compose -f compose.monolito.yml up --build` com a porta 8000 livre.

Sem Docker, use Python 3.11 ou mais novo.

```bash
pip install -r requirements-dev.txt
uvicorn app.main:app --reload
```

Depois abra:

- Tela do HelpDesk: http://localhost:8000
- Documentação da API (Swagger): http://localhost:8000/docs (clique em **Authorize** e cole o token do login)

### Contas de acesso

Não é preciso criar conta: o sistema já começa com estes usuários.
Todos usam a senha **`Helpdesk2026`**.

| E-mail | Perfil | O que pode fazer |
|---|---|---|
| `admin@empresa.com` | Administrador | Tudo, inclusive cadastrar usuários |
| `carla@empresa.com` | Técnica | Ver todos os chamados, atribuir, resolver e cadastrar equipamentos |
| `diego@empresa.com` | Técnico | O mesmo que a Carla |
| `ana@empresa.com` | Solicitante | Abrir chamados e ver só os próprios |
| `bruno@empresa.com` | Solicitante | O mesmo que a Ana |

Dicas:

- Para testar o fluxo completo (abrir, atribuir, resolver e fechar), entre como **Carla**.
- Para testar as permissões, entre como **Ana**: ela não vê os chamados do Bruno.
- Para trocar a senha de todas as contas, defina `SENHA_EXEMPLO` no arquivo `.env`.
- As contas só são criadas quando o sistema sobe com `DADOS_EXEMPLO=1` (o padrão), e só na primeira vez, com o banco vazio.
- Em uma instalação distribuída nova, o SQLite de Chamados começa vazio. Crie os chamados de demonstração pela interface.

> Estas contas têm senha conhecida e servem só para aula. Em produção, use `DADOS_EXEMPLO=0`.

### Configuração

Copie `.env.example` para `.env` e ajuste. O principal é o `JWT_SEGREDO`, que assina os logins.
O arquivo `.env` nunca deve ir para o GitHub (ele já está no `.gitignore`).

## Testes

A suíte distribuída usa Python 3.12 e Docker Compose. Ela sobe um projeto com segredo, porta e volumes descartáveis e testa as APIs pelo Gateway e pela rede interna.

```bash
python3 -B tests/distribuido.py
```

Os 36 testes originais exercitam o monólito.

```bash
python -m pip install -r requirements-dev.txt
pytest -q
```

Os 36 casos incluem login, expiração de token, bloqueio de tentativas, permissões por perfil, campos extras e limites de tamanho.

## Verificações de saúde

Usuários, Inventário e Chamados oferecem `GET /saude` na rede interna. Cada um retorna `200` com `{"status":"ok"}` quando seu processo responde. Essas rotas verificam o processo, sem consultar o banco ou outro serviço.

O Gateway agrega os três estados em `http://127.0.0.1:8000/saude`. Retorna `200` quando todos respondem e `503` com `status: degradado` quando algum fica indisponível. A resposta inclui apenas o estado e os nomes lógicos dos serviços. O Compose padrão usa essas rotas como health checks.

## Integração contínua

O workflow [Testes e segurança](.github/workflows/testes.yml) roda em pushes e pull requests com Python 3.12. O job do monólito executa `pytest -q` e `pip-audit`. O job distribuído executa `python -B tests/distribuido.py` com Docker Compose. A suíte gera seu próprio segredo e dispensa configuração de credenciais no GitHub. Uma falha de teste faz o job falhar.

As suítes foram validadas localmente. A primeira execução do workflow com a arquitetura distribuída no GitHub ainda está pendente.

## Segurança

Veja o que está protegido e o que fazer antes de usar em produção em [SECURITY.md](SECURITY.md).

## Arquitetura original do monólito

Uma aplicação, um banco e uma implantação. O código é dividido em **módulos**, e cada módulo
só usa a **porta pública** do outro (o arquivo `servico.py`).

```mermaid
flowchart TB
    Tela[Tela do HelpDesk] --> API
    subgraph API[Aplicação HelpDesk · um processo]
        Auth[auth]
        Usuarios[usuarios]
        Inventario[inventario]
        Chamados[chamados]
        Notificacoes[notificacoes]
        Auth -->|confere a senha| Usuarios
        Chamados -->|chamada de função| Usuarios
        Chamados -->|chamada de função| Inventario
        Chamados -->|chamada de função| Notificacoes
    end
    API --> BD[(Banco único)]
```

```
app/
├── main.py            # junta os módulos e sobe a aplicação
├── config.py          # configurações (variáveis de ambiente)
├── database.py        # conexão com o banco único
├── seguranca_http.py  # cabeçalhos de segurança e limite de tamanho
├── erros.py           # erros de negócio
├── dados_exemplo.py   # dados iniciais (só para aula)
├── web/               # tela: index.html, app.js, estilo.css
├── auth/              # senhas (scrypt), tokens JWT, login, limite de tentativas
├── usuarios/          # modelos, esquemas, repositorio, servico (público), rotas
├── inventario/
├── chamados/          # depende de usuarios, inventario e notificacoes
└── notificacoes/
```

Na arquitetura distribuída, Chamados consulta Usuários e Inventário por HTTP. As notificações são armazenadas no próprio serviço de Chamados.

## Rotas principais

Todas exigem login, exceto `/auth/login` e `/saude`.

| Método | Rota | O que faz | Quem pode |
|---|---|---|---|
| POST | `/auth/login` | Entra e recebe o token | Todos |
| GET | `/auth/eu` | Dados de quem está logado | Logado |
| POST | `/usuarios` | Cria usuário | Admin |
| GET | `/usuarios` | Lista usuários (sem e-mail) | Logado |
| POST / GET | `/ativos` | Cria e lista equipamentos | Técnico e admin / logado |
| POST | `/chamados` | Abre chamado em nome de quem está logado | Logado |
| GET | `/chamados` | Lista chamados | Logado (solicitante vê só os seus) |
| GET | `/chamados/painel` | Totais por status e atrasados | Logado |
| PATCH | `/chamados/{id}/atribuir` | Atribui a um técnico | Técnico e admin |
| PATCH | `/chamados/{id}/status` | Muda o status | Técnico e admin (solicitante: fechar ou reabrir) |
| POST | `/chamados/{id}/comentarios` | Comenta no chamado | Envolvidos |
| GET | `/notificacoes` | Minhas notificações | Logado |
