from flask import Flask, request, jsonify, Response, render_template_string
import sqlite3, time, csv, io

DB = "ponto.db"
app = Flask(__name__)

DDL_USUARIOS = """
CREATE TABLE IF NOT EXISTS usuarios (
  id       INTEGER PRIMARY KEY AUTOINCREMENT,
  tag      TEXT NOT NULL UNIQUE,
  nome     TEXT NOT NULL
);
"""

DDL_BATIDAS = """
CREATE TABLE IF NOT EXISTS batidas (
  id          INTEGER PRIMARY KEY AUTOINCREMENT,
  tag         TEXT NOT NULL,
  nome        TEXT NOT NULL,
  tipo        TEXT NOT NULL,        -- 'entrada' ou 'saida'
  seq         INTEGER NOT NULL,     -- 1,2,3... (Entrada 1 / Saída 1 / Entrada 2 / ...)
  created_at  TEXT NOT NULL         -- 'YYYY-MM-DD HH:MM:SS'
);
"""

def init_db_and_seed():
    con = sqlite3.connect(DB)
    cur = con.cursor()
    cur.execute(DDL_USUARIOS)
    cur.execute(DDL_BATIDAS)
    con.commit()
    # seed dos usuários (idempotente)
    seeds = [
        ("497507107352", "Camila Della Méa"),
        ("288775934221", "Luis Henrique Trichez"),
    ]
    for tag, nome in seeds:
        cur.execute("INSERT OR IGNORE INTO usuarios(tag, nome) VALUES (?,?)", (tag, nome))
    con.commit()
    con.close()

init_db_and_seed()

def agora_str():
    # horário local (America/Sao_Paulo já é o padrão do sistema de vocês)
    return time.strftime("%Y-%m-%d %H:%M:%S")

def hoje_str():
    return time.strftime("%Y-%m-%d")

def proximo_evento(tag):
    """Determina próximo evento do dia para a TAG: (tipo, seq, welcome_bool)"""
    con = sqlite3.connect(DB)
    cur = con.cursor()
    # pega nome do usuário
    cur.execute("SELECT nome FROM usuarios WHERE tag = ?", (tag,))
    row = cur.fetchone()
    if not row:
        con.close()
        return None, None, None, None  # tag desconhecida
    nome = row[0]

    # conta batidas de HOJE para este usuário
    cur.execute("""
        SELECT tipo, seq, created_at
        FROM batidas
        WHERE tag = ? AND date(created_at) = date('now','localtime')
        ORDER BY id
    """, (tag,))
    batidas_hoje = cur.fetchall()
    n = len(batidas_hoje)

    # alternância:
    # 0->Entrada 1, 1->Saída 1, 2->Entrada 2, 3->Saída 2, ...
    if n % 2 == 0:
        tipo = "entrada"
        seq = (n // 2) + 1
    else:
        tipo = "saida"
        seq = (n // 2) + 1

    welcome = (n == 0)  # primeira batida do dia?
    con.close()
    return nome, tipo, seq, welcome

@app.route("/register", methods=["POST"])
def register():
    data = request.get_json(force=True)
    tag = str(data.get("tag", "")).strip()
    if not tag:
        return jsonify(error="tag obrigatória"), 400

    nome, tipo, seq, welcome = proximo_evento(tag)
    if nome is None:
        return jsonify(error="TAG não cadastrada"), 404

    ts = agora_str()

    con = sqlite3.connect(DB)
    cur = con.cursor()
    cur.execute("""
        INSERT INTO batidas(tag, nome, tipo, seq, created_at)
        VALUES (?,?,?,?,?)
    """, (tag, nome, tipo, seq, ts))
    con.commit()
    con.close()

    label = f"{'Entrada' if tipo=='entrada' else 'Saída'} {seq}"
    resp = {
        "ok": True,
        "tag": tag,
        "nome": nome,
        "tipo": tipo,
        "seq": seq,
        "label": label,
        "created_at": ts,
        "welcome": welcome,
        "mensagem": f"Seja bem-vindo, {nome}!" if welcome and tipo=='entrada' else ""
    }
    return jsonify(resp)

@app.route("/list")
def listar():
    con = sqlite3.connect(DB)
    cur = con.cursor()
    cur.execute("""
        SELECT id, tag, nome, tipo, seq, created_at
        FROM batidas
        ORDER BY id DESC
        LIMIT 400
    """)
    rows = cur.fetchall()
    con.close()
    return jsonify(rows)

@app.route("/export.csv")
def export_csv():
    con = sqlite3.connect(DB)
    cur = con.cursor()
    cur.execute("""
        SELECT id, tag, nome, tipo, seq, created_at
        FROM batidas
        ORDER BY id
    """)
    rows = cur.fetchall()
    con.close()

    output = io.StringIO()
    w = csv.writer(output)
    w.writerow(["id","tag","nome","evento_label","created_at"])
    for (id_, tag, nome, tipo, seq, created_at) in rows:
        label = f"{'Entrada' if tipo=='entrada' else 'Saída'} {seq}"
        w.writerow([id_, tag, nome, label, created_at])
    csv_data = output.getvalue()

    return Response(
        csv_data,
        mimetype="text/csv",
        headers={"Content-Disposition":"attachment; filename=batidas.csv"}
    )

INDEX_HTML = """
<!doctype html>
<html>
<head>
  <meta charset="utf-8" />
  <title>Ponto RFID</title>
  <style>
    body { font-family: system-ui, Arial; margin: 24px; }
    table { border-collapse: collapse; width: 100%; }
    th, td { border: 1px solid #ddd; padding: 8px; }
    th { background: #f4f4f4; text-align: left; }
    .topbar { display:flex; gap:12px; align-items:center; margin-bottom:12px; }
    a.button { padding: 8px 12px; border: 1px solid #aaa; text-decoration:none; border-radius:6px; }
    .ok { color: #0a7a28; font-weight: 600; }
  </style>
</head>
<body>
  <div class="topbar">
    <h2 style="margin:0">Registros de Ponto (RFID)</h2>
    <a class="button" href="/export.csv">Exportar CSV</a>
  </div>
  <table>
    <thead>
      <tr><th>ID</th><th>TAG</th><th>Nome</th><th>Evento</th><th>Data/Hora</th></tr>
    </thead>
    <tbody>
    {% for r in rows %}
      <tr>
        <td>{{ r[0] }}</td>
        <td>{{ r[1] }}</td>
        <td>{{ r[2] }}</td>
        <td>{{ 'Entrada' if r[3]=='entrada' else 'Saída' }} {{ r[4] }}</td>
        <td>{{ r[5] }}</td>
      </tr>
    {% endfor %}
    </tbody>
  </table>
</body>
</html>
"""

@app.route("/")
def index():
    con = sqlite3.connect(DB)
    cur = con.cursor()
    cur.execute("""
        SELECT id, tag, nome, tipo, seq, created_at
        FROM batidas
        ORDER BY id DESC
        LIMIT 200
    """)
    rows = cur.fetchall()
    con.close()
    return render_template_string(INDEX_HTML, rows=rows)

if __name__ == "__main__":
    # abre para a rede local
    app.run(host="0.0.0.0", port=5000)
