---
name: backtest-score
description: Valida uma mudança no score do Lead-generator. Use sempre que mexer em config.py (pontos, CNAEs, faixas de capital, filtros, sinal comex, rateio do FOB) ou em score_v3.py, antes de dizer que a mudança está pronta ou de commitar. Roda o score_v3.py, lê o backtest [8] (S x N), compara a base nova com a anterior e confere a carteira fixa do piloto.
---

# Backtest do score

A regra (CLAUDE.md nº 2): a mudança de score **só fica se a diferença S − N do backtest não piorar**.
Referência atual: **S = 82,0 · N = 60,5 · diferença 21,5**. Base: **3.285 empresas · 499 A / 1.032 B / 1.754 C**.

## Pré-requisitos (conferir antes; se faltar, parar e avisar)
- `python -c "import pandas, openpyxl"` funciona.
- `leads_scored.csv`, `empresas_cadastro.csv`, `leads_qualificados.csv` na pasta.
- `EXP_2025_MUN.csv` e `IMP_2025_MUN.csv` (sem eles o sinal comex some e o backtest não vale).
- `revisao_top30.xlsx` (sem ele **não existe backtest**: diga isso, e a mudança só pode entrar como coluna informativa).

## Passos
1. Guardar a base atual para comparar (fora do Git, na pasta temporária):
   `copy base_v3.csv <scratchpad>\base_v3_antes.csv`
2. Rodar e guardar o log:
   `python score_v3.py > <scratchpad>\score_log.txt 2>&1`
3. Ler no log a seção **[8] Backtest**: `score_v3_medio` das linhas S e N, e a tabela "Comex por decisão".
   Calcular S − N e comparar com 21,5. Conferir também os avisos ("[aviso]", cobertura, municípios sem par).
4. Comparar as bases:
   `python .claude/skills/backtest-score/scripts/comparar_base.py --antes <scratchpad>\base_v3_antes.csv --depois base_v3.csv --lista piloto_lista.txt`
5. Reportar em português, com os comandos usados:
   - S, N, diferença (antes → depois) e o veredito: **mantém** (não piorou) ou **reverte / vira coluna informativa**.
   - Totais e graus contra a referência; contas da carteira fixa que sumiram (alerta grave).
6. Se reverter: desfazer a mudança no `config.py` e rodar `python score_v3.py` de novo para voltar a base.
7. Se mantiver: atualizar a referência no CLAUDE.md (números e data) e chamar o agente `revisor-score` antes do commit.

## Nunca
- Gerar a carteira do piloto pelo ranking para "ver como ficaria": a carteira é sempre `--lista piloto_lista.txt`.
- Dizer que melhorou sem ter o número do [8] na mão.
