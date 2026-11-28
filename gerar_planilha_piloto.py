"""
Gera a planilha do piloto (piloto_semana1.xlsx) a partir da carteira FIXA.

Uso (na pasta do projeto):
    python gerar_planilha_piloto.py
    python gerar_planilha_piloto.py --vendedores "Ana,Bruno,Carla,Diego,Eva"

Entradas: base_v3.csv (score_v3.py), piloto_lista.txt (CNPJs raiz), config.py
Abas: Leia-me, Contas (10 por vendedor + mensagem sugerida), Importação RD (provisória),
      Placar, Motivos de perda.
"""
import argparse
import re
from pathlib import Path

import pandas as pd
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.worksheet.datavalidation import DataValidation
from openpyxl.formatting.rule import FormulaRule
from openpyxl.utils import get_column_letter as L

from config import SEGMENTO, PERFIL, INSIGHTS, FANTASIA_DE_FILIAL

PASTA = Path(__file__).parent
ap = argparse.ArgumentParser(description="Gera a planilha do piloto a partir da lista fixa")
ap.add_argument("--lista", default="piloto_lista.txt")
ap.add_argument("--vendedores", default="", help="5 nomes separados por vírgula (padrão: Vendedor 1..5)")
ap.add_argument("--saida", default="piloto_semana1.xlsx")
a = ap.parse_args()

df = pd.read_csv(PASTA / "base_v3.csv", sep=";", dtype=str, encoding="utf-8-sig")
df["cnpj_basico"] = df["cnpj_basico"].str.zfill(8)
df["segmento"] = df["cnae_principal"].str.zfill(7).str[:4].map(SEGMENTO).fillna("Outros")
df["score_v3"] = pd.to_numeric(df["score_v3"])
df = df.sort_values("score_v3", ascending=False).reset_index(drop=True)
df["rank"] = range(1, len(df) + 1)
ids = [re.sub(r"\D", "", l.split("#")[0]).zfill(8)
       for l in (PASTA / a.lista).read_text(encoding="utf-8").splitlines() if re.sub(r"\D", "", l.split("#")[0])]
p = df[df["cnpj_basico"].isin(ids)].reset_index(drop=True)
faltam = set(ids) - set(p["cnpj_basico"])
if faltam:
    print(f"[aviso] {len(faltam)} CNPJs da lista não estão na base_v3: {', '.join(sorted(faltam))}")
NOMES = [n.strip() for n in a.vendedores.split(",") if n.strip()] or [f"Vendedor {i}" for i in range(1, 6)]
if len(NOMES) != 5:
    raise SystemExit("Informe exatamente 5 vendedores em --vendedores")

BANDEIRA={"Libéria","Panamá","Marshall, Ilhas","Ilhas Marshall","Malta","Bahamas"}  # registro de navio: ruído de bunker/provisão
def fix(n): return " ".join(reversed(n.split(", ",1))) if ", " in n else n
def dest(v):
    if not isinstance(v,str): return ""
    parts=[x.strip() for x in re.split(r",\s(?![A-Z][a-z]+\)?$)",v)]
    # paises vêm separados por ", " mas "Marshall, Ilhas" tem vírgula interna
    out=[];buf=v.split(", ");i=0
    while i<len(buf):
        n=buf[i]
        if i+1<len(buf) and buf[i+1] in ("Ilhas",): n=f"{n}, {buf[i+1]}"; i+=1
        out.append(n);i+=1
    return ", ".join(fix(n) for n in out if n not in BANDEIRA and fix(n) not in BANDEIRA)
nomes=lambda r: (r.nome_fantasia if isinstance(r.nome_fantasia,str) and r.nome_fantasia.strip()
                 and not re.search(FANTASIA_DE_FILIAL, r.nome_fantasia.upper()) else
                 re.sub(r"\b(E|De|Do|Da|Dos|Das)\b", lambda m: m.group(1).lower(),
                        re.sub(r"\s+(LTDA\.?|S\.?A\.?|LIMITADA|EIRELI)$","",r.razao_social.strip()).title()))
# snake draft: 10 por vendedor, mix equilibrado de score
vend=[]
for i in range(50):
    rnd,pos=divmod(i,5); vend.append(NOMES[pos if rnd % 2 == 0 else 4 - pos])
p["vendedor"]=vend
def alerta(r):
    a=[]
    if r.empresas_mesmo_cnae_mun=="1" and float(r.fob_por_empresa_usd)>50*float(r.capital_social):
        a.append("FOB do município muito acima do porte: provável efeito trading/porto. Confirmar comex antes de priorizar")
    if isinstance(r.paises_top3_exp,str) and any(b in r.paises_top3_exp for b in ("Libéria","Panamá","Marshall")):
        a.append("Destinos do município são bandeira de navio (bunker/provisão), não carga")
    if r.empresas_mesmo_cnae_mun=="1": a.append("Única do CNAE no município: recebe todo o FOB da cidade")
    return " | ".join(a)
