import argparse, hashlib, hmac, json, math, mimetypes, os, secrets, sqlite3, sys, threading, time, webbrowser
from datetime import datetime, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, unquote

BASE = os.path.dirname(os.path.abspath(__file__))
PUBLIC = os.path.join(BASE, "public")
DB_DIR = os.path.join(BASE, "banco_de_dados")
DB_PATH = os.environ.get("RAIZES_DB", os.path.join(DB_DIR, "raizes.db"))
SCHEMA = os.path.join(DB_DIR, "schema.sql")
COOKIE = "raizes_sessao"
SESSAO_DIAS = 30
DESTINOS = ("Venda", "Troca", "Doação", "Autoconsumo")
MAX_BODY = 5 * 1024 * 1024

def conectar():
    con = sqlite3.connect(DB_PATH, timeout=10)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys = ON")
    return con

def iniciar_banco():
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    con = conectar()
    con.execute("PRAGMA journal_mode = WAL")
    with open(SCHEMA, encoding="utf-8") as f:
        con.executescript(f.read())
    con.execute("DELETE FROM sessoes WHERE expira_em < datetime('now')")
    con.commit(); con.close()

def hash_senha(senha):
    sal = secrets.token_bytes(16)
    h = hashlib.scrypt(senha.encode("utf-8"), salt=sal, n=2**14, r=8, p=1, dklen=32)
    return "scrypt$%s$%s" % (sal.hex(), h.hex())

def confere_senha(senha, guardado):
    try:
        alg, sal, h = guardado.split("$")
        if alg != "scrypt": return False
        novo = hashlib.scrypt(senha.encode("utf-8"), salt=bytes.fromhex(sal), n=2**14, r=8, p=1, dklen=32)
        return hmac.compare_digest(novo.hex(), h)
    except Exception:
        return False

def sha(t): return hashlib.sha256(t.encode()).hexdigest()

_falhas = {}; _lock = threading.Lock()
def limitar(chave):
    """No máximo 8 tentativas de login por 5 minutos para cada endereço."""
    agora = time.time()
    with _lock:
        l = [x for x in _falhas.get(chave, []) if agora - x < 300]
        _falhas[chave] = l
        return len(l) >= 8
def registrar_falha(chave):
    with _lock: _falhas.setdefault(chave, []).append(time.time())

class Erro(Exception):
    def __init__(self, msg, status=400): self.msg, self.status = msg, status

def num(d, k, minimo=0, maximo=1e9, obrigatorio=True, exclusivo=False, rotulo=None):
    v = d.get(k)
    rotulo = rotulo or k
    if v in (None, ""):
        if obrigatorio: raise Erro("Informe %s." % rotulo)
        return 0.0
    try: v = float(v)
    except (TypeError, ValueError): raise Erro("Valor inválido em %s." % rotulo)
    if not math.isfinite(v) or v > maximo or v < minimo or (exclusivo and v <= minimo):
        raise Erro("Valor fora do permitido em %s." % rotulo)
    return round(v, 4)

def validar_registro(d):
    if not isinstance(d, dict): raise Erro("Dados inválidos.")
    alimento = str(d.get("food", "")).strip()
    if not alimento or len(alimento) > 80: raise Erro("Informe o alimento (até 80 letras).")
    data = str(d.get("date", ""))
    try: datetime.strptime(data, "%Y-%m-%d")
    except ValueError: raise Erro("Data inválida.")
    destino = d.get("destination", "Autoconsumo")
    if destino not in DESTINOS: raise Erro("Destino inválido.")
    notas = str(d.get("notes") or "")[:300] or None
    return (alimento,
            num(d, "qty", 0, 1e7, exclusivo=True, rotulo="a quantidade"),
            num(d, "cost", rotulo="o custo", obrigatorio=False),
            num(d, "price", rotulo="o preço", obrigatorio=False),
            data, destino,
            num(d, "received", rotulo="o valor recebido", obrigatorio=False),
            notas)

