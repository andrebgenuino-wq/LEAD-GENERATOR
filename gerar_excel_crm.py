"""
Lead-generator — Excel CRM-ready (a partir do base_v3.csv)

Abas:
  Como usar        legenda, fluxo de status, o que é INFERÊNCIA
  Contas           1 linha por empresa: identificação → inteligência → 3 links → campos de CRM
  Segmentos        resumo por segmento (fórmulas, atualiza sozinho)
  Funil            contagem por status (fórmulas)
  Mapeamento CRM   de-para das colunas para importação no RD Station

Uso: python gerar_excel_crm.py
Saída: lead_generator_crm.xlsx
"""
import re
from datetime import date
from pathlib import Path
from urllib.parse import quote_plus

import pandas as pd
from openpyxl import Workbook
from openpyxl.formatting.rule import CellIsRule, DataBarRule
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation

PASTA = Path(__file__).parent
BASE = PASTA / "base_v3.csv"
SAIDA = PASTA / "lead_generator_crm.xlsx"
F = "Arial"

from config import SEGMENTO, STATUS, FONTE, CONF_COMEX, SUFIXOS


# ---------------- helpers ----------------
def so_dig(x):
    return re.sub(r"\D", "", str(x)) if pd.notna(x) else ""


def num(x):
    v = pd.to_numeric(str(x).replace(",", "."), errors="coerce") if pd.notna(x) else None
    return None if v is None or pd.isna(v) else float(v)


def nome_busca(lin):
    nf = lin.get("nome_fantasia")
    if pd.notna(nf) and str(nf).strip():
        return str(nf).strip()
    rs = re.sub(SUFIXOS, " ", str(lin["razao_social"]), flags=re.I)
    return re.sub(r"\s+", " ", rs).strip(" .-")


def links(lin):
    nome = nome_busca(lin)
    local = " ".join(str(x) for x in (lin.get("nome_municipio"), lin.get("uf")) if pd.notna(x))
    g = "https://www.google.com/search?q="
    return [
        ("empresa", g + quote_plus(f"{lin['razao_social']} site:linkedin.com/company")),
        ("telefone", "https://www.google.com/maps/search/?api=1&query=" + quote_plus(f"{nome} {local}")),
        ("pessoas", g + quote_plus(
            f'site:linkedin.com/in "{nome}" (importação OR exportação OR "supply chain")')),
    ]


# ---------------- dados ----------------
df = pd.read_csv(BASE, sep=";", dtype=str, encoding="utf-8-sig")
df["classe_cnae"] = df["cnae_principal"].str.zfill(7).str[:4]
df["segmento"] = df["classe_cnae"].map(SEGMENTO).fillna("Outros")

desc = {}
arq_cnae = PASTA / "cnaes_alvo.csv"
if arq_cnae.exists():
    t = pd.read_csv(arq_cnae, dtype=str, sep=None, engine="python")
    desc = dict(zip(t["codigo"].map(so_dig).str.zfill(7), t["descricao"].str.strip()))
df["cnae_descricao"] = df["cnae_principal"].str.zfill(7).map(desc).fillna("")
df["score_v3"] = pd.to_numeric(df["score_v3"], errors="coerce")

# destinos nacionais por segmento (gerado pelo score_v3.py)
dest = None
arq_dest = PASTA / "destinos_mdic.csv"
if arq_dest.exists():
    d = pd.read_csv(arq_dest, sep=";", dtype=str, encoding="utf-8-sig")
    d["segmento"] = d["classe_cnae"].str.zfill(4).map(SEGMENTO).fillna("Outros")
    for c in ("fob", "kg"):
        d[c] = pd.to_numeric(d[c], errors="coerce").fillna(0)
    # um SH4 pode servir a 2 classes do mesmo segmento: conta uma vez só
    d = d.drop_duplicates(["segmento", "sh4", "co_pais"])
    dest = d.groupby(["segmento", "pais"], as_index=False)[["kg", "fob"]].sum()
    dest["ton"] = dest["kg"] / 1000
    dest["pct"] = dest["ton"] / dest.groupby("segmento")["ton"].transform("sum")
    dest = dest.sort_values(["segmento", "ton"], ascending=[True, False])
    dest["rank"] = dest.groupby("segmento").cumcount() + 1
