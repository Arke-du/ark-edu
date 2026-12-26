"""Testes executaveis: python -m unittest discover -s tests -p 'test_contato_security.py'"""
import ast
import importlib.util
import os
import re
import sqlite3
import tempfile
import unittest
from pathlib import Path
from contextlib import closing
from unittest.mock import patch

try:
    from flask import Flask, flash, redirect, render_template, request, session, url_for
    from flask_mail import Message
    HAS_FLASK = True
except ImportError:
    HAS_FLASK = False

PROJECT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("contato_security", PROJECT / "contato_security.py")
security = importlib.util.module_from_spec(spec)
spec.loader.exec_module(security)

FORM = {"nome":"Maria Oliveira", "email":"maria@example.com", "telefone":"(63) 99999-1111",
        "assunto":"Quero conhecer a plataforma", "mensagem":"Gostaria de conhecer a plataforma para minha escola."}


class SegurancaUnitTest(unittest.TestCase):
    def test_validacao(self):
        self.assertIsNone(security.validar_campos(FORM)[1])
        for entrada in ["https://exemplo.com/abc", "www.exemplo.com", "exemplo.com.br/a"]:
            self.assertIsNotNone(security.validar_campos({**FORM, "mensagem": "Veja: " + entrada})[1])
        self.assertIsNotNone(security.validar_campos({**FORM, "email": "no-at-sign"})[1])
        self.assertIsNotNone(security.validar_campos({**FORM, "assunto": "Spam\nBcc: pessoa@gmail.com"})[1])
        self.assertIsNotNone(security.validar_campos({**FORM, "nome": "A"*121})[1])
        self.assertIsNotNone(security.validar_campos({**FORM, "telefone": "54+#random"})[1])

    def test_csrf(self):
        sessao = {}
        token = security.criar_csrf(sessao)
        self.assertTrue(security.conferir_csrf(sessao, token))
        self.assertFalse(security.conferir_csrf(sessao, "qualquer"))

    def test_rate_limiting_sqlite(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = str(Path(tmp) / "rate.db")
            for _ in range(4):
                self.assertTrue(security.consumir_limite(path, "1.1.1.1", "maria@example.com", "segredo", agora=1000000))
            self.assertFalse(security.consumir_limite(path, "1.1.1.1", "maria@example.com", "segredo", agora=1000000))
            # Outro e-mail compartilha o limite do IP, mas tem propria cota de 4/h.
            for i in range(4):
                self.assertTrue(security.consumir_limite(path, "1.1.1.1", "outra@example.com", "segredo", agora=1000000))
            self.assertFalse(security.consumir_limite(path, "1.1.1.1", "terceira@example.com", "segredo", agora=1000000))
            self.assertTrue(security.consumir_limite(path, "2.2.2.2", "outra@example.com", "segredo", agora=1004000))
            security.registrar_bloqueio(path, "1.1.1.1", "honeypot", "segredo", agora=1000000)
            with closing(sqlite3.connect(path)) as con:
                r = con.execute("select motivo, ip_hash from contato_bloqueios_resumo").fetchone()
                self.assertEqual(r[0], "honeypot")
                self.assertNotIn("1.1.1.1", r[1])
                self.assertNotIn("maria@example.com", str(con.execute("select * from contato_rate_limits").fetchall()))

    def test_turnstile(self):
        class Ok:
            def raise_for_status(self): pass
            def json(self): return {"success":True,"action":"contato_arkedus","hostname":"arkedus.com.br"}
        with patch.object(security.requests, "post", return_value=Ok()) as send:
            self.assertTrue(security.validar_turnstile("token", "secret", "1.2.3.4", "arkedus.com.br"))
            self.assertFalse(security.validar_turnstile("token", "secret", "1.2.3.4", "outro.com"))
            self.assertIn("siteverify", send.call_args.args[0])
            self.assertEqual(send.call_args.kwargs["timeout"], 6)
        class Fail:
            def raise_for_status(self): pass
            def json(self): return {"success":False}
        with patch.object(security.requests, "post", return_value=Fail()):
            self.assertFalse(security.validar_turnstile("token", "secret"))


@unittest.skipUnless(HAS_FLASK, "Flask/Flask-Mail não instalados neste ambiente")
class TesteRotaContato(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.app = Flask(__name__, template_folder=str(PROJECT / "templates"), static_folder=str(PROJECT / "static"))
        self.app.secret_key = "segredo-de-teste-aleatorio-muito-longo"
        self.app.config.update(TESTING=True, MAIL_USERNAME="teste@arkedus.com.br", MAIL_PASSWORD="fake",
                               MAIL_DEFAULT_SENDER="teste@arkedus.com.br")
        self.mail_sent = []
        banco = str(Path(self.tmp.name) / 'plataforma.db')
        class MailFake:
            def __init__(inner_self, sent): inner_self.sent = sent
            def send(inner_self, msg): inner_self.sent.append(msg)
        root = ast.parse((PROJECT / "app.py").read_text(encoding="utf8"))
        node = next(n for n in root.body if isinstance(n, ast.FunctionDef) and n.name == "site_contato")
        code = compile(ast.Module(body=[node], type_ignores=[]), str(PROJECT / "app.py"), 'exec')
        names = {"app":self.app,"os":os,"request":request,"flash":flash,"session":session,
                 "render_template":render_template,"redirect":redirect,"url_for":url_for,
                 "Message":Message,"mail":MailFake(self.mail_sent),"DB_PATH":banco,"sqlite3":sqlite3,
                 "criar_csrf":security.criar_csrf,"conferir_csrf":security.conferir_csrf,
                 "validar_campos":security.validar_campos,"consumir_limite":security.consumir_limite,
                 "registrar_bloqueio":security.registrar_bloqueio,"validar_turnstile":security.validar_turnstile}
        exec(code, names)
        # Rotas necessarias para os links compartilhados no template base.
        for nome in ['site_inicio','site_recursos','site_professores','site_instituicoes',
                     'site_planos','site_sobre','site_termos','site_privacidade',
                     'pwa_manifest','login','cadastro_professor_autonomo']:
            self.app.add_url_rule('/teste-'+nome, nome, lambda: 'ok')
        self.client = self.app.test_client()
        self.env_keys = ['TURNSTILE_SITE_KEY','TURNSTILE_SECRET_KEY','TURNSTILE_REQUIRED','TURNSTILE_ALLOWED_HOSTNAMES','EMAIL_COMERCIAL']
        self.original_env = {key:os.environ.get(key) for key in self.env_keys}
        for key in self.env_keys: os.environ.pop(key, None)

    def tearDown(self):
        for key, value in self.original_env.items():
            if value is None: os.environ.pop(key, None)
            else: os.environ[key] = value
        self.tmp.cleanup()

    def form_data(self, overrides=None):
        resp = self.client.get('/contato')
        self.assertEqual(resp.status_code, 200)
        html = resp.data.decode('utf8')
        token = re.search(r'name="contato_csrf" value="([^"]+)"', html).group(1)
        return {**FORM,'contato_csrf':token,**(overrides or {})}

    def test_contato_legitimo(self):
        resp = self.client.post('/contato', data=self.form_data())
        self.assertEqual(resp.status_code, 303)
        self.assertEqual(len(self.mail_sent), 1)
        self.assertIn('maria@example.com',self.mail_sent[0].body)

    def test_csrf_obrigatorio(self):
        r = self.client.post('/contato', data=FORM)
        self.assertEqual(r.status_code, 303)
        self.assertEqual(len(self.mail_sent), 0)

    def test_honeypot(self):
        r = self.client.post('/contato', data=self.form_data({'site_empresa':'Comercial XYZ'}))
        self.assertEqual(r.status_code, 303)
        self.assertFalse(self.mail_sent)

    def test_limite_inclui_invalidos(self):
        data = self.form_data({'mensagem':'https://golpe.com'})
        for _ in range(8):
            self.assertEqual(self.client.post('/contato', data=data).status_code, 303)
        r = self.client.post('/contato', data=data)
        self.assertEqual(r.status_code, 429)
        self.assertFalse(self.mail_sent)

    def test_turnstile_em_modo_obrigatorio_sem_chaves(self):
        os.environ['TURNSTILE_REQUIRED']='true'
        data=self.form_data()
        r=self.client.post('/contato',data=data)
        self.assertEqual(r.status_code,503)
        self.assertFalse(self.mail_sent)

    def test_turnstile_invalido_sem_enviar(self):
        os.environ.update(TURNSTILE_SITE_KEY='site',TURNSTILE_SECRET_KEY='secret',TURNSTILE_REQUIRED='true')
        data = self.form_data({'cf-turnstile-response':'token'})
        with patch.dict(self.app.view_functions['site_contato'].__globals__, {'validar_turnstile':lambda *args: False}):
            r = self.client.post('/contato', data=data)
        self.assertEqual(r.status_code,303)
        self.assertFalse(self.mail_sent)

class TesteRotaSemFlask(unittest.TestCase):
    """Executa a funcao real via AST com objetos falsos, sem SMTP ou Flask."""
    def test_fluxo_principal_e_rejeicoes(self):
        class App:
            secret_key = "segredo-local-forte-para-testes"
            config = {"MAIL_USERNAME":"teste@arkedus.com.br", "MAIL_PASSWORD":"falso",
                      "MAIL_DEFAULT_SENDER":"teste@arkedus.com.br"}
            class logger:
                @staticmethod
                def exception(*args): pass
                @staticmethod
                def error(*args): pass
            @staticmethod
            def route(*args,**kwargs): return lambda fn: fn
        class Request:
            method='GET'
            form={}
            content_length=100
            remote_addr='1.2.3.4'
        class Mail:
            sent=[]
            def send(self, msg): self.sent.append(msg)
        class Message:
            def __init__(self,**kw): self.__dict__.update(kw)
        with tempfile.TemporaryDirectory() as tmp:
            request_fake=Request()
            session_fake={}
            flashes=[]
            root=ast.parse((PROJECT/'app.py').read_text())
            node=next(n for n in root.body if isinstance(n, ast.FunctionDef) and n.name=='site_contato')
            namespace={
                'app':App(), 'os':os, 'request':request_fake, 'session':session_fake,
                'render_template':lambda template, **kw: kw,
                'flash':lambda message,level: flashes.append((message,level)),
                'redirect':lambda path, code: (path,code),
                'url_for':lambda _: '/contato',
                'mail':Mail(), 'Message':Message,'DB_PATH':str(Path(tmp)/'db.sqlite'),
                'sqlite3':sqlite3,
                'criar_csrf':security.criar_csrf, 'conferir_csrf':security.conferir_csrf,
                'validar_campos':security.validar_campos,
                'consumir_limite':security.consumir_limite,
                'registrar_bloqueio':security.registrar_bloqueio,
                'validar_turnstile':security.validar_turnstile,
            }
            exec(compile(ast.Module(body=[node], type_ignores=[]), str(PROJECT/'app.py'), 'exec'), namespace)
            rota=namespace['site_contato']
            env=['TURNSTILE_SITE_KEY','TURNSTILE_SECRET_KEY','TURNSTILE_REQUIRED','EMAIL_COMERCIAL']
            backup={k:os.environ.get(k) for k in env}
            try:
                for k in env: os.environ.pop(k,None)
                get=rota()
                self.assertIn('contato_csrf',get)
                request_fake.method='POST'
                request_fake.form={**FORM,'contato_csrf':'invalido'}
                self.assertEqual(rota()[1],303)
                self.assertEqual(len(Mail.sent),0)
                request_fake.form={**FORM,'contato_csrf':get['contato_csrf'],'site_empresa':'sou bot'}
                self.assertEqual(rota()[1],303)
                self.assertEqual(len(Mail.sent),0)
                request_fake.form={**FORM,'contato_csrf':get['contato_csrf']}
                self.assertEqual(rota()[1],303)
                self.assertEqual(len(Mail.sent),1)
                self.assertIn('maria@example.com',Mail.sent[0].body)
            finally:
                for k,v in backup.items():
                    if v is None: os.environ.pop(k,None)
                    else: os.environ[k]=v

if __name__ == '__main__': unittest.main()
