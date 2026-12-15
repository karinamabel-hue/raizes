# 🌱 Raízes — Gestão da agricultura familiar

Sistema web simples para o pequeno produtor registrar a colheita, comparar o custo de produção com o preço de mercado e acompanhar vendas, trocas, doações e autoconsumo.

## Recursos
- Cadastro e login com senha criptografada (scrypt)
- Registro, edição e exclusão de produção
- Painel com indicadores, gráficos e histórico com busca
- Exportação em CSV e backup em JSON
- **Acessibilidade:** tamanho do texto, temas claro/escuro/alto contraste, tons de cinza, fonte facilitada, espaçamento, régua de leitura, cursor grande e leitura em voz alta

## Tecnologias
HTML, CSS e JavaScript (front-end) · Python 3 com biblioteca padrão (servidor e API) · SQLite (banco de dados SQL)

## Como rodar
Requisito: Python 3.8 ou mais novo.

```bash
python servidor.py --abrir      # no Windows também: py servidor.py --abrir
```

O navegador abre em http://localhost:8000. Na primeira vez, clique em **Criar minha conta**.
No Windows, também dá para dar dois cliques em `iniciar.bat`.

## Estrutura
```
servidor.py          servidor e API
public/              site (index.html e imagens)
banco_de_dados/      schema.sql, consultas.sql, seed_exemplo.sql, importar_backup.py
```
O arquivo `banco_de_dados/raizes.db` é criado ao iniciar e **não** é versionado (veja `.gitignore`).

## Observação sobre as fotos
Confirme que você tem direito de usar as imagens em `public/img/` antes de tornar o repositório público.
