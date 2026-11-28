# PLAYBOOK DE SCORING — B2B Sales Intelligence Engine
### Método aprendido no projeto Lead-generator (agente de cargas), pronto para reaplicar a um novo ICP

Versão: outubro/2026 · Origem: projeto Lead-generator (pasta `C:\Users\Usuario\Documents\Lead-generator`)

---

## 0. Como usar este arquivo

Cole no primeiro chat do novo projeto: *"Lê o PLAYBOOK_SCORING.md: é o método que validei no projeto anterior. O novo ICP é [descrever]. Vamos adaptar."*

O que **se reaproveita igual**: arquitetura do pipeline, regras de qualidade, validação, cockpit, ciclo com CRM.
O que **muda por ICP**: lista de CNAEs, pesos, sinal externo de intenção (no projeto anterior: comércio exterior via MDIC), filtros de ruído do setor, perfil de abordagem.

---

## 1. Princípios (valem para qualquer ICP)

1. **Otimizar para qualidade × resultado comercial, não para volume de leads.**
2. **Sempre distinguir DADO / INFERÊNCIA / ESTIMATIVA / CONFIRMADO.** Inferência entra marcada como inferência, nunca vendida como fato.
3. **Capital social é termostato, não termômetro.** Serve para separar o micro do resto; não mede faturamento. S.A. antigas e cooperativas têm capital simbólico.
4. **O score tem que medir o que paga.** No projeto anterior a comissão era por contêiner (FCL) e o score mediu valor em US$ — resultado: o topo ficou cheio de farmacêuticas que embarcam por aéreo. Definir antes: *qual unidade gera receita para mim?*
5. **Nada é apagado.** Tudo que sai da base vai para `*_filtrados.csv` com o motivo. Auditável e recuperável.
6. **Validar com revisão humana antes de escalar.** Revisão de 60 contas revelou 4 falhas estruturais que nenhuma métrica mostraria.
7. **Primeiro vende, depois automatiza.** Ferramenta à frente da validação comercial é risco, não progresso.

---

## 2. Arquitetura do pipeline

```
Receita Federal (Estabelecimentos 0-9 + Empresas 0-9)
   │  1. ativos (situação 02) + CNAE principal na lista industrial
   │  2. junta Empresas: razão social, natureza jurídica, capital, porte
   │  3. porte 03 (EPP) ou 05 (Demais)
   │  4. CNAE prioritário + nome do município (MUNICCSV da Receita)
   ▼
leads_scored.csv  (score v1, uma linha por ESTABELECIMENTO)
   │  score_v3.py
   │  5. filtros de ruído (natureza, falência, food service, sede no exterior)
   │  6. porte mínimo (com isenções)
   │  7. sinal externo de intenção (MDIC município × produto) — INFERÊNCIA
   │  8. score composto + deduplicação por raiz do CNPJ + graus por percentil
   │  9. backtest contra a revisão humana
   ▼
base_v3.csv (uma linha por EMPRESA) + base_v3_filtrados.csv (com motivo)
   │  gerar_html.py
   ▼
cockpit_<carteira>.html (pesquisa e qualificação, offline)
   │  exportação
   ▼
CRM (RD Station) — relacionamento e funil  →  retorno volta para a base e recalibra o score
```

Números do projeto anterior (arquivos Estabelecimentos 0-2, Empresas 0-2):
226.481 ativos industriais → 27.626 com porte → 4.250 CNAE prioritário → **3.379 empresas** (508 A · 1.036 B · 1.835 C).

---

## 3. Fontes de dados

| Fonte | O que dá | Observações |
|---|---|---|
| Receita Federal — dados abertos CNPJ (pasta do mês, ex.: 2026-09) | Estabelecimentos, Empresas, CNAE, município | Gratuito. Arquivos **0 a 9**; o 0 é o maior (~30 mi linhas); 1-9 têm ~4,75 mi cada. **Estabelecimentos e Empresas NÃO seguem a mesma divisão**: baixar Empresas 0-9 completos sempre (cobertura com só 0-2 foi 68%). Ler direto do .zip. |
| MDIC — Comex Stat, base bruta **por município + SH4** | Exportação/importação por cidade do domicílio fiscal × produto × país, US$ FOB e kg | `https://www.gov.br/mdic/pt-br/assuntos/comercio-exterior/estatisticas/base-de-dados-bruta` · seção "Município da empresa" (layout com CO_MUN e SH4). Não abrir no Excel. |
| MDIC — tabelas auxiliares | Países, municípios | `https://balanca.mdic.gov.br/balanca/bd/tabelas/PAIS.csv` · `.../UF_MUN.csv` |
| IBGE — DTB | Municípios (fallback) | Código do MDIC difere do IBGE em SP(34), GO(53), MS(52), DF(54): detectar e corrigir automaticamente. |
| **Não existe mais** | Lista de exportadoras/importadoras por CNPJ do MDIC | Descontinuada por sigilo fiscal. Não perder tempo procurando. |

