PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS usuarios (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    nome          TEXT    NOT NULL CHECK (length(trim(nome)) > 0),
    propriedade   TEXT    NOT NULL CHECK (length(trim(propriedade)) > 0),
    senha_hash    TEXT    NOT NULL,
    criado_em     TEXT    NOT NULL DEFAULT (datetime('now'))
);
CREATE UNIQUE INDEX IF NOT EXISTS idx_usuarios_nome ON usuarios (nome COLLATE NOCASE);

CREATE TABLE IF NOT EXISTS sessoes (
    token_hash  TEXT    PRIMARY KEY,
    usuario_id  INTEGER NOT NULL REFERENCES usuarios(id) ON DELETE CASCADE,
    criada_em   TEXT    NOT NULL DEFAULT (datetime('now')),
    expira_em   TEXT    NOT NULL
);

CREATE TABLE IF NOT EXISTS producao (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    usuario_id      INTEGER NOT NULL REFERENCES usuarios(id) ON DELETE CASCADE,
    alimento        TEXT    NOT NULL CHECK (length(trim(alimento)) > 0),
    quantidade_kg   REAL    NOT NULL CHECK (quantidade_kg > 0),
    custo           REAL    NOT NULL DEFAULT 0 CHECK (custo >= 0),
    preco_kg        REAL    NOT NULL DEFAULT 0 CHECK (preco_kg >= 0),
    data_producao   TEXT    NOT NULL CHECK (date(data_producao) IS NOT NULL),
    destino         TEXT    NOT NULL DEFAULT 'Autoconsumo'
                    CHECK (destino IN ('Venda','Troca','Doação','Autoconsumo')),
    valor_recebido  REAL    NOT NULL DEFAULT 0 CHECK (valor_recebido >= 0),
    observacao      TEXT,
    criado_em       TEXT    NOT NULL DEFAULT (datetime('now')),
    atualizado_em   TEXT    NOT NULL DEFAULT (datetime('now'))
);

CREATE INDEX IF NOT EXISTS idx_producao_usuario_data ON producao (usuario_id, data_producao DESC);
CREATE INDEX IF NOT EXISTS idx_producao_destino      ON producao (usuario_id, destino);
CREATE INDEX IF NOT EXISTS idx_producao_alimento     ON producao (usuario_id, alimento COLLATE NOCASE);

CREATE TRIGGER IF NOT EXISTS trg_producao_atualizado
AFTER UPDATE ON producao
FOR EACH ROW
BEGIN
    UPDATE producao SET atualizado_em = datetime('now') WHERE id = NEW.id;
END;

CREATE VIEW IF NOT EXISTS v_resumo_geral AS
SELECT usuario_id,
       COUNT(*)                                   AS registros,
       ROUND(SUM(quantidade_kg), 2)               AS producao_kg,
       ROUND(SUM(quantidade_kg * preco_kg), 2)    AS valor_mercado,
       ROUND(SUM(custo), 2)                       AS gasto_producao,
       ROUND(SUM(quantidade_kg * preco_kg) - SUM(custo), 2) AS economia_gerada
FROM producao
GROUP BY usuario_id;

CREATE VIEW IF NOT EXISTS v_por_destino AS
SELECT usuario_id, destino,
       COUNT(*)                                AS registros,
       ROUND(SUM(quantidade_kg), 2)            AS total_kg,
       ROUND(SUM(valor_recebido), 2)           AS total_recebido,
       ROUND(SUM(quantidade_kg * preco_kg), 2) AS valor_mercado
FROM producao
GROUP BY usuario_id, destino;

CREATE VIEW IF NOT EXISTS v_por_mes AS
SELECT usuario_id,
       strftime('%Y-%m', data_producao)        AS mes,
       ROUND(SUM(quantidade_kg), 2)            AS total_kg,
       ROUND(SUM(custo), 2)                    AS gasto,
       ROUND(SUM(quantidade_kg * preco_kg), 2) AS valor_mercado
FROM producao
GROUP BY usuario_id, strftime('%Y-%m', data_producao);