df = df.sort_values("score_v3", ascending=False).reset_index(drop=True)

# ---------------- layout da aba Contas ----------------
# (cabeçalho, largura, grupo)
COLS = [
    ("#", 6, "id"), ("Grau", 6, "id"), ("Score", 8, "id"), ("Segmento", 18, "id"),
    ("Atividade (CNAE)", 34, "id"), ("Razão social", 38, "id"), ("Nome fantasia", 22, "id"),
    ("CNPJ", 19, "id"), ("UF", 5, "id"), ("Município", 18, "id"),
    ("Capital social", 16, "intel"), ("Faixa de capital", 12, "intel"), ("Unidades", 9, "intel"),
    ("Sinal comex", 11, "intel"), ("Exportação do município no setor", 17, "intel"),
    ("Importação do município no setor", 17, "intel"), ("Principais destinos", 26, "intel"),
    ("LinkedIn empresa", 10, "link"), ("Telefone (Maps)", 10, "link"), ("Pessoas comex", 10, "link"),
    ("Status", 16, "crm"), ("Contato — nome", 22, "crm"), ("Cargo", 20, "crm"),
    ("E-mail", 26, "crm"), ("Telefone", 15, "crm"), ("LinkedIn do contato", 18, "crm"),
    ("Fonte do contato", 13, "crm"), ("Comex confirmado?", 14, "crm"),
    ("Objeção / feedback", 30, "crm"), ("Próxima ação", 22, "crm"), ("Data próx. ação", 12, "crm"),
    ("Pts CNAE", 8, "tec"), ("Pts porte", 8, "tec"), ("Pts UF", 7, "tec"), ("Pts bônus", 8, "tec"),
    ("Pts comex", 8, "tec"), ("Score v1", 8, "tec"), ("Grau v1", 7, "tec"),
]
CORES = {"id": "1F3864", "intel": "375623", "link": "7F6000", "crm": "833C0B", "tec": "595959"}
TITULO_GRUPO = {"id": "IDENTIFICAÇÃO", "intel": "INTELIGÊNCIA (Receita + MDIC)", "link": "PESQUISA",
                "crm": "CRM — PREENCHER", "tec": "COMPOSIÇÃO DO SCORE"}
idx = {c[0]: i + 1 for i, c in enumerate(COLS)}
L = lambda nome: get_column_letter(idx[nome])

wb = Workbook()
ws = wb.active
ws.title = "Contas"
borda = Border(*(Side(style="thin", color="D9D9D9"),) * 4)
amarelo = PatternFill("solid", start_color="FFF2CC")

ws["A1"] = "B2B Sales Intelligence Engine — Base de contas v3"
ws["A1"].font = Font(name=F, bold=True, size=14)
ws["A2"] = (f"{len(df):,} empresas · gerado em {date.today():%d/%m/%Y} · "
            "Comex = INFERÊNCIA pelo município (ver aba Como usar)").replace(",", ".")
ws["A2"].font = Font(name=F, italic=True, size=9, color="595959")

# linha 3: faixas de grupo ; linha 4: cabeçalhos
inicio = None
for i, (_, _, g) in enumerate(COLS + [(None, None, None)], start=1):
    if inicio is None:
        inicio, grupo = i, g
    elif g != grupo:
        ws.merge_cells(start_row=3, start_column=inicio, end_row=3, end_column=i - 1)
        c = ws.cell(3, inicio, TITULO_GRUPO[grupo])
        c.font = Font(name=F, bold=True, color="FFFFFF", size=9)
        c.fill = PatternFill("solid", start_color=CORES[grupo])
        c.alignment = Alignment(horizontal="center")
        inicio, grupo = i, g
for j, (cab, larg, g) in enumerate(COLS, start=1):
    c = ws.cell(4, j, cab)
    c.font = Font(name=F, bold=True, color="FFFFFF", size=9)
    c.fill = PatternFill("solid", start_color=CORES[g])
    c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
    ws.column_dimensions[get_column_letter(j)].width = larg
