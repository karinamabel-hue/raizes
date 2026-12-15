-- Exemplos de consultas (troque :usuario por o id do usuário, ex.: 1)

-- Números do painel "Visão geral"
SELECT * FROM v_resumo_geral WHERE usuario_id = :usuario;

-- Resumo por destino (Venda, Troca, Doação, Autoconsumo)
SELECT * FROM v_por_destino WHERE usuario_id = :usuario;

-- Últimos 5 registros
SELECT alimento, quantidade_kg, custo, destino, data_producao
FROM producao WHERE usuario_id = :usuario
ORDER BY data_producao DESC, id DESC LIMIT 5;

-- Período: últimos 15 dias
SELECT * FROM producao
WHERE usuario_id = :usuario AND data_producao >= date('now','-15 days')
ORDER BY data_producao DESC;

-- Busca no histórico (alimento contém "tom" e destino Venda)
SELECT * FROM producao
WHERE usuario_id = :usuario AND alimento LIKE '%tom%' AND destino = 'Venda';

-- Produção por mês
SELECT * FROM v_por_mes WHERE usuario_id = :usuario ORDER BY mes DESC;

-- Alimentos que mais economizaram
SELECT alimento,
       ROUND(SUM(quantidade_kg*preco_kg - custo),2) AS economia
FROM producao WHERE usuario_id = :usuario
GROUP BY alimento ORDER BY economia DESC;
