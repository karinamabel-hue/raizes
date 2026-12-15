-- Dados de exemplo (opcional). Senha fictícia: apenas para testes.
INSERT INTO usuarios (nome, propriedade, senha_hash) VALUES ('Maria Silva','Sítio Boa Esperança','hash-de-exemplo');
INSERT INTO producao (usuario_id, alimento, quantidade_kg, custo, preco_kg, data_producao, destino, valor_recebido, observacao) VALUES
 (1,'Tomate',40,60,7.5,date('now','-1 day'),'Venda',260,'feira de sábado'),
 (1,'Alface',25,30,6,date('now','-3 day'),'Troca',0,NULL),
 (1,'Cenoura',30,35,5,date('now','-5 day'),'Doação',0,NULL),
 (1,'Mandioca',60,50,4,date('now','-8 day'),'Autoconsumo',0,'horta do fundo'),
 (1,'Milho verde',45,70,3.2,date('now','-2 day'),'Venda',150,NULL);