def registro_json(r):
    return {"id": r["id"], "food": r["alimento"], "qty": r["quantidade_kg"], "cost": r["custo"],
            "price": r["preco_kg"], "date": r["data_producao"], "destination": r["destino"],
            "received": r["valor_recebido"], "notes": r["observacao"] or ""}

class Handler(BaseHTTPRequestHandler):
    server_version = "Raizes/1.0"
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt, *a):
        if self.server.verboso: sys.stderr.write("%s - %s\n" % (self.address_string(), fmt % a))

    def _cabecalhos_seguros(self):
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "same-origin")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Content-Security-Policy",
            "default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; script-src 'self' 'unsafe-inline'; frame-ancestors 'none'")

    def _json(self, status, obj, cookie=None):
        corpo = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(corpo)))
        self.send_header("Cache-Control", "no-store")
        if cookie: self.send_header("Set-Cookie", cookie)
        self._cabecalhos_seguros(); self.end_headers()
        if self.command != "HEAD": self.wfile.write(corpo)

    def _ler_json(self):
        ct = (self.headers.get("Content-Type") or "").split(";")[0].strip().lower()
        if ct != "application/json": raise Erro("Requisição inválida.", 415)
        origem = self.headers.get("Origin")
        if origem and urlparse(origem).netloc != self.headers.get("Host"): raise Erro("Origem não permitida.", 403)
        n = int(self.headers.get("Content-Length") or 0)
        if n > MAX_BODY: raise Erro("Arquivo muito grande.", 413)
        try: return json.loads(self.rfile.read(n).decode("utf-8") or "{}")
        except (ValueError, UnicodeDecodeError): raise Erro("JSON inválido.")

    def _cookie_sessao(self, token, dias=SESSAO_DIAS):
        c = "%s=%s; Path=/; HttpOnly; SameSite=Lax; Max-Age=%d" % (COOKIE, token, dias * 86400 if token else 0)
        if self.headers.get("X-Forwarded-Proto") == "https": c += "; Secure"
        return c

    def _usuario(self, con):
        for parte in (self.headers.get("Cookie") or "").split(";"):
            k, _, v = parte.strip().partition("=")
            if k == COOKIE and v:
                r = con.execute("""SELECT u.id, u.nome, u.propriedade FROM sessoes s JOIN usuarios u ON u.id = s.usuario_id
                                   WHERE s.token_hash = ? AND s.expira_em > datetime('now')""", (sha(v),)).fetchone()
                if r: return r
        return None

    def _nova_sessao(self, con, uid):
        token = secrets.token_urlsafe(32)
        exp = (datetime.utcnow() + timedelta(days=SESSAO_DIAS)).strftime("%Y-%m-%d %H:%M:%S")
        con.execute("INSERT INTO sessoes (token_hash, usuario_id, expira_em) VALUES (?,?,?)", (sha(token), uid, exp))
        con.commit()
        return self._cookie_sessao(token)

    def do_GET(self): self._rotear()
    def do_HEAD(self): self._rotear()
    def do_POST(self): self._rotear()
    def do_PUT(self): self._rotear()
    def do_DELETE(self): self._rotear()

    def _rotear(self):
        caminho = urlparse(self.path).path
        try:
            if caminho.startswith("/api/"): return self._api(caminho[5:].strip("/"))
            if self.command not in ("GET", "HEAD"): raise Erro("Método não permitido.", 405)
            return self._estatico(caminho)
        except Erro as e:
            self._json(e.status, {"error": e.msg})
        except sqlite3.Error as e:
            sys.stderr.write("Erro no banco: %s\n" % e)
            self._json(500, {"error": "Erro no banco de dados."})
        except Exception as e:
            sys.stderr.write("Erro: %r\n" % e)
            self._json(500, {"error": "Erro inesperado no servidor."})

    def _estatico(self, caminho):
        caminho = unquote(caminho)
        if caminho in ("", "/"): caminho = "/index.html"
        alvo = os.path.realpath(os.path.join(PUBLIC, caminho.lstrip("/")))
        if not (alvo == PUBLIC or alvo.startswith(PUBLIC + os.sep)) or not os.path.isfile(alvo):
            self.send_response(404); self.send_header("Content-Length", "0"); self.end_headers(); return
        tipo = mimetypes.guess_type(alvo)[0] or "application/octet-stream"
        with open(alvo, "rb") as f: corpo = f.read()
        self.send_response(200)
        self.send_header("Content-Type", tipo + ("; charset=utf-8" if tipo.startswith("text/") else ""))
        self.send_header("Content-Length", str(len(corpo)))
        self.send_header("Cache-Control", "no-cache" if alvo.endswith(".html") else "public, max-age=86400")
        self._cabecalhos_seguros(); self.end_headers()
        if self.command != "HEAD": self.wfile.write(corpo)

    def _api(self, rota):
        partes = rota.split("/")
        con = conectar()
        try:
            m = self.command
            if rota == "me" and m == "GET":
                u = self._usuario(con)
                tem = con.execute("SELECT 1 FROM usuarios LIMIT 1").fetchone() is not None
                return self._json(200, {"user": self._pub(u), "temUsuarios": tem})
            if rota == "register" and m == "POST":
                d = self._ler_json()
                nome, prop, senha = str(d.get("name", "")).strip(), str(d.get("farm", "")).strip(), str(d.get("password", ""))
                if not nome or len(nome) > 80: raise Erro("Informe o seu nome.")
                if not prop or len(prop) > 80: raise Erro("Informe o nome da propriedade.")
                if len(senha) < 4 or len(senha) > 200: raise Erro("A senha precisa ter pelo menos 4 caracteres.")
                try:
                    uid = con.execute("INSERT INTO usuarios (nome, propriedade, senha_hash) VALUES (?,?,?)",
                                      (nome, prop, hash_senha(senha))).lastrowid
                except sqlite3.IntegrityError:
                    raise Erro("Já existe uma conta com esse nome. Entre com a sua senha ou use outro nome.", 409)
                cookie = self._nova_sessao(con, uid)
                return self._json(201, {"user": {"id": uid, "name": nome, "farm": prop}}, cookie)
            if rota == "login" and m == "POST":
                d = self._ler_json()
                chave = self.client_address[0]
                if limitar(chave): raise Erro("Muitas tentativas. Aguarde alguns minutos e tente de novo.", 429)
                r = con.execute("SELECT * FROM usuarios WHERE nome = ? COLLATE NOCASE", (str(d.get("name", "")).strip(),)).fetchone()
                if not r or not confere_senha(str(d.get("password", "")), r["senha_hash"]):
                    registrar_falha(chave); raise Erro("Nome ou senha incorretos.", 401)
                cookie = self._nova_sessao(con, r["id"])
                return self._json(200, {"user": {"id": r["id"], "name": r["nome"], "farm": r["propriedade"]}}, cookie)
            if rota == "logout" and m == "POST":
                self._ler_json()
                for parte in (self.headers.get("Cookie") or "").split(";"):
                    k, _, v = parte.strip().partition("=")
                    if k == COOKIE and v:
                        con.execute("DELETE FROM sessoes WHERE token_hash = ?", (sha(v),)); con.commit()
                return self._json(200, {"ok": True}, self._cookie_sessao(""))

            u = self._usuario(con)
            if not u: raise Erro("Sessão expirada. Entre novamente.", 401)
            uid = u["id"]

            if rota == "records" and m == "GET":
                rs = con.execute("SELECT * FROM producao WHERE usuario_id = ? ORDER BY data_producao DESC, id DESC", (uid,)).fetchall()
                return self._json(200, {"records": [registro_json(r) for r in rs]})
            if rota == "records" and m == "POST":
                v = validar_registro(self._ler_json())
                rid = con.execute("""INSERT INTO producao (usuario_id, alimento, quantidade_kg, custo, preco_kg, data_producao,
                                     destino, valor_recebido, observacao) VALUES (?,?,?,?,?,?,?,?,?)""", (uid,) + v).lastrowid
                con.commit()
                return self._json(201, {"record": registro_json(con.execute("SELECT * FROM producao WHERE id = ?", (rid,)).fetchone())})
            if len(partes) == 2 and partes[0] == "records" and partes[1].isdigit():
                rid = int(partes[1])
                if not con.execute("SELECT 1 FROM producao WHERE id = ? AND usuario_id = ?", (rid, uid)).fetchone():
                    raise Erro("Registro não encontrado.", 404)
                if m == "PUT":
                    v = validar_registro(self._ler_json())
                    con.execute("""UPDATE producao SET alimento=?, quantidade_kg=?, custo=?, preco_kg=?, data_producao=?, destino=?,
                                   valor_recebido=?, observacao=? WHERE id = ? AND usuario_id = ?""", v + (rid, uid))
                    con.commit()
                    return self._json(200, {"record": registro_json(con.execute("SELECT * FROM producao WHERE id = ?", (rid,)).fetchone())})
                if m == "DELETE":
                    con.execute("DELETE FROM producao WHERE id = ? AND usuario_id = ?", (rid, uid)); con.commit()
                    return self._json(200, {"ok": True})
            if rota == "import" and m == "POST":
                d = self._ler_json()
                lista = d.get("records")
                if not isinstance(lista, list) or len(lista) > 5000: raise Erro("Lista de registros inválida.")
                n = 0
                con.execute("BEGIN")
                for item in lista:
                    try: v = validar_registro(item)
                    except Erro: continue
                    con.execute("""INSERT INTO producao (usuario_id, alimento, quantidade_kg, custo, preco_kg, data_producao,
                                   destino, valor_recebido, observacao) VALUES (?,?,?,?,?,?,?,?,?)""", (uid,) + v)
                    n += 1
                con.commit()
                return self._json(200, {"importados": n})
            raise Erro("Rota não encontrada.", 404)
        finally:
            con.close()

    @staticmethod
    def _pub(u):
        return {"id": u["id"], "name": u["nome"], "farm": u["propriedade"]} if u else None


