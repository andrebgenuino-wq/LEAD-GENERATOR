# CLAUDE.md — RegenLeads (B2B Sales Intelligence Engine)

> Nome do produto: **RegenLeads** (decidido em 28/11/2026; antes "Lead-generator"). Use em docs, apresentação e telas novas.
> **Exceção:** o valor `Origem = "Lead Generator"` (config.ORIGEM_PADRAO e planilha do piloto) é chave de atribuição no RD
> e não muda para o piloto. Trocar só em carteira nova, combinado com o cliente.

Base de contas para prospecção de um **agente de cargas** (forte em marítimo/contêiner), feita com dados públicos
(Receita Federal + MDIC Comex Stat), com score próprio, cockpit HTML offline e exportação para o RD Station.
Dono: André (analista de comex, aprendendo Python). Fale em português, de forma direta; explique o que mudou e por quê.

Contexto completo: `PROJETO_LEAD_GENERATOR_COMPILADO.md` · método de scoring: `PLAYBOOK_SCORING.md` ·
plano do piloto: `PILOTO_SEMANA1.md` · ordem de execução: `README.md`.

## Pipeline

```
python expandir_base.py         # Receita (.zip/extraídos) → leads_qualificados.csv, leads_scored.csv, empresas_cadastro.csv
python score_v3.py              # filtros + score v3 + sinal comex (MDIC) → base_v3.csv / .xlsx / _filtrados.csv
python gerar_html.py --lista piloto_lista.txt --nome "Piloto - Contêiner (top 50)"
python gerar_planilha_piloto.py --vendedores "A,B,C,D,E"
python analisar_retornos.py     # retornos dos vendedores → insights_consolidado.csv + relatorio_retornos.md
python analisar_rd.py --planilha piloto_semana1.xlsx   # export do RD (pasta rd/) → placar_rd.csv + aba Placar
python tests/rodar_testes.py    # testes (cópia temporária; não sobrescreve nada). Rodar antes de cada commit de código
```

Instalar dependências: `python -m pip install -r requirements.txt` (testes também precisam do Playwright, ver o arquivo).
Papéis: **André** = dono do produto e da relação com a diretora · **CTO** (usuário destas sessões) = código, stack e arquitetura.

## Ciclo de lapidação

Cockpit coleta 6 insights estruturados por conta (lista fixa em `config.py` → INSIGHTS) e grava cada um no
histórico como evento (campo/de/para). O RD recebe os mesmos campos no export (uma digitação só).
`analisar_retornos.py` cruza os retornos com a base: os retornos reais são o backtest que vale mais que a
revisão manual de 53 contas. Antes de commitar mudança de score ou cockpit, chame o agente `revisor-score`.

## Regras que não podem ser quebradas

1. **Todas as regras de negócio ficam em `config.py`** (CNAEs, pontos, faixas de capital, segmentos, CNAE→SH4, filtros,
   países de bandeira, rateio do FOB). Não duplicar tabelas dentro dos scripts.
2. **Mudou o score → rodar `python score_v3.py` e olhar o backtest [8]** (revisão manual em `revisao_top30.xlsx`).
   Referência atual: S = 82,0 · N = 60,5 (diferença 21,5). Só manter uma mudança se a diferença S − N **não piorar**.
   Se a mudança não puder ser validada pelo backtest, ela entra como coluna informativa, fora do score.
3. **Carteira entregue é FIXA.** O piloto sai sempre de `piloto_lista.txt` (`--lista`), nunca do ranking. A atribuição
   de comissão depende da lista. Trocar conta só antes da entrega, registrando o motivo no próprio arquivo.
4. **Sinal comex é INFERÊNCIA** (município × SH4 ÷ concorrentes). O MDIC não publica exportador/importador por CNPJ.
   Nunca apresentar como fato sobre a empresa; `conteineres_ano_est` serve só para ordenar, nunca para mostrar ao cliente.
5. **LGPD:** retornos dos vendedores, exports do RD, histórico, insights e planilhas com contatos **nunca** vão para o Git
   (ver `.gitignore`). Dados licenciados de clientes (estatística de TEU da diretora, Global Wits) nunca entram no pipeline.
6. Não apagar arquivos da Receita/MDIC da pasta (são grandes e demoram para baixar de novo).

## Como trabalhar aqui

- Antes de editar, ler o trecho do script envolvido; mudanças pequenas e testadas.
- Depois de cada mudança que funcionou: `git add .` e `git commit -m "o que mudou"`.
- Ao gerar qualquer saída, mostrar o comando usado (o André roda e gera a versão dele também).
- Conferir números do output contra a referência antes de dizer que está pronto:
  base_v3 = 3.285 empresas · graus 499 A / 1.032 B / 1.754 C · piloto = 50 contas sem aviso de CNPJ faltando.

## Estado (24/11/2026)

- Cockpit com aba Insights, campos estruturados e datas em horário local (antes saía em UTC: 21h+ virava dia seguinte).

- Score v3.1 + reparos: bandeira de navio descartada, efeito trading/porto (FOB > 50× capital → Baixa),
  rateio do FOB proporcional ao capital, faixa de capital até R$1M = 0 ponto, grafia Paraty.
- Receita: só arquivos 0-2 (Empresas 3-9 pendentes → cobertura de Empresas ~68%).
- Código congelado até o piloto (reunião com a diretora em 26/11; gate em 09/12 = apresentação do MVP).
  Exceções permitidas no congelamento: material do piloto, reparos sem efeito no resultado e scripts novos de leitura
  (ex.: `analisar_rd.py`, 28/11). Score, filtros e geradores não mudam.
- `analisar_rd.py` ainda não foi validado com export real do RD (colunas, etapas e status no config, seção 6: PROVISÓRIO). Backlog depois disso:
  calibrar score com retorno do RD → modal provável por UF → leitura do RD/placar → radar mensal da Receita.
