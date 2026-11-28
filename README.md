# RegenLeads — B2B Sales Intelligence Engine

*(antes "Lead-generator"; o campo Origem no RD continua "Lead Generator" nas carteiras já entregues)*

Base de contas para prospecção de um agente de cargas, a partir de dados abertos (Receita Federal + MDIC).
Contexto completo: `PROJETO_LEAD_GENERATOR_COMPILADO.md` · método: `PLAYBOOK_SCORING.md`.

## Ordem de execução (uma linha por vez no terminal)

```
python expandir_base.py      # Receita → leads_scored.csv + empresas_cadastro.csv (lê os .zip; retoma se interromper)
python score_v3.py           # filtros + score v3.1 + sinal comex → base_v3.csv, base_v3_filtrados.csv
python gerar_html.py --lista piloto_lista.txt --nome "Piloto - Contêiner (top 50)"   # piloto: carteira FIXA
python gerar_html.py --segmento "Plásticos e Resinas,Borracha e Pneus" --grau A,B --comex "Alta,Média" --limite 100 --nome "Carteira 2"   # carteira nova pelo ranking
python gerar_planilha_piloto.py --vendedores "A,B,C,D,E"   # planilha do piloto (lista fixa) + importação RD
python gerar_excel_crm.py    # planilha CRM-ready (opcional)
python analisar_retornos.py  # lê retorno_*.json dos vendedores → insights_consolidado.csv + relatorio_retornos.md
python analisar_rd.py --planilha piloto_semana1.xlsx   # export do RD em rd/ → placar_rd.csv, resultado_rd.csv e aba Placar
python tests/rodar_testes.py # testes do cockpit, da planilha e do placar (rodam numa cópia temporária)
```

Instalação: `python -m pip install -r requirements.txt`.

**Cockpit por vendedor:** gere um arquivo por vendedor com `--vendedor "Nome"`. Sem isso, os 5 retornos saem com o mesmo nome
(`..._geral_...json`) e um sobrescreve o outro. Mudar o nome do vendedor muda onde o navegador guarda os dados: quem já
trabalhou num arquivo antigo exporta o retorno e usa **Importar** no arquivo novo.

## Ciclo de melhoria (lapidação da base)

1. Vendedor trabalha no cockpit e preenche "O que você descobriu" (comex, modal, contêineres/mês, quem compra
   o frete, decisor, motivo de perda). Cada resposta vira um evento estruturado no histórico (campo, de, para).
2. Toda semana: cada vendedor clica **Exportar retorno** e manda o `.json`; salve em `retornos/`.
3. `python analisar_retornos.py` → `relatorio_retornos.md` mostra onde o score acertou e errou.
4. Ajuste no `config.py` → `python score_v3.py` → backtest → agente `revisor-score` → commit.

Os campos de insight ficam em `config.py` (INSIGHTS): cockpit, export do RD, planilha e análise leem de lá.

## Carteiras entregues são fixas

Depois que uma carteira vai para o cliente, ela é gerada sempre pela **lista** (`--lista arquivo.txt`, um CNPJ raiz por linha),
nunca pelo ranking: qualquer ajuste no score mudaria as contas e bagunçaria a atribuição de comissão.
`--excluir` tira contas de uma carteira nova antes da entrega.

## Colunas de volume (teste)

`conteineres_ano_est` e `volume_sinal` (base_v3) estimam contêineres pelo kg do MDIC ÷ concorrentes ÷ toneladas por contêiner
do segmento. **Não entram no score** (no backtest de nov/2026 não separaram melhor que o FOB) e o número é teto do
município, não da empresa: usar só para ordenar carteiras de contêiner, nunca mostrar ao cliente.

## Onde mudar as regras

**Tudo em `config.py`**: CNAEs (universo e prioritários), pontos do score, segmentos, tabela CNAE → SH4,
porte mínimo, filtros (falência, food service, holdings) e os textos de abordagem do cockpit.
Não editar essas tabelas dentro dos scripts.

Se a lista de CNAEs mudar, o `expandir_base.py` percebe e reprocessa os arquivos sozinho.

## Entradas esperadas na pasta

| Arquivo | Origem |
|---|---|
| `Estabelecimentos0..9.zip`, `Empresas0..9.zip` | Receita Federal, dados abertos CNPJ (mesmo mês) |
| `*.MUNICCSV` | Receita (tabela de municípios) |
| `cnaes_industriais.csv`, `cnaes_alvo.csv` | listas do projeto (versionadas) |
| `EXP_2025_MUN.csv`, `IMP_2025_MUN.csv` | MDIC Comex Stat, base bruta por município + SH4 |
| `PAIS.csv`, `UF_MUN.csv` (opcional) | MDIC, tabelas auxiliares |
| `RELATORIO_DTB_BRASIL_MUNICIPIO.xls` | IBGE (fallback de municípios) |
| `revisao_top30.xlsx` | revisão manual (backtest) |

## Git

Só código e configuração vão para o repositório (ver `.gitignore`). Dados brutos são baixáveis de novo;
retornos dos vendedores e exports de CRM têm dados pessoais e **nunca** são versionados.