### Layouts da Receita (sem cabeçalho, `;`, latin-1)
- **Estabelecimentos**: 0 cnpj_basico · 1 ordem · 2 dv · 3 matriz/filial · 4 nome_fantasia · 5 situação (02 = ativa) · 10 data_início · 11 CNAE principal · 12 CNAEs secundários · 19 UF · 20 município
- **Empresas**: 0 cnpj_basico · 1 razão social · 2 natureza jurídica · 4 capital social (vírgula decimal) · 5 porte (01 micro · 03 EPP · 05 demais)
- **MUNICCSV**: código Receita (4 dígitos) ; nome

---

## 4. Score — evolução e regras finais

### v1 (base inicial)
`CNAE (10-40) + Porte (15/30) + UF (20/12/5) + Bônus nome fantasia (10/5)` · A ≥ 80, B ≥ 60, C < 60
Problema: **45% da base virou Grau A** (só 4 valores de CNAE, porte binário). Não discriminava.

### v2
Graus por percentil (top 15% = A). Resolveu a distribuição, mas não a qualidade: contas aprovadas e descartadas na revisão tinham o mesmo score (94,5 × 95,2).

### v3.1 (atual, validado)
```
score = 100 × (pts_cnae + pts_porte + pts_uf + pts_bonus + pts_sinal) / máximo
```
| Componente | Regra |
|---|---|
| pts_cnae | Tier do CNAE (40/30/20/10). Setor que falhou na revisão tem peso reduzido (cosméticos × 0,5). |
| pts_porte | **Capital social em faixas**: até 1M = 5 · 1-10M = 15 · 10-100M = 25 · 100M+ = 20 (hipótese: gigante tem fornecedor global; validar). |
| pts_uf | Herdado do v1. |
| pts_bonus | Herdado do v1. |
| pts_sinal | Sinal externo de intenção em terços: Alta 20 · Média 12 · Baixa 5 · Sem sinal 0. |

**Graus:** por percentil (A = top 15%, B = até 50%), **empates ficam juntos** (corta por valor de score, não por posição).

**Porte mínimo (vai para C e não recebe sinal):** capital < R$ 100 mil (R$ 1 mi no CNAE 1096). **Isentas:** S.A. (2046, 2054), cooperativa (2143) e empresa com mais de uma unidade.

**Filtros (vão para `*_filtrados.csv` com motivo):**
- Natureza jurídica não empresarial (código não iniciado por 2) — associações, órgãos públicos.
- Recuperação judicial / falência / liquidação (pela razão social).
- Food service registrado como indústria (CNAE 1096 + nomes: marmita, refeições, salgados, lanches, pizza, confeitaria, açaí…).
- Sede no exterior (UF = EX).
- **Candidato a próximo filtro:** holdings ("Participações") com CNAE industrial.

**Deduplicação:** pela raiz do CNPJ (8 dígitos), fica a unidade de maior score (preferência matriz); guarda nº de unidades e cidades.

### Sinal externo de intenção (no projeto anterior: comex)
```
sinal da empresa = (FOB exportado + importado do MUNICÍPIO no SH4 do setor)
                   ÷ nº de empresas do mesmo CNAE no mesmo município
```
Classificado em terços entre quem tem sinal positivo. Exige uma tabela **CNAE (classe 4 dígitos) → SH4**, montada à mão (~40 classes).
Sempre rotulado **INFERÊNCIA**: o MDIC registra no domicílio fiscal, não na fábrica, e não identifica a empresa.

### Validação (backtest)
Revisão manual de 60 contas (S = manteria / N = descartaria). Critério: score médio das S acima das N, e S com mais sinal.

| Versão | Score médio S | Score médio N | Sinal Alta S | Sinal Alta N |
|---|---|---|---|---|
| v1 | 93,6 | 95,2 | — | — |
| v3 (sem sinal) | 71,7 | 57,8 | — | — |
| v3 (com MDIC) | 83,5 | 66,3 | 17/30 | 5/23 |
| **v3.1** | **83,7** | **63,9** | **18/30** | **4/23** |

Base expandida (contas novas × originais): % Grau A 13,8 × 16,6 · capital mediano igual · score médio 56,2 × 56,7 → qualidade mantida.

---

## 5. Erros que já custaram caro (não repetir)

