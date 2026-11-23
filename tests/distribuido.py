"""Execute explicitamente com python3 -B tests/distribuido.py."""
from datetime import datetime, timedelta
import json
import os
from pathlib import Path
import secrets
import subprocess
import tempfile
import time
import unittest
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen
from uuid import uuid4


ROOT = Path(__file__).resolve().parents[1]
SENHA = "SenhaAuditoria006"
SERVICOS = ("usuarios", "inventario", "chamados")
CHAMADO = {"titulo": "Chamado de integração", "descricao": "Validação do fluxo distribuído", "prioridade": "alta"}
ATIVO = {"patrimonio": "TESTE-006", "tipo": "notebook", "descricao": "Ativo de teste", "setor": "Testes"}

CONSULTAR_INTERNA = """
import json, sys
from urllib.error import HTTPError
from urllib.request import Request, urlopen
casos = json.load(sys.stdin)
resultados = []
for servico, rota, tokens in casos:
    for token in tokens:
        headers = {"Authorization": "Bearer " + token} if token else {}
        try:
            with urlopen(Request(f"http://{servico}:8000{rota}", headers=headers), timeout=8) as resposta:
                resultados.append(resposta.status)
        except HTTPError as erro:
            resultados.append(erro.code)
print(json.dumps(resultados))
"""