class Servidor(ThreadingHTTPServer):
    daemon_threads = True
    verboso = False


def main():
    p = argparse.ArgumentParser(description="Servidor do sistema Raízes")
    p.add_argument("--host", default="127.0.0.1", help="endereço (padrão: 127.0.0.1, só este computador)")
    p.add_argument("--porta", type=int, default=int(os.environ.get("PORT", 8000)))
    p.add_argument("--abrir", action="store_true", help="abre o navegador ao iniciar")
    p.add_argument("--verboso", action="store_true", help="mostra cada requisição")
    a = p.parse_args()
    iniciar_banco()
    try:
        srv = Servidor((a.host, a.porta), Handler)
    except OSError as e:
        sys.exit("Não foi possível usar a porta %d (%s). Tente: python3 servidor.py --porta 8080" % (a.porta, e.strerror))
    srv.verboso = a.verboso
    url = "http://%s:%d" % ("localhost" if a.host in ("127.0.0.1", "localhost") else a.host, a.porta)
    print("\n  Raízes no ar!  Abra no navegador:  %s\n  Banco de dados: %s\n  Para encerrar, feche esta janela ou aperte Ctrl+C.\n" % (url, DB_PATH))
    if a.host not in ("127.0.0.1", "localhost"):
        print("  Atenção: acesso pela rede sem criptografia (HTTP). Use apenas em rede confiável.\n")
    if a.abrir: threading.Timer(0.8, lambda: webbrowser.open(url)).start()
    try: srv.serve_forever()
    except KeyboardInterrupt: print("\nEncerrado.")

if __name__ == "__main__":
    main()