ws.row_dimensions[4].height = 36

for i, lin in df.iterrows():
    r = i + 5
    valores = {
        "#": i + 1, "Grau": lin["grade_v3"], "Score": num(lin["score_v3"]),
        "Segmento": lin["segmento"], "Atividade (CNAE)": lin["cnae_descricao"] or lin["cnae_principal"],
        "Razão social": lin["razao_social"],
        "Nome fantasia": lin["nome_fantasia"] if pd.notna(lin["nome_fantasia"]) else None,
        "CNPJ": lin["cnpj"], "UF": lin["uf"], "Município": lin["nome_municipio"],
        "Capital social": num(lin["capital_social"]), "Faixa de capital": lin["faixa_capital"],
        "Unidades": num(lin["n_estabelecimentos_base"]), "Sinal comex": lin["comex_sinal"],
        "Exportação do município no setor": num(lin["fob_exp_mun_usd"]),
        "Importação do município no setor": num(lin["fob_imp_mun_usd"]),
        "Principais destinos": lin["paises_top3_exp"] if pd.notna(lin["paises_top3_exp"]) else None,
        "Status": "Novo",
        "Comex confirmado?": "Inferência" if lin["comex_sinal"] in ("Alta", "Média", "Baixa") else None,
        "Pts CNAE": num(lin["pts_cnae"]), "Pts porte": num(lin["pts_porte"]), "Pts UF": num(lin["pts_uf"]),
        "Pts bônus": num(lin["pts_bonus"]), "Pts comex": num(lin["pts_comex"]),
        "Score v1": num(lin["account_fit_score"]), "Grau v1": lin["account_grade"],
    }
    for nome, v in valores.items():
        ws.cell(r, idx[nome], v)
    for (txt, url), nome in zip(links(lin), ("LinkedIn empresa", "Telefone (Maps)", "Pessoas comex")):
        c = ws.cell(r, idx[nome], txt)
        c.hyperlink = url
for r in range(5, 5 + len(df)):
    for j, (nome, _, g) in enumerate(COLS, start=1):
        c = ws.cell(r, j)
        c.border = borda
        if g == "link":
            c.font = Font(name=F, size=9, color="0563C1", underline="single")
        else:
            c.font = Font(name=F, size=9)
        if g == "crm":
            c.fill = amarelo

fim = 4 + len(df)
fmt = {"Capital social": '"R$" #,##0', "Exportação do município no setor": '"US$" #,##0',
       "Importação do município no setor": '"US$" #,##0', "Data próx. ação": "dd/mm/yyyy",
       "Score": "0", "Unidades": "0"}
for nome, f in fmt.items():
    for r in range(5, fim + 1):
        ws.cell(r, idx[nome]).number_format = f
for nome in ("#", "Grau", "Score", "UF", "Unidades", "Sinal comex", "Fonte do contato"):
    for r in range(5, fim + 1):
        ws.cell(r, idx[nome]).alignment = Alignment(horizontal="center")

# listas suspensas
for nome, opcoes in (("Status", STATUS), ("Fonte do contato", FONTE), ("Comex confirmado?", CONF_COMEX)):
    dv = DataValidation(type="list", formula1='"' + ",".join(opcoes) + '"', allow_blank=True)
    ws.add_data_validation(dv)
    dv.add(f"{L(nome)}5:{L(nome)}{fim}")

# cores condicionais
def regra(col, valor, cor, fonte="000000"):
    ws.conditional_formatting.add(
        f"{L(col)}5:{L(col)}{fim}",
        CellIsRule(operator="equal", formula=[f'"{valor}"'],
                   fill=PatternFill("solid", start_color=cor), font=Font(color=fonte, bold=True)))