class ArquiteturaDistribuida(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.projeto = f"helpdesk-teste-{uuid4().hex[:10]}"
        cls.env = dict(os.environ, JWT_SEGREDO=secrets.token_urlsafe(48), DOCS="1", GATEWAY_PORTA="8000")
        original = [
            "docker", "compose", "--env-file", os.devnull, "-p", cls.projeto,
            "-f", str(ROOT / "docker-compose.yml"),
        ]
        dados = subprocess.check_output(
            [*original, "config", "--no-env-resolution", "--format", "json"],
            cwd=ROOT, env=cls.env, text=True,
        )
        config = json.loads(dados)
        for servico in SERVICOS:
            definicao = config["services"][servico]
            definicao.pop("env_file", None)
            definicao["environment"].update(DADOS_EXEMPLO="1", SENHA_EXEMPLO=SENHA)
        config["services"]["gateway"]["ports"][0].pop("published", None)

        pasta = tempfile.TemporaryDirectory(prefix="helpdesk-teste-")
        cls.addClassCleanup(pasta.cleanup)
        arquivo = Path(pasta.name) / "compose.json"
        arquivo.write_text(json.dumps(config), encoding="utf-8")
        arquivo.chmod(0o600)
        cls.comando = ["docker", "compose", "-p", cls.projeto, "-f", str(arquivo)]
        cls.addClassCleanup(cls.compose, "down", "--volumes")
        cls.compose("up", "--build", "-d", "--wait")
        cls.base = "http://" + cls.compose("port", "gateway", "8000", capturar=True).strip()
        cls.aguardar_prontidao()
        cls.logins = {nome: cls.login(f"{nome}@empresa.com") for nome in ("ana", "bruno", "carla", "admin")}
        cls.ativo = cls.http("/ativos", token=cls.token("ana"))[1][0]["id"]

    @classmethod
    def compose(cls, *args, capturar=False, entrada=None):
        return subprocess.run(
            [*cls.comando, *args], cwd=ROOT, env=cls.env, check=True, text=True,
            stdout=subprocess.PIPE if capturar else None, input=entrada, timeout=180,
        ).stdout

    @classmethod
    def interno(cls, servico, script, entrada=None):
        return json.loads(cls.compose(
            "exec", "-T", servico, "python", "-B", "-c", script,
            capturar=True, entrada=json.dumps(entrada),
        ))

    @classmethod
    def http(cls, rota, *, metodo="GET", token=None, dados=None):
        headers = {"Content-Type": "application/json"}
        if token:
            headers["Authorization"] = "Bearer " + token
        corpo = json.dumps(dados).encode() if dados is not None else None
        requisicao = Request(cls.base + rota, headers=headers, data=corpo, method=metodo)
        try:
            resposta = urlopen(requisicao, timeout=10)
        except HTTPError as erro:
            resposta = erro
        with resposta:
            return resposta.status, json.load(resposta)

    @classmethod
    def aguardar_prontidao(cls):
        limite = time.monotonic() + 25
        while time.monotonic() < limite:
            try:
                if cls.http("/saude")[0] == 200:
                    return
            except (URLError, ConnectionError, TimeoutError):
                pass
            time.sleep(0.3)
        raise RuntimeError("O Gateway não confirmou a saúde de todos os serviços.")

    @classmethod
    def login(cls, email):
        status, login = cls.http("/auth/login", metodo="POST", dados={"email": email, "senha": SENHA})
        if status != 200:
            raise AssertionError(f"Login de teste retornou {status}")
        return login

    @classmethod
    def token(cls, nome):
        return cls.logins[nome]["access_token"]

    def verificar(self, esperado, rota, **kwargs):
        status, dados = self.http(rota, **kwargs)
        self.assertEqual(status, esperado, f"{kwargs.get('metodo', 'GET')} {rota}")
        return dados

    def abrir(self, **campos):
        chamado = self.verificar(201, "/chamados", metodo="POST", token=self.token("ana"), dados=CHAMADO | campos)
        return f"/chamados/{chamado['id']}", chamado

    def criar_conta(self, email, perfil="solicitante"):
        return self.verificar(
            201, "/usuarios", metodo="POST", token=self.token("admin"),
            dados={"nome": "Conta de teste", "email": email, "perfil": perfil, "senha": SENHA},
        )

    def test_jwt_ausente_invalido_e_expirado_em_rotas_publicas_e_internas(self):
        expirado = self.interno("usuarios", """
import json, os, time, jwt
agora = int(time.time())
print(json.dumps(jwt.encode(
    {"iss": "helpdesk-ti", "sub": "2", "perfil": "solicitante", "iat": agora - 120, "exp": agora - 60},
    os.environ["JWT_SEGREDO"], algorithm="HS256",
)))
""")
        casos = (
            ("usuarios", "/auth/eu"), ("inventario", "/ativos"),
            ("chamados", "/chamados"), ("chamados", "/notificacoes"),
        )
        tokens = [None, "invalido", expirado, self.token("ana")]
        for _, rota in casos:
            for token, status in zip(tokens, (401, 401, 401, 200)):
                with self.subTest(rota=rota, status=status):
                    self.verificar(status, rota, token=token)
        respostas = self.interno(
            "gateway", CONSULTAR_INTERNA, [(servico, rota, tokens) for servico, rota in casos],
        )
        self.assertEqual(respostas, [401, 401, 401, 200] * len(casos))

    def test_conta_desativada_e_perfil_atual(self):
        conta = self.criar_conta("revogacao@empresa.com", "tecnico")
        token = self.login(conta["email"])["access_token"]
        self.verificar(200, "/ativos", token=token)
        self.interno("usuarios", """
import json, sqlite3, sys
with sqlite3.connect("/dados/usuarios.db") as db:
    db.execute("UPDATE usuarios SET perfil='solicitante' WHERE id=?", (json.load(sys.stdin),))
print("null")
""", conta["id"])
        self.verificar(403, "/ativos", metodo="POST", token=token, dados=ATIVO)
        self.interno("usuarios", """
import json, sqlite3, sys
with sqlite3.connect("/dados/usuarios.db") as db:
    db.execute("UPDATE usuarios SET ativo=0 WHERE id=?", (json.load(sys.stdin),))
print("null")
""", conta["id"])
        casos = [("usuarios", "/auth/eu"), ("inventario", "/ativos"), ("chamados", "/chamados"),
                 ("chamados", "/notificacoes")]
        for _, rota in casos:
            self.verificar(401, rota, token=token)
        self.assertEqual(self.interno("gateway", CONSULTAR_INTERNA, [(s, r, [token]) for s, r in casos]), [401] * 4)

    def test_perfis_e_fluxo_com_propagacao_de_authorization(self):
        ana, carla, admin = (self.token(n) for n in ("ana", "carla", "admin"))
        self.verificar(403, "/ativos", metodo="POST", token=ana, dados=ATIVO)
        ativo = self.verificar(201, "/ativos", metodo="POST", token=carla, dados=ATIVO)
        self.verificar(201, "/ativos", metodo="POST", token=admin, dados=ATIVO | {"patrimonio": "TESTE-ADM"})
        self.verificar(403, "/usuarios", metodo="POST", token=carla, dados={})
        conta = self.criar_conta("fluxo@empresa.com")
        self.assertNotIn("senha_hash", conta)
        caminho, chamado = self.abrir(ativo_id=ativo["id"])
        self.assertEqual(chamado["ativo_id"], ativo["id"])
        self.assertEqual(
            datetime.fromisoformat(chamado["prazo_sla"]) - datetime.fromisoformat(chamado["criado_em"]),
            timedelta(hours=8),
        )
        tecnico = self.logins["carla"]["usuario"]["id"]
        self.verificar(404, caminho, token=self.token("bruno"))
        self.verificar(404, caminho + "/comentarios", metodo="POST", token=self.token("bruno"), dados={"texto": "Teste"})
        self.verificar(403, caminho + "/atribuir", metodo="PATCH", token=ana, dados={"tecnico_id": tecnico})
        comentario = self.verificar(201, caminho + "/comentarios", metodo="POST", token=ana, dados={"texto": "Teste"})
        self.assertEqual(comentario["autor_id"], self.logins["ana"]["usuario"]["id"])
        atribuido = self.verificar(200, caminho + "/atribuir", metodo="PATCH", token=carla, dados={"tecnico_id": tecnico})
        self.assertEqual(atribuido["status"], "em_atendimento")
        for perfil, status in (("carla", "resolvido"), ("ana", "em_atendimento"), ("carla", "resolvido"), ("ana", "fechado")):
            atualizado = self.verificar(200, caminho + "/status", metodo="PATCH", token=self.token(perfil), dados={"status": status})
            self.assertEqual(atualizado["status"], status)
        self.assertGreaterEqual(self.verificar(200, "/chamados/painel", token=ana)["por_status"]["fechado"], 1)
        avisos = self.verificar(200, "/notificacoes", token=ana)
        self.assertTrue({"ChamadoAberto", "ChamadoResolvido"} <= {aviso["tipo"] for aviso in avisos})

    def test_indisponibilidade_de_usuarios_bloqueia_e_preserva_dados(self):
        caminho, anterior = self.abrir()
        token = self.token("ana")
        total = self.verificar(200, "/chamados/painel", token=token)["total"]
        self.compose("stop", "usuarios")
        try:
            self.assertEqual(self.verificar(503, "/saude"), {
                "status": "degradado",
                "servicos": {"usuarios": "indisponivel", "inventario": "ok", "chamados": "ok"},
            })
            locais = [(servico, "/saude", [None]) for servico in ("inventario", "chamados")]
            self.assertEqual(self.interno("gateway", CONSULTAR_INTERNA, locais), [200, 200])
            self.verificar(503, "/ativos", token=token)
            self.verificar(503, caminho, token=token)
            self.verificar(503, "/chamados", metodo="POST", token=token, dados=CHAMADO)
            self.verificar(401, "/chamados")
            casos = [("inventario", "/ativos", [token]), ("chamados", caminho, [token])]
            self.assertEqual(self.interno("gateway", CONSULTAR_INTERNA, casos), [503, 503])
        finally:
            self.compose("start", "usuarios")
            self.aguardar_prontidao()
        self.assertEqual(self.verificar(200, caminho, token=token), anterior)
        self.assertEqual(self.verificar(200, "/chamados/painel", token=token)["total"], total)
        self.verificar(200, "/ativos", token=token)

    def test_indisponibilidade_de_inventario_sem_gravacao_e_recuperacao(self):
        token = self.token("ana")
        total = self.verificar(200, "/chamados/painel", token=token)["total"]
        self.compose("stop", "inventario")
        try:
            self.assertEqual(self.verificar(503, "/saude"), {
                "status": "degradado",
                "servicos": {"usuarios": "ok", "inventario": "indisponivel", "chamados": "ok"},
            })
            self.verificar(200, "/usuarios", token=token)
            self.verificar(200, "/chamados", token=token)
            self.verificar(503, "/chamados", metodo="POST", token=token, dados=CHAMADO | {"ativo_id": self.ativo})
            self.assertEqual(self.verificar(200, "/chamados/painel", token=token)["total"], total)
            caminho, _ = self.abrir()
        finally:
            self.compose("start", "inventario")
            self.aguardar_prontidao()
        self.verificar(200, caminho, token=token)
        self.verificar(200, f"/ativos/{self.ativo}", token=token)
        self.abrir(ativo_id=self.ativo)

    def test_timeout_de_usuarios_e_inventario(self):
        token = self.token("ana")
        total = self.verificar(200, "/chamados/painel", token=token)["total"]
        for servico, nome, campos in (("usuarios", "Usuários", {}), ("inventario", "Inventário", {"ativo_id": self.ativo})):
            with self.subTest(servico=servico):
                self.compose("pause", servico)
                try:
                    inicio = time.monotonic()
                    erro = self.verificar(503, "/chamados", metodo="POST", token=token, dados=CHAMADO | campos)
                    decorrido = time.monotonic() - inicio
                    self.assertIn(nome, erro["detail"])
                    self.assertGreaterEqual(decorrido, 1.5)
                    self.assertLess(decorrido, 4.8)
                finally:
                    self.compose("unpause", servico)
                    self.aguardar_prontidao()
                print(f"Timeout de {servico}: {decorrido:.2f} s", flush=True)
                self.assertEqual(self.verificar(200, "/chamados/painel", token=token)["total"], total)

    def test_isolamento_dos_bancos_e_portas(self):
        esperado = {
            "usuarios": {"usuarios": []},
            "inventario": {"ativos": []},
            "chamados": {"chamados": [], "comentarios": ["chamados"], "notificacoes": []},
        }
        volumes = set()
        for servico in (*SERVICOS, "gateway"):
            container = self.compose("ps", "-q", servico, capturar=True).strip()
            resultado = subprocess.check_output(
                ["docker", "inspect", "--format", "{{json .HostConfig.PortBindings}} {{json .Mounts}}", container],
                env=self.env, text=True, timeout=15,
            )
            decoder = json.JSONDecoder()
            portas, fim = decoder.raw_decode(resultado)
            montagens = json.loads(resultado[fim:])
            self.assertEqual(bool(portas), servico == "gateway")
            if servico == "gateway":
                self.assertFalse(montagens)
                continue
            self.assertEqual([m["Destination"] for m in montagens], ["/dados"])
            volumes.add(montagens[0]["Name"])
            esquema = self.interno(servico, """
import json, sqlite3, sys
nome = json.load(sys.stdin)
with sqlite3.connect(f"file:/dados/{nome}.db?mode=ro", uri=True) as db:
    tabelas = db.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
    print(json.dumps({t: [fk[2] for fk in db.execute(f"PRAGMA foreign_key_list({t})")] for t, in tabelas}))
""", servico)
            self.assertEqual(esquema, esperado[servico])
        self.assertEqual(len(volumes), 3)

    def test_health_checks_e_resposta_publica(self):
        self.assertEqual(self.verificar(200, "/saude"), {
            "status": "ok",
            "servicos": {servico: "ok" for servico in SERVICOS},
        })
        for servico in (*SERVICOS, "gateway"):
            with self.subTest(servico=servico):
                container = self.compose("ps", "-q", servico, capturar=True).strip()
                estado = subprocess.check_output(
                    ["docker", "inspect", "--format", "{{.State.Health.Status}}", container],
                    env=self.env, text=True, timeout=15,
                ).strip()
                self.assertEqual(estado, "healthy")
                if servico != "gateway":
                    dados = self.interno(servico, """
from urllib.request import urlopen
with urlopen("http://127.0.0.1:8000/saude", timeout=2) as resposta:
    print(resposta.read().decode())
""")
                    self.assertEqual(dados, {"status": "ok"})

        self.compose("stop", "chamados")
        try:
            self.assertEqual(self.verificar(503, "/saude"), {
                "status": "degradado",
                "servicos": {"usuarios": "ok", "inventario": "ok", "chamados": "indisponivel"},
            })
        finally:
            self.compose("start", "chamados")
            self.aguardar_prontidao()


if __name__ == "__main__":
    unittest.main(verbosity=2)