rows=[]
for _,r in p.iterrows():
    carga,hip,perg=PERFIL[r.segmento]; d=dest(r.paises_top3_exp); emp=nomes(r)
    cid=re.sub(r"\b(Do|Da|De|Dos|Das)\b",lambda m:m.group(1).lower(),r.nome_municipio.title())+f"/{r.uf}"
    dd=re.sub(r", ([^,]+)$",r" e \1",d); regiao=f" A região embarca bastante para {dd}." if d else ""
    msg=(f"Olá, [nome]! Sou [seu nome], da [agente]. Acompanho o setor de {r.segmento.lower()} em {cid} "
         f"e a {emp} apareceu no nosso radar.{regiao} {perg} "
         f"Se fizer sentido, te mando uma cotação de referência para a rota principal de vocês.")
    rows.append(dict(Vendedor=r.vendedor,Rank=int(r["rank"]),Empresa=emp,**{"Razão social":r.razao_social,"CNPJ":r.cnpj,
        "Segmento":r.segmento,"Cidade/UF":cid,"Grau":r.grade_v3,"Score":round(r.score_v3,1),
        "Sinal comex (inferência)":r.comex_sinal,"Destinos da região (MDIC)":d,"Perfil de carga":carga,
        "Por que abordar (hipótese)":hip,"Pergunta de abertura":perg,"Mensagem sugerida (1º toque)":msg,
        "Já está na base da diretora?":"",
        "CNPJ raiz (8 dígitos)":r.cnpj_basico.zfill(8),
        "Porte do grupo":("Grande grupo (provável contrato global/tender)" if float(r.capital_social)>=5e8 else "Médio/grande"),
        "Alerta de dado":alerta(r)}))
c=pd.DataFrame(rows).sort_values(["Vendedor","Rank"]).reset_index(drop=True)

wb=Workbook(); H=PatternFill("solid",fgColor="1B2A2C"); HF=Font(bold=True,color="FFFFFF"); thin=Side(style="thin",color="D3DBDA")
def header(ws,cols,widths):
    ws.append(cols)
    for i,(t,w) in enumerate(zip(cols,widths),1):
        x=ws.cell(1,i); x.fill=H; x.font=HF; x.alignment=Alignment(wrap_text=True,vertical="center"); ws.column_dimensions[L(i)].width=w
    ws.freeze_panes="A2"; ws.row_dimensions[1].height=32
# Leia-me
ws=wb.active; ws.title="Leia-me"
txt=["Piloto Lead Generator — 50 contas (contêiner), 10 por vendedor","",
"1. Diretora: preencher a coluna P da aba Contas ('Já está na base da diretora?') ANTES da importação. Comparar pela coluna Q (CNPJ raiz, 8 dígitos): 21 das 50 vêm com CNPJ de filial e a base dela pode ter a matriz. 'Sim' = fica fora da atribuição e é trocada.",
"2. Nomes dos vendedores: rode  python gerar_planilha_piloto.py --vendedores \"A,B,C,D,E\"  (ou troque na coluna A; a Importação RD acompanha).",
"3. Aba Importação RD: layout PROVISÓRIO. Ajustar os cabeçalhos ao modelo de importação da conta RD da diretora. Linhas marcadas 'Sim' saem com Etapa = EXCLUÍDA: apagar antes de importar.",
"4. Mensagem sugerida: o vendedor revisa, troca [nome]/[seu nome]/[agente] e envia ele mesmo. Nada de disparo automático.",
"5. 'Sinal comex' e 'Destinos da região' são INFERÊNCIA pelo município (MDIC não divulga por empresa). Não afirmar ao cliente que ele exporta para lá.",
"7. Colunas R e S: porte do grupo e alertas de dado. O piloto mistura grandes grupos e médias de propósito: comparar a conversão das duas no placar.",
"6. Aba Placar: colar os números do funil exportado do RD toda semana (04/12 é o primeiro).",
"",f"Composição: "+", ".join(f"{k} {v}" for k,v in p.segmento.value_counts().items())]
for t in txt: ws.append([t])
ws["A1"].font=Font(bold=True,size=14); ws.column_dimensions["A"].width=140
for r in ws.iter_rows(min_row=3): r[0].alignment=Alignment(wrap_text=True)
# Contas
ws=wb.create_sheet("Contas")
W=[13,6,24,34,20,18,20,6,7,11,30,30,34,40,70,14,12,22,45]
header(ws,list(c.columns),W)
for row in c.itertuples(index=False): ws.append(list(row))
n=len(c)+1
dv=DataValidation(type="list",formula1='"Sim,Não"',allow_blank=True); ws.add_data_validation(dv); dv.add(f"P2:P{n}")
ws.conditional_formatting.add(f"A2:S{n}",FormulaRule(formula=['$P2="Sim"'],fill=PatternFill("solid",fgColor="F8E1DA")))
for r in ws.iter_rows(min_row=2):
    for x in r: x.alignment=Alignment(wrap_text=True,vertical="top"); x.border=Border(bottom=thin)
    r[15].fill=PatternFill("solid",fgColor="FFF4CF")