1. **Coluna desalinhada no ETL**: `empresas_alvo.csv` tinha CNAEs secundários na coluna "municipio". A contagem de concorrentes deu 1 para todas as empresas e lanchonetes herdaram toda a exportação da cidade. → **Validar o formato de toda coluna usada em join** (ex.: município tem 4 dígitos numéricos?).
2. **Similaridade de nome sem trava**: corrigir grafia de município casou cidades diferentes (Macaubal → Macatuba). → Comparar contra a lista **completa** de municípios, cutoff alto (0,92), sempre dentro da mesma UF. Preferir ficar sem par a casar errado.
3. **Base por estabelecimento, não por empresa**: Braskem aparecia 5 vezes. → Deduplicar pela raiz do CNPJ antes de entregar.
4. **Score sem piso de porte**: empresa com R$ 2 mil de capital virou Grau B somando CNAE + UF + bônus + sinal. → Porte mínimo como trava, não só como peso.
5. **Medir valor quando a receita é volume**: ver princípio 4.
6. **Assumir que fonte ainda existe**: lista do MDIC por CNPJ foi descontinuada. Checar antes de construir em cima.
7. **Arquivos com nome trocado**: baixar e renomear confundiu "por NCM" com "por município". → Script reconhece arquivos pelas **colunas**, não pelo nome.
8. **Excel abre CSV grande e perde linhas**: dados brutos só via pandas.

---

## 6. Cockpit e ponte com o CRM (reaproveitável)

- **Cockpit HTML offline, um arquivo por carteira** (dados embutidos; abre com dois cliques). Lista + ficha lateral, filtros, busca, "Próxima conta" (Ctrl+Enter), progresso.
- **Ficha**: dados da empresa, sinal com selo de inferência, **perfil + motivo para abordar + pergunta de abertura** por segmento, 3 links de pesquisa (página da empresa no LinkedIn · Google Maps para telefone · busca de pessoas: `site:linkedin.com/in "<empresa>" (importação OR exportação OR "supply chain")` — buscas com cargo ficaram imprecisas; termos de área + nome da empresa funcionaram).
- **Campos**: status, contato, cargo, e-mail validado, telefone, LinkedIn, **fonte do contato** (Apollo/Links — mede se vale pagar Apollo), sinal confirmado?, objeção, próxima ação.
- **Histórico** automático (status, contatos, links, anotações, exportações) com exportação para Excel. Serve de prova de atribuição.
- **Exportações**: CSV no layout do CRM (com **CNPJ como chave**, **Origem** e **Data de entrega** para proteger atribuição/comissão), planilha completa, arquivo de retorno (.json) para backup e consolidação.
- **Divisão de papéis**: cockpit = pesquisa e qualificação; CRM = relacionamento e funil; o retorno do CRM volta para a base e recalibra o score. Evita "dois CRMs".
- Limite conhecido: dados no localStorage do navegador → exportar retorno no fim do dia.

---

## 7. Checklist para adaptar a um novo ICP

1. **Definir a unidade de receita** (contêiner? contrato? assinatura? tonelada?) — o score tem que medir isso.
2. **Lista de CNAEs**: ampla (universo) e prioritária com tiers. Validar com 10 empresas conhecidas do ICP: elas aparecem?
3. **Sinal externo de intenção**: qual dado público indica que a empresa *precisa* do que se vende? (MDIC, ANTAQ, licitações, vagas, BNDES, licenças ambientais, ANVISA, ANP…) Rotular como inferência.
4. **Porte mínimo** e isenções adequados ao ICP.
5. **Filtros de ruído do setor**: rodar, olhar o topo da lista, achar o "food service" do novo setor.
6. **Revisão humana de 60 contas** (30 do topo + 30 do meio) com coluna Manter S/N → backtest.
7. **Perfil de abordagem por segmento** (motivo + pergunta de abertura).
8. **Carteira piloto de 30-50 contas**, acordo de atribuição definido antes da entrega.

---

## 8. Scripts do projeto anterior (reaproveitáveis como base)

| Script | Função |
|---|---|
| `expandir_base.py` | Pipeline Receita completo, lendo .zip, com checkpoint por arquivo e score v1 |
| `score_v3.py` | Filtros, porte mínimo, sinal MDIC, score v3.1, dedup, graus, backtest |
| `gerar_html.py` | Cockpit por carteira (`--segmento --grau --comex --uf --limite --vendedor --nome`) |
| `gerar_excel_crm.py` | Excel com abas Contas, Segmentos, Destinos, Funil, Mapeamento CRM |

Para o novo projeto: copiar para a pasta nova e trocar **listas de CNAE, tabela CNAE→sinal, pesos, filtros e textos de abordagem**. A estrutura não muda.

---

## 9. Próximos passos que ficaram abertos no projeto anterior (referência)

- Score v4: volume real (TEU por empresa) se a estatística da cliente vier por CNPJ; modal provável por conta.
- Cruzar a base de contatos da cliente: excluir contas já trabalhadas e aprender com conversões reais.
- Script de análise do histórico dos vendedores; motivo de descarte com opções fixas.
- CNAEs secundários (ex.: atacadista/importação) como sinal adicional — dado já capturado.