regra("Grau", "A", "C6EFCE", "006100"); regra("Grau", "B", "FFEB9C", "9C5700"); regra("Grau", "C", "F2F2F2", "7F7F7F")
regra("Sinal comex", "Alta", "C6EFCE", "006100"); regra("Sinal comex", "Média", "FFEB9C", "9C5700")
regra("Sinal comex", "Baixa", "FCE4D6", "843C0C")
regra("Status", "Cliente", "C6EFCE", "006100"); regra("Status", "Descartado", "F2F2F2", "7F7F7F")
regra("Status", "Reunião", "DDEBF7", "1F4E78"); regra("Status", "Proposta", "DDEBF7", "1F4E78")
ws.conditional_formatting.add(f"{L('Score')}5:{L('Score')}{fim}",
                              DataBarRule(start_type="num", start_value=0, end_type="num",
                                          end_value=100, color="5B9BD5"))

ws.freeze_panes = ws.cell(5, idx["Razão social"] + 1)
ws.auto_filter.ref = f"A4:{get_column_letter(len(COLS))}{fim}"
for j, (_, _, g) in enumerate(COLS, start=1):          # composição do score recolhida
    if g == "tec":
        ws.column_dimensions[get_column_letter(j)].outlineLevel = 1
        ws.column_dimensions[get_column_letter(j)].hidden = True
ws.sheet_properties.outlinePr.summaryRight = False


# ---------------- aba Segmentos ----------------
def cabecalho(wsx, linha, titulos, larguras):
    for j, (t, w) in enumerate(zip(titulos, larguras), start=1):
        c = wsx.cell(linha, j, t)
        c.font = Font(name=F, bold=True, color="FFFFFF", size=10)
        c.fill = PatternFill("solid", start_color="1F3864")
        c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        wsx.column_dimensions[get_column_letter(j)].width = w
    wsx.row_dimensions[linha].height = 32


rng = lambda nome: f"Contas!${L(nome)}$5:${L(nome)}${fim}"
sg = wb.create_sheet("Segmentos")
sg["A1"] = "Resumo por segmento"; sg["A1"].font = Font(name=F, bold=True, size=13)
sg["A2"] = "Fórmulas ligadas à aba Contas — atualiza conforme você muda status ou filtra a base."
sg["A2"].font = Font(name=F, italic=True, size=9, color="595959")
tit = ["Segmento", "Contas", "Grau A", "Comex Alta", "% Comex Alta", "Score médio",
       "Com contato", "Em negociação", "Clientes", "Top 3 destinos do setor (toneladas, Brasil)"]
cabecalho(sg, 4, tit, [22, 9, 9, 11, 12, 11, 11, 13, 10, 48])
segs = df["segmento"].value_counts().index.tolist()
for i, s in enumerate(segs, start=5):
    a = f"$A{i}"
    linha = [
        s,
        f'=COUNTIF({rng("Segmento")},{a})',
        f'=COUNTIFS({rng("Segmento")},{a},{rng("Grau")},"A")',
        f'=COUNTIFS({rng("Segmento")},{a},{rng("Sinal comex")},"Alta")',
        f"=IF(B{i}=0,0,D{i}/B{i})",
        f'=IFERROR(AVERAGEIF({rng("Segmento")},{a},{rng("Score")}),0)',
        f'=COUNTIFS({rng("Segmento")},{a},{rng("E-mail")},"<>")',
        f'=COUNTIFS({rng("Segmento")},{a},{rng("Status")},"Reunião")'
        f'+COUNTIFS({rng("Segmento")},{a},{rng("Status")},"Proposta")',
        f'=COUNTIFS({rng("Segmento")},{a},{rng("Status")},"Cliente")',
    ]
    for j, v in enumerate(linha, start=1):
        c = sg.cell(i, j, v)
        c.font = Font(name=F, size=10)
        c.border = borda
    sg.cell(i, 5).number_format = "0%"
    sg.cell(i, 6).number_format = "0.0"
    if dest is not None:
        top3 = dest[(dest["segmento"] == s) & (dest["rank"] <= 3)]
        c = sg.cell(i, 10, " · ".join(f"{p} ({v:.0%})" for p, v in zip(top3["pais"], top3["pct"])))
        c.font = Font(name=F, size=9)
        c.border = borda
t = 5 + len(segs)
sg.cell(t, 1, "Total").font = Font(name=F, bold=True, size=10)
for j in (2, 3, 4, 7, 8, 9):
    col = get_column_letter(j)
    c = sg.cell(t, j, f"=SUM({col}5:{col}{t - 1})")
    c.font = Font(name=F, bold=True, size=10)
