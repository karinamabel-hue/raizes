import argparse, hashlib, json, os, secrets, sqlite3

def hash_senha(s):
    sal = secrets.token_bytes(16)
    return "scrypt$%s$%s" % (sal.hex(), hashlib.scrypt(s.encode(), salt=sal, n=2**14, r=8, p=1, dklen=32).hex())

aqui = os.path.dirname(os.path.abspath(__file__))
p = argparse.ArgumentParser()
p.add_argument("arquivo"); p.add_argument("--senha", required=True)
p.add_argument("--banco", default=os.path.join(aqui, "raizes.db"))
a = p.parse_args()
bk = json.load(open(a.arquivo, encoding="utf-8"))
con = sqlite3.connect(a.banco); con.execute("PRAGMA foreign_keys = ON")
con.executescript(open(os.path.join(aqui, "schema.sql"), encoding="utf-8").read())
perfil = bk.get("profile") or {}
nome, prop = perfil.get("name") or "Agricultor", perfil.get("farm") or "Minha propriedade"
r = con.execute("SELECT id FROM usuarios WHERE nome = ? COLLATE NOCASE", (nome,)).fetchone()
uid = r[0] if r else con.execute("INSERT INTO usuarios (nome, propriedade, senha_hash) VALUES (?,?,?)", (nome, prop, hash_senha(a.senha))).lastrowid
n = 0
for x in bk.get("records", []):
    con.execute("""INSERT INTO producao (usuario_id, alimento, quantidade_kg, custo, preco_kg, data_producao, destino, valor_recebido, observacao)
                   VALUES (?,?,?,?,?,?,?,?,?)""", (uid, x["food"], x["qty"], x.get("cost", 0), x.get("price", 0), x["date"],
                   x.get("destination", "Autoconsumo"), x.get("received", 0) or 0, x.get("notes") or None))
    n += 1
con.commit()
print("%d registro(s) importado(s) para %s." % (n, nome))