ws.auto_filter.ref=f"A1:S{n}"
# Importação RD (fórmulas puxam da aba Contas)
ws=wb.create_sheet("Importação RD")
cols=["Nome da negociação","Empresa","Razão social","CNPJ","Responsável","Etapa","Origem","Data de entrega","Carteira","Segmento","Cidade","Estado","Observações"]
header(ws,cols,[30,24,34,20,14,12,16,14,16,18,18,8,80])
for i in range(2,n+1):
    ws.append([f'="Frete — "&Contas!C{i}',f"=Contas!C{i}",f"=Contas!D{i}",f"=Contas!E{i}",f"=Contas!A{i}",
      f'=IF(Contas!P{i}="Sim","EXCLUÍDA","Entregue")',"Lead Generator","","Piloto Contêiner",f"=Contas!F{i}",
      f'=LEFT(Contas!G{i},FIND("/",Contas!G{i})-1)',f'=RIGHT(Contas!G{i},2)',
      f'="Por que abordar: "&Contas!M{i}&" | Pergunta: "&Contas!N{i}&" | Sinal comex (inferência): "&Contas!J{i}'])
ws["N1"]="Preencher 'Data de entrega' no dia da importação (dd/mm/aaaa)."; ws["N1"].font=Font(italic=True,color="B5462B")
# Placar
ws=wb.create_sheet("Placar")
cols=["Vendedor","Contas","Com tentativa","Contato c/ decisor","Reuniões","Cotações","Perdidas","% tentativa","% contato","Principal objeção"]
header(ws,cols,[14,8,13,16,10,10,10,11,10,40])
for k, nome_v in enumerate(NOMES, 1):
    i=k+1
    ws.append([nome_v,f'=COUNTIFS(Contas!A:A,A{i},Contas!P:P,"<>Sim")',None,None,None,None,None,
               f"=IFERROR(C{i}/B{i},0)",f"=IFERROR(D{i}/B{i},0)",""])
ws.append(["Total"]+[f"=SUM({L(j)}2:{L(j)}6)" for j in range(2,8)]+["=IFERROR(C7/B7,0)","=IFERROR(D7/B7,0)",""])
for j in range(1,11): ws.cell(7,j).font=Font(bold=True)
for rr in range(2,8):
    for j in (8,9): ws.cell(rr,j).number_format="0%"
    for j in range(3,8): ws.cell(rr,j).fill=PatternFill("solid",fgColor="FFF4CF") if rr<7 else PatternFill()
ws.append([]); ws.append(["Metas de 09/12 (hipótese, revisar em 05/12): 50/50 com tentativa · contato com decisor 25-30% · ≥3 reuniões ou cotações"])
# Motivos de perda
ws=wb.create_sheet("Motivos de perda")
header(ws,["Motivo (lista fixa p/ campo do RD)","Quando usar"],[40,80])
USO_MOTIVO = {'Não usa contêiner / só aéreo': 'Carga é aérea, courier ou granel', 'Frete controlado pelo outro lado': 'Exporta EXW/FCA ou importa CIF/CFR: quem compra o frete é o outro lado', 'Já tem agente e está satisfeito': 'Sem abertura para cotação agora; anotar quando renova', 'Volume baixo / só LCL': 'Embarques esporádicos', 'Preço': 'Cotou e perdeu em valor', 'Sem acesso ao decisor': '4 toques sem falar com quem decide frete', 'Timing': 'Interesse, mas não agora; registrar data de retorno', 'Já é cliente da diretora': 'Caiu na lista de exclusão depois da entrega', 'Dado errado / empresa inativa': 'Não opera mais ou CNPJ não confere'}
for m in INSIGHTS["motivo_perda"][1]: ws.append([m, USO_MOTIVO.get(m, "")])
wb.save(PASTA / a.saida)
print(f"Salvo: {a.saida} | {len(c)} contas | " + ", ".join(f"{k}: {v}" for k, v in c.Vendedor.value_counts().sort_index().items()))