sg.cell(t, 5, f"=IF(B{t}=0,0,D{t}/B{t})").number_format = "0%"
sg.cell(t, 5).font = Font(name=F, bold=True, size=10)
sg.conditional_formatting.add(f"E5:E{t - 1}", DataBarRule(start_type="num", start_value=0,
                                                         end_type="num", end_value=1, color="70AD47"))
sg.freeze_panes = "B5"

# ---------------- aba Destinos ----------------
if dest is not None:
    de = wb.create_sheet("Destinos")
    de["A1"] = "Destinos de exportação por segmento — Brasil, 2025 (MDIC)"
    de["A1"].font = Font(name=F, bold=True, size=13)
    de["A2"] = ("Mercado nacional dos produtos de cada setor (SH4). Ordenado por toneladas, que é o que vira "
                "container. Use o filtro de Segmento ou de País.")
    de["A2"].font = Font(name=F, italic=True, size=9, color="595959")
    cabecalho(de, 4, ["Segmento", "#", "País", "Toneladas", "US$ FOB", "% das toneladas do setor", "US$ por kg"],
              [20, 5, 26, 13, 16, 14, 11])
    top = dest[dest["rank"] <= 15]
    for i, lin in enumerate(top.itertuples(index=False), start=5):
        vals = [lin.segmento, lin.rank, lin.pais, lin.ton, lin.fob, lin.pct, f"=IF(D{i}=0,0,E{i}/(D{i}*1000))"]
        for j, v in enumerate(vals, start=1):
            c = de.cell(i, j, v)
            c.font = Font(name=F, size=10)
            c.border = borda
        de.cell(i, 4).number_format = "#,##0"
        de.cell(i, 5).number_format = '"US$" #,##0'
        de.cell(i, 6).number_format = "0.0%"
        de.cell(i, 7).number_format = '"US$" 0.00'
    fim_d = 4 + len(top)
    de.auto_filter.ref = f"A4:G{fim_d}"
    de.freeze_panes = "A5"
    de.conditional_formatting.add(f"F5:F{fim_d}", DataBarRule(start_type="num", start_value=0,
                                                              end_type="num", end_value=1, color="5B9BD5"))

# ---------------- aba Funil ----------------
fu = wb.create_sheet("Funil")
fu["A1"] = "Funil comercial"; fu["A1"].font = Font(name=F, bold=True, size=13)
cabecalho(fu, 3, ["Status", "Contas", "% da base"], [22, 10, 11])
for i, st in enumerate(STATUS, start=4):
    fu.cell(i, 1, st).font = Font(name=F, size=10)
    fu.cell(i, 2, f'=COUNTIF({rng("Status")},A{i})').font = Font(name=F, size=10)
    c = fu.cell(i, 3, f"=IF(SUM($B$4:$B${3 + len(STATUS)})=0,0,B{i}/SUM($B$4:$B${3 + len(STATUS)}))")
    c.number_format = "0%"; c.font = Font(name=F, size=10)
r0 = 5 + len(STATUS)
for k, (rot, f) in enumerate([
    ("Contatos encontrados", f'=COUNTIF({rng("E-mail")},"<>")'),
    ("Fonte: Apollo", f'=COUNTIF({rng("Fonte do contato")},"Apollo")+COUNTIF({rng("Fonte do contato")},"Ambos")'),
    ("Fonte: Links", f'=COUNTIF({rng("Fonte do contato")},"Links")+COUNTIF({rng("Fonte do contato")},"Ambos")'),
    ("Comex confirmado", f'=COUNTIF({rng("Comex confirmado?")},"Confirmado")'),
]):
    fu.cell(r0 + k, 1, rot).font = Font(name=F, bold=True, size=10)
    fu.cell(r0 + k, 2, f).font = Font(name=F, size=10)

# ---------------- aba Mapeamento CRM ----------------
mp = wb.create_sheet("Mapeamento CRM")
mp["A1"] = "De-para para importação no RD Station"; mp["A1"].font = Font(name=F, bold=True, size=13)
mp["A2"] = "Campos personalizados precisam ser criados no RD Station antes da importação."
mp["A2"].font = Font(name=F, italic=True, size=9, color="595959")
cabecalho(mp, 4, ["Coluna no Excel", "Campo no RD Station", "Tipo", "Obrigatório"], [30, 26, 16, 12])
for i, linha in enumerate([
    ("Contato — nome", "Nome", "padrão", "Sim"), ("E-mail", "Email", "padrão", "Sim"),
    ("Telefone", "Telefone", "padrão", ""), ("Cargo", "Cargo", "padrão", ""),
    ("Razão social", "Empresa", "padrão", ""), ("Município", "Cidade", "padrão", ""),
    ("UF", "Estado", "padrão", ""), ("Segmento", "Ramo", "personalizado", ""),
    ("Grau", "Grade", "personalizado", ""), ("Score", "Score", "personalizado", ""),
    ("Sinal comex", "Sinal comex", "personalizado", ""), ("CNPJ", "CNPJ", "personalizado", ""),
], start=5):
    for j, v in enumerate(linha, start=1):
        c = mp.cell(i, j, v); c.font = Font(name=F, size=10); c.border = borda

# ---------------- aba Como usar ----------------
cu = wb.create_sheet("Como usar", 0)
cu.column_dimensions["A"].width = 24
cu.column_dimensions["B"].width = 95
cu["A1"] = "Como usar esta base"; cu["A1"].font = Font(name=F, bold=True, size=14)
texto = [
    ("Ordem", "As contas estão ordenadas pelo Score v3 (0 a 100). Grau A = topo da base, B = meio, C = resto."),
    ("Cores dos grupos", "Azul = quem é a empresa · Verde = inteligência · Dourado = links de pesquisa · "
                         "Laranja = campos para você preencher (fundo amarelo)."),
    ("Sinal comex", "INFERÊNCIA a partir do MDIC: quanto o município movimenta do produto do setor da empresa, "
                    "dividido pelos concorrentes do mesmo setor na cidade. Indica PROVÁVEL atividade de comex, "
                    "não prova. Quando o vendedor confirmar, mude 'Comex confirmado?' para Confirmado."),
    ("Valores do município", "Exportação/Importação do município no setor, em US$ FOB, 2025. É o total da cidade "
                             "naquele produto, não o valor da empresa."),
    ("Links", "empresa = página no LinkedIn · telefone = Google Maps · pessoas = perfis de importação/exportação/"
              "supply chain no LinkedIn."),
    ("Status", " → ".join(STATUS[:-1]) + " (ou Descartado)."),
    ("Fonte do contato", "Registre de onde veio o contato (Apollo, Links, Ambos). É o teste de custo do Apollo."),
    ("Objeção / feedback", "O que o cliente respondeu. É o dado que mais melhora o score nas próximas versões."),
    ("Composição do score", "Colunas recolhidas no fim da aba Contas: clique no [+] acima delas para abrir."),
    ("Destinos", "Aba Destinos: para onde o Brasil exporta os produtos de cada setor, em toneladas. "
                 "Cruze com as rotas fortes da diretora para escolher a carteira."),
    ("Fontes", "Receita Federal (CNPJ, capital, natureza jurídica) · MDIC Comex Stat 2025 (município × SH4) · IBGE."),
]
for i, (k, v) in enumerate(texto, start=3):
    cu.cell(i, 1, k).font = Font(name=F, bold=True, size=10)
    c = cu.cell(i, 2, v)
    c.font = Font(name=F, size=10)
    c.alignment = Alignment(wrap_text=True, vertical="top")
    cu.cell(i, 1).alignment = Alignment(vertical="top")

wb.active = 1
wb.save(SAIDA)
print(f"Salvo: {SAIDA.name} | {len(df):,} contas | {len(segs)} segmentos")
sem = df.loc[df["cnae_descricao"] == "", "cnae_principal"].nunique()
if sem:
    print(f"[info] {sem} CNAEs sem descrição em cnaes_alvo.csv — aparece o código no lugar.")
