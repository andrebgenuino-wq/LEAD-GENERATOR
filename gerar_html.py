"""
Lead-generator — Cockpit de prospecção (HTML offline) · BETA

Gera um arquivo HTML por carteira, com os dados embutidos. O vendedor abre com dois cliques,
pesquisa a conta, preenche o contato e exporta:
  - CSV para importar no RD Station (só contas com e-mail válido)
  - Arquivo de retorno (.json) com tudo que foi preenchido → volta para a base mestre

Uso (no terminal, dentro da pasta Lead-generator):
  python gerar_html.py                                    → base inteira
  python gerar_html.py --segmento "Fertilizantes"          → uma carteira por segmento
  python gerar_html.py --segmento "Fertilizantes,Pet / Rações" --grau A,B --vendedor "Ana"
  python gerar_html.py --limite 50 --nome "Lote piloto"

Segmentos possíveis: Farmacêutico, Veterinário, Pet / Rações, Cosméticos, Limpeza e Higiene,
Petroquímico, Fertilizantes, Químico, Plásticos e Resinas, Papel e Embalagens, Alimentos,
Bebidas, Autopeças, Borracha e Pneus, Outros
"""
import argparse
import json
import re
import unicodedata
from datetime import datetime
from pathlib import Path
from urllib.parse import quote_plus

import pandas as pd

PASTA = Path(__file__).parent

from config import SEGMENTO, PERFIL, SUFIXOS, ORIGEM_PADRAO, INSIGHTS, PALAVRAS_GENERICAS_NOME, FANTASIA_DE_FILIAL, CARGOS_BUSCA, PALAVRA_SETOR, ORDEM_DECISOR


def slug(t):
    t = unicodedata.normalize("NFKD", t).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "-", t).strip("-") or "carteira"


def so_dig(x):
    return re.sub(r"\D", "", str(x)) if pd.notna(x) else ""


def num(x):
    v = pd.to_numeric(str(x).replace(",", "."), errors="coerce") if pd.notna(x) else None
    return None if v is None or pd.isna(v) else float(v)


def txt(x):
    return "" if pd.isna(x) else str(x).strip()


def _maiusc(t):
    return unicodedata.normalize("NFKD", txt(t)).encode("ascii", "ignore").decode().upper().strip()


# fantasias de TODAS as unidades da empresa (a base_v3 só guarda a unidade escolhida)
FANTASIAS = {}
_lq = PASTA / "leads_qualificados.csv"
if _lq.exists():
    _t = pd.read_csv(_lq, sep=None, engine="python", dtype=str, usecols=lambda c: c in ("cnpj_basico", "cnpj_ordem", "nome_fantasia"))
    _t["cnpj_basico"] = _t["cnpj_basico"].str.zfill(8)
    for _b, _g in _t.dropna(subset=["nome_fantasia"]).groupby("cnpj_basico"):
        FANTASIAS[_b] = list(zip(_g.get("cnpj_ordem", pd.Series([""] * len(_g))).fillna(""), _g["nome_fantasia"]))


def marca(lin):
    """Marca curta para busca: fantasia da matriz > fantasia mais comum (sem nome de filial) > razão social."""
    cands = FANTASIAS.get(txt(lin.get("cnpj_basico")).zfill(8), [])
    if not cands and txt(lin.get("nome_fantasia")):
        cands = [("", lin["nome_fantasia"])]
    cands = [(o, _maiusc(f)) for o, f in cands if _maiusc(f) and not re.search(FANTASIA_DE_FILIAL, _maiusc(f))]
    matriz = [f for o, f in cands if o == "0001"]
    if matriz:
        nome = matriz[0]
    elif cands:
        nome = pd.Series([f for _, f in cands]).value_counts().index[0]
    else:
        nome = _maiusc(lin["razao_social"])
    if " - " in nome and len(nome.rsplit(" - ", 1)[1].strip()) >= 4:     # "CELULOSE NIPO-BRASILEIRA S.A. - CENIBRA"
        nome = nome.rsplit(" - ", 1)[1]
    nome = re.sub(r"\b([A-Z]) (?=[A-Z]\b)", r"\1", nome)                # "D P V" -> "DPV"
    curto = re.sub(r"\s+", " ", re.sub(PALAVRAS_GENERICAS_NOME, " ", nome)).strip(" .-&,")
    if len(curto.replace(" ", "")) >= 3:
        return curto
    sem_sufixo = re.sub(r"\s+", " ", re.sub(SUFIXOS, " ", nome)).strip(" .-&,")
    return sem_sufixo or nome                                           # "MG PNEUS" fica inteiro


def nome_busca(lin):
    return marca(lin)


def links(lin):
    nome = nome_busca(lin)
    municipio = txt(lin.get("nome_municipio")).title()
    local = f"{txt(lin.get('nome_municipio'))} {txt(lin.get('uf'))}".strip()
    g = "https://www.google.com/search?q="
    # marca curta e ambígua (KARINA, DOW): exige o setor ou a cidade junto
    ambigua = " " not in nome and len(nome) <= 6
    setor = PALAVRA_SETOR.get(lin.get("segmento", ""), "")
    filtro = f' ("{setor}" OR "{municipio}")' if ambigua and setor else ""
    cargos = " OR ".join(f'"{c}"' if " " in c else c for c in CARGOS_BUSCA)
    return {
        "empresa": g + quote_plus(f'site:linkedin.com/company "{nome}"{filtro}'),
        "telefone": "https://www.google.com/maps/search/?api=1&query=" + quote_plus(f"{nome} {local}"),
        "pessoas": g + quote_plus(f'site:linkedin.com/in "{nome}"{filtro} ({cargos})'),
    }


# ----------------------------------------------------------------- argumentos
ap = argparse.ArgumentParser(description="Gera o cockpit HTML de uma carteira")
ap.add_argument("--segmento", default="", help='um ou mais, separados por vírgula')
ap.add_argument("--grau", default="", help="ex.: A ou A,B")
ap.add_argument("--uf", default="", help="ex.: SP,PR")
ap.add_argument("--vendedor", default="", help="nome de quem vai trabalhar a carteira")
ap.add_argument("--nome", default="", help="nome da carteira (padrão: segmentos escolhidos)")
ap.add_argument("--limite", type=int, default=0, help="máximo de contas (as de maior score)")
ap.add_argument("--comex", default="", help="ex.: Alta,Média")
ap.add_argument("--origem", default=ORIGEM_PADRAO, help="valor do campo Origem no RD (protege a atribuição)")
ap.add_argument("--lista", default="", help="arquivo com CNPJs raiz (1 por linha): carteira FIXA, ignora os filtros de ranking")
ap.add_argument("--excluir", default="", help="CNPJs raiz (8 dígitos) a tirar da carteira, separados por vírgula")
a = ap.parse_args()

# ----------------------------------------------------------------- dados
df = pd.read_csv(PASTA / "base_v3.csv", sep=";", dtype=str, encoding="utf-8-sig")
df["classe_cnae"] = df["cnae_principal"].str.zfill(7).str[:4]
df["segmento"] = df["classe_cnae"].map(SEGMENTO).fillna("Outros")
desc = {}
if (PASTA / "cnaes_alvo.csv").exists():
    t = pd.read_csv(PASTA / "cnaes_alvo.csv", dtype=str, sep=None, engine="python")
    desc = dict(zip(t["codigo"].map(so_dig).str.zfill(7), t["descricao"].str.strip()))
df["score_v3"] = pd.to_numeric(df["score_v3"], errors="coerce")
df = df.sort_values("score_v3", ascending=False).reset_index(drop=True)
df["rank"] = range(1, len(df) + 1)

filtros = []
if a.lista:
    arq = Path(a.lista) if Path(a.lista).is_absolute() else PASTA / a.lista
    fixos = [so_dig(l.split("#")[0]).zfill(8) for l in arq.read_text(encoding="utf-8").splitlines() if so_dig(l.split("#")[0])]
    df = df[df["cnpj_basico"].str.zfill(8).isin(set(fixos))]
    faltam = set(fixos) - set(df["cnpj_basico"].str.zfill(8))
    if faltam:
        print(f"[aviso] {len(faltam)} CNPJs da lista não estão mais na base_v3: {', '.join(sorted(faltam))}")
    a.segmento = a.grau = a.uf = a.comex = ""
    a.limite = 0
if a.segmento:
    segs = [s.strip() for s in a.segmento.split(",") if s.strip()]
    desconhecidos = set(segs) - set(df["segmento"])
    if desconhecidos:
        print(f"[aviso] segmento não encontrado: {', '.join(desconhecidos)}")
    df = df[df["segmento"].isin(segs)]
    filtros.append(", ".join(segs))
if a.grau:
    df = df[df["grade_v3"].isin([g.strip().upper() for g in a.grau.split(",")])]
    filtros.append(f"Grau {a.grau.upper()}")
if a.uf:
    df = df[df["uf"].isin([u.strip().upper() for u in a.uf.split(",")])]
    filtros.append(a.uf.upper())
if a.comex:
    df = df[df["comex_sinal"].isin([c.strip() for c in a.comex.split(",")])]
    filtros.append(f"Comex {a.comex}")
if a.excluir:
    fora = {so_dig(x).zfill(8) for x in a.excluir.split(",") if so_dig(x)}
    df = df[~df["cnpj_basico"].str.zfill(8).isin(fora)]
if a.limite:
    df = df.head(a.limite)
if df.empty:
    raise SystemExit("Nenhuma conta com esses filtros.")

nome = a.nome or (" · ".join(filtros) if filtros else "Base completa")
virgula = {}
if (PASTA / "PAIS.csv").exists():
    try:
        tp = pd.read_csv(PASTA / "PAIS.csv", sep=";", dtype=str, encoding="latin-1")
        for n in tp[[c for c in tp.columns if "NO_PAIS" == c.strip().upper()][0]].dropna():
            if ", " in n:
                a1, b1 = n.split(", ", 1)
                virgula[n] = f"{b1} {a1}"
    except Exception:
        pass


def destinos(v):
    v = txt(v)
    for k, novo in virgula.items():
        v = v.replace(k, novo)
    return " · ".join(p.strip() for p in v.split(",") if p.strip())


registros = []
for _, lin in df.iterrows():
    registros.append({
        "id": txt(lin["cnpj_basico"]).zfill(8), "rank": int(lin["rank"]), "grau": txt(lin["grade_v3"]),
        "score": num(lin["score_v3"]), "segmento": lin["segmento"],
        "atividade": desc.get(txt(lin["cnae_principal"]).zfill(7), txt(lin["cnae_principal"])),
        "razao": txt(lin["razao_social"]),
        "fantasia": "" if re.search(FANTASIA_DE_FILIAL, _maiusc(lin["nome_fantasia"])) else txt(lin["nome_fantasia"]), "cnpj": txt(lin["cnpj"]),
        "uf": txt(lin["uf"]), "municipio": txt(lin["nome_municipio"]),
        "capital": num(lin["capital_social"]), "unidades": num(lin["n_estabelecimentos_base"]),
        "outras": txt(lin.get("outras_unidades")), "comex": txt(lin["comex_sinal"]),
        "exp": num(lin["fob_exp_mun_usd"]), "imp": num(lin["fob_imp_mun_usd"]),
        "destinos": destinos(lin["paises_top3_exp"]), "links": links(lin),
        "carga": PERFIL.get(lin["segmento"], ("", "", ""))[0],
        "hipotese": PERFIL.get(lin["segmento"], ("", "", ""))[1],
        "pergunta": PERFIL.get(lin["segmento"], ("", "", ""))[2],
    })

gerado = datetime.now()
meta = {"carteira": nome, "vendedor": a.vendedor, "origem": a.origem, "gerado": gerado.strftime("%d/%m/%Y %H:%M"),
        "chave": f"lg::{slug(nome)}::{slug(a.vendedor or 'geral')}"}
dados = json.dumps(registros, ensure_ascii=False).replace("</", "<\\/")
meta_js = json.dumps(meta, ensure_ascii=False).replace("</", "<\\/")

HTML = r"""<!DOCTYPE html>
<html lang="pt-BR">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Cockpit · __TITULO__</title>
<style>
:root{
  --fundo:#E9EDEC; --papel:#FFFFFF; --tinta:#1B2A2C; --suave:#5E6E70; --linha:#D3DBDA;
  --porto:#0E5E66; --porto-claro:#DCEBEC; --sinal:#F2C230; --sinal-claro:#FFF4CF;
  --ok:#2E8655; --ok-claro:#DDF0E4; --alerta:#B5462B; --alerta-claro:#F8E1DA;
}
*{box-sizing:border-box}
html,body{margin:0;height:100%}
body{font-family:"Segoe UI",system-ui,-apple-system,Roboto,Arial,sans-serif;color:var(--tinta);
  background:var(--fundo);font-size:14px;line-height:1.45;display:flex;flex-direction:column}
button,input,select,textarea{font:inherit;color:inherit}
:focus-visible{outline:3px solid var(--sinal);outline-offset:1px}

/* topo */
header{background:var(--tinta);color:#fff;padding:14px 22px 12px;display:grid;
  grid-template-columns:1fr auto;gap:6px 24px;align-items:end}
header h1{margin:0;font-size:21px;font-weight:600;letter-spacing:-.01em}
header .sub{color:#AFC3C5;font-size:12.5px}
.acoes{display:flex;gap:8px;grid-row:1/3;grid-column:2;align-self:center;flex-wrap:wrap;justify-content:flex-end}
.btn{border:1px solid transparent;border-radius:6px;padding:7px 12px;cursor:pointer;background:var(--papel);
  color:var(--tinta);font-weight:500;white-space:nowrap}
.btn:hover{filter:brightness(.96)}
.btn.escuro{background:#2C3F42;color:#fff;border-color:#45595C}
.btn.porto{background:var(--porto);color:#fff}
.btn.sinal{background:var(--sinal);color:var(--tinta);font-weight:700}
.btn:disabled{opacity:.45;cursor:not-allowed}

/* progresso como fileira de containers */
.patio{grid-column:1/2;display:flex;align-items:center;gap:12px;margin-top:4px}
.containers{display:flex;gap:3px}
.containers i{width:16px;height:12px;border-radius:2px;background:#3A4E51;position:relative}
.containers i.cheio{background:var(--sinal)}
.containers i::after{content:"";position:absolute;inset:2px 3px;border-left:1px solid rgba(0,0,0,.18);
  border-right:1px solid rgba(0,0,0,.18)}
.patio .num{font-size:12.5px;color:#D5E2E3}
.salvo{font-size:12px;color:#8FB3A0;margin-left:auto}

/* filtros */
.filtros{display:flex;gap:8px;padding:10px 22px;background:var(--papel);border-bottom:1px solid var(--linha);flex-wrap:wrap;align-items:center}
.filtros input[type=search]{flex:1 1 240px;min-width:180px;padding:7px 10px;border:1px solid var(--linha);border-radius:6px}
.filtros select{padding:6px 8px;border:1px solid var(--linha);border-radius:6px;background:#fff}
.filtros label{display:flex;gap:6px;align-items:center;font-size:13px;color:var(--suave);cursor:pointer}
.contagem{margin-left:auto;font-size:12.5px;color:var(--suave)}

/* área de trabalho */
main{flex:1;display:grid;grid-template-columns:minmax(0,1.35fr) minmax(360px,1fr);min-height:0}
.lista{overflow:auto;border-right:1px solid var(--linha)}
table{width:100%;border-collapse:collapse}
thead th{position:sticky;top:0;background:var(--fundo);text-align:left;font-size:12px;font-weight:600;
  color:var(--suave);padding:8px 10px;border-bottom:1px solid var(--linha);z-index:1}
tbody tr{cursor:pointer;background:var(--papel)}
tbody tr:hover{background:#F4F7F7}
tbody tr.ativo{background:var(--porto-claro);box-shadow:inset 3px 0 0 var(--porto)}
td{padding:8px 10px;border-bottom:1px solid #EEF2F1;vertical-align:top}
td.n{color:var(--suave);font-variant-numeric:tabular-nums;width:44px}
.emp{font-weight:600}
.emp small{display:block;font-weight:400;color:var(--suave);font-size:12px}
.selo{display:inline-block;min-width:22px;text-align:center;padding:1px 6px;border-radius:4px;font-size:12px;font-weight:700}
.g-A{background:var(--ok-claro);color:var(--ok)} .g-B{background:var(--sinal-claro);color:#8A6A00} .g-C{background:#EEF1F1;color:var(--suave)}
.c-Alta{background:var(--ok-claro);color:var(--ok)} .c-Média{background:var(--sinal-claro);color:#8A6A00}
.c-Baixa{background:var(--alerta-claro);color:var(--alerta)} .c-outro{background:#EEF1F1;color:var(--suave)}
.ponto{width:10px;height:10px;border-radius:50%;display:inline-block;background:#C9D3D2}
.ponto.meio{background:var(--sinal)} .ponto.ok{background:var(--ok)}
.status{font-size:12px;color:var(--suave)}
.abas{display:flex;gap:2px;padding:8px 10px 0;background:var(--fundo);border-bottom:1px solid var(--linha);position:sticky;top:0;z-index:2}
.abas button{border:1px solid transparent;border-bottom:0;background:transparent;padding:7px 14px;border-radius:6px 6px 0 0;cursor:pointer;color:var(--suave);font-weight:500}
.abas button[aria-selected="true"]{background:var(--papel);color:var(--tinta);border-color:var(--linha);margin-bottom:-1px}
.abas .qtd{display:inline-block;min-width:20px;padding:0 6px;margin-left:6px;border-radius:10px;background:var(--porto-claro);color:var(--porto);font-size:11.5px;font-weight:700}
.lista thead th{top:41px}
.hist-barra{display:flex;gap:8px;align-items:center;flex-wrap:wrap;padding:10px;background:var(--papel);border-bottom:1px solid var(--linha)}
.hist-barra select{padding:6px 8px;border:1px solid var(--linha);border-radius:6px;background:#fff}
.hist-resumo{font-size:12.5px;color:var(--suave);margin-right:auto}
.hist-resumo b{color:var(--tinta)}
td.quando{white-space:nowrap;color:var(--suave);font-variant-numeric:tabular-nums;width:112px}
td.acao{white-space:nowrap;font-weight:600}
details.dica{margin:10px 0 4px;font-size:12.5px;color:var(--suave);background:var(--fundo);border-radius:6px;padding:6px 10px}
details.dica summary{cursor:pointer;color:var(--porto);font-weight:600}
details.dica ol{margin:6px 0 4px 18px;padding:0} details.dica p{margin:4px 0}
.ins-grade{display:grid;grid-template-columns:repeat(auto-fill,minmax(250px,1fr));gap:12px;padding:12px}
.ins-card{background:var(--papel);border:1px solid var(--linha);border-radius:8px;padding:10px 12px}
.ins-card h4{margin:0 0 8px;font-size:13px}
.ins-card .barra{display:grid;grid-template-columns:1fr 34px;gap:2px 8px;font-size:12px;align-items:center;margin:3px 0}
.ins-card .barra i{grid-column:1/3;height:6px;border-radius:3px;background:var(--porto-claro);position:relative;overflow:hidden}
.ins-card .barra i b{position:absolute;inset:0 auto 0 0;background:var(--porto);border-radius:3px}
.ins-card .barra span:last-of-type{text-align:right;font-weight:700}
fieldset.insights legend small{font-weight:400;color:var(--suave)}
.acao-insight{color:#7A3FB0;font-weight:600} .acao-status{color:var(--porto)} .acao-contato{color:var(--ok)} .acao-link{color:var(--suave)} .acao-export{color:#8A6A00}
.tl{margin-top:22px;border-top:1px solid var(--linha);padding-top:12px}
.tl h3{font-size:13px;margin:0 0 8px}
.tl ol{list-style:none;margin:0;padding:0;font-size:12.5px}
.tl li{display:grid;grid-template-columns:96px 1fr;gap:8px;padding:4px 0;border-bottom:1px dashed #E5EAE9}
.tl time{color:var(--suave);font-variant-numeric:tabular-nums}
.vazio{padding:40px;text-align:center;color:var(--suave)}

/* ficha */
.ficha{overflow:auto;background:var(--papel);padding:18px 22px 28px}
.ficha h2{margin:0 0 2px;font-size:19px;line-height:1.25}
.ficha .sub{color:var(--suave);font-size:13px;margin-bottom:12px}
.linha-selos{display:flex;gap:6px;flex-wrap:wrap;margin-bottom:14px}
.dados{display:grid;grid-template-columns:auto 1fr;gap:4px 14px;font-size:13px;margin:0 0 14px}
.dados dt{color:var(--suave)} .dados dd{margin:0}
.abordagem{background:#F4F7F7;border-radius:8px;padding:10px 12px;margin:0 0 14px;font-size:13px}
.abordagem p{margin:0 0 6px} .abordagem p:last-child{margin:0}
.abordagem b{color:var(--porto);font-weight:600}
.nota{font-size:12px;color:var(--suave);background:#F4F7F7;border-left:3px solid var(--porto);padding:6px 10px;margin:0 0 14px}
.links{display:grid;grid-template-columns:repeat(3,1fr);gap:8px;margin-bottom:18px}
.links a{display:block;text-align:center;text-decoration:none;padding:9px 6px;border-radius:6px;
  border:1px solid var(--porto);color:var(--porto);font-weight:600;font-size:13px}
.links a:hover{background:var(--porto);color:#fff}
.links a.usado{border-style:dashed;opacity:.75}
fieldset{border:0;margin:0;padding:14px;background:var(--sinal-claro);border-radius:8px}
legend{font-weight:700;font-size:13px;padding:0;margin-bottom:8px;float:left;width:100%}
.campos{display:grid;grid-template-columns:1fr 1fr;gap:10px 12px;clear:both}
.campos .full{grid-column:1/-1}
.campos label{display:flex;flex-direction:column;gap:3px;font-size:12px;color:var(--suave)}
.campos input,.campos select,.campos textarea{padding:7px 9px;border:1px solid #E2D59E;border-radius:6px;background:#fff;color:var(--tinta);font-size:13.5px}
.campos textarea{min-height:64px;resize:vertical}
.campos input.invalido{border-color:var(--alerta);background:var(--alerta-claro)}
.campos input.valido{border-color:var(--ok)}
.erro{color:var(--alerta);font-size:11.5px;min-height:14px}
.rodape-ficha{display:flex;gap:10px;margin-top:14px;align-items:center}
.rodape-ficha .btn.sinal{flex:1;padding:11px}
.atalho{font-size:11.5px;color:var(--suave)}
.inicio{color:var(--suave);padding:40px 10px;text-align:center}
.inicio strong{display:block;color:var(--tinta);font-size:16px;margin-bottom:6px}

.aviso{background:var(--alerta);color:#fff;padding:8px 22px;font-size:13px;display:none}
.toast{position:fixed;bottom:18px;left:50%;transform:translateX(-50%);background:var(--tinta);color:#fff;
  padding:9px 16px;border-radius:6px;font-size:13px;opacity:0;transition:opacity .2s;pointer-events:none}
.toast.on{opacity:1}

@media (max-width:900px){
  main{grid-template-columns:1fr} .lista{max-height:45vh;border-right:0;border-bottom:1px solid var(--linha)}
  header{grid-template-columns:1fr} .acoes{grid-row:auto;grid-column:1;justify-content:flex-start}
}
@media (prefers-reduced-motion:reduce){.toast{transition:none}}
</style>
</head>
<body>
<div class="aviso" id="aviso">Este navegador não está salvando o que você preenche. Exporte o retorno antes de fechar.</div>
<header>
  <div>
    <h1 id="titulo"></h1>
    <div class="sub" id="sub"></div>
  </div>
  <div class="acoes">
    <button class="btn escuro" id="bImportar" title="Carregar um retorno salvo antes">Importar retorno</button>
    <button class="btn escuro" id="bRetorno" title="Baixar tudo que foi preenchido">Exportar retorno</button>
    <button class="btn escuro" id="bPlanilha" title="Baixar a carteira com tudo que foi preenchido (abre no Excel)">Baixar planilha</button>
    <button class="btn porto" id="bRD" title="Baixar o arquivo de importação do RD Station">Exportar para RD Station</button>
    <input type="file" id="arquivo" accept=".json" hidden>
  </div>
  <div class="patio">
    <div class="containers" id="containers" aria-hidden="true"></div>
    <span class="num" id="progresso"></span>
    <span class="salvo" id="salvo"></span>
  </div>
</header>

<div class="filtros">
  <input type="search" id="busca" placeholder="Buscar empresa, CNPJ ou cidade">
  <select id="fSeg"><option value="">Todos os segmentos</option></select>
  <select id="fGrau"><option value="">Todos os graus</option><option>A</option><option>B</option><option>C</option></select>
  <select id="fComex"><option value="">Qualquer sinal comex</option><option>Alta</option><option>Média</option><option>Baixa</option><option>Sem sinal</option></select>
  <select id="fUF"><option value="">Todas as UFs</option></select>
  <select id="fStatus"><option value="">Todos os status</option></select>
  <label><input type="checkbox" id="fPend"> Só sem contato</label>
  <span class="contagem" id="contagem"></span>
</div>

<main>
  <section class="lista">
    <div class="abas" role="tablist">
      <button role="tab" id="abaContas" aria-selected="true">Contas</button>
      <button role="tab" id="abaHist" aria-selected="false">Histórico<span class="qtd" id="qtdHist">0</span></button>
      <button role="tab" id="abaIns" aria-selected="false">Insights<span class="qtd" id="qtdIns">0</span></button>
    </div>
    <div id="painelContas">
    <table>
      <thead><tr><th>#</th><th>Grau</th><th>Empresa</th><th>Segmento</th><th>Comex</th><th>Status</th><th title="Contato">●</th></tr></thead>
      <tbody id="linhas"></tbody>
    </table>
    <div class="vazio" id="vazio" hidden>Nenhuma conta com esses filtros. Limpe a busca ou troque um filtro.</div>
    </div>
    <div id="painelHist" hidden>
      <div class="hist-barra">
        <span class="hist-resumo" id="histResumo"></span>
        <select id="histPeriodo" aria-label="Período">
          <option value="1">Hoje</option><option value="7" selected>Últimos 7 dias</option>
          <option value="30">Últimos 30 dias</option><option value="0">Tudo</option></select>
        <select id="histTipo" aria-label="Tipo de ação"><option value="">Todas as ações</option>
          <option>Insight</option><option>Status</option><option>Contato</option><option>Anotação</option><option>Pesquisa</option><option>Exportação</option></select>
        <button class="btn porto" id="bHistExcel">Baixar histórico (Excel)</button>
      </div>
      <table>
        <thead><tr><th>Quando</th><th>Empresa</th><th>Ação</th><th>Detalhe</th></tr></thead>
        <tbody id="histLinhas"></tbody>
      </table>
      <div class="vazio" id="histVazio" hidden>Nada registrado neste período. Cada mudança de status, contato encontrado, link aberto e exportação aparece aqui.</div>
    </div>
    <div id="painelIns" hidden>
      <div class="hist-barra">
        <span class="hist-resumo" id="insResumo"></span>
        <button class="btn porto" id="bInsExcel">Baixar insights (Excel)</button>
      </div>
      <div id="insGrade" class="ins-grade"></div>
      <div class="vazio" id="insVazio" hidden>Nenhum insight ainda. Na ficha de cada conta, preencha “O que você descobriu”: comex, modal, volume, quem compra o frete, decisor e motivo de perda.</div>
    </div>
  </section>
  <section class="ficha" id="ficha">
    <div class="inicio"><strong>Escolha uma conta na lista</strong>ou clique em “Próxima conta” para começar pela de maior score sem contato.
      <div style="margin-top:16px"><button class="btn sinal" id="bComecar">Próxima conta</button></div></div>
  </section>
</main>
<div class="toast" id="toast" role="status"></div>

<script>
const DADOS = __DADOS__;
const META = __META__;
const INSIGHTS = __INSIGHTS__;
const ORDEM_DECISOR = __ORDEM__;   /* {campo: [rótulo, [opções]]} — vem do config.py */
const STATUS = ["Novo","Pesquisando","Contato encontrado","Abordado","Respondeu","Reunião","Proposta","Cliente","Descartado"];
const FONTES = ["","Apollo","Links","Ambos","Não encontrado"];
const CONF = ["","Inferência","Confirmado","Não faz comex"];
const CAMPOS_INS = Object.keys(INSIGHTS);
const CAMPOS = ["status","nome","cargo","email","telefone","linkedin","fonte",...CAMPOS_INS,"objecao","proxima","data","entrega"];

/* ===== Layout de importação do RD Station =====
   PROVISÓRIO até termos a planilha modelo da conta da diretora.
   Para ajustar: troque só o texto do cabeçalho (1º item) ou a ordem das linhas. */
const RD_COLUNAS = [
  ["Nome da negociação", (d,r) => `Frete — ${d.fantasia||d.razao}`],
  ["Empresa",            (d,r) => d.fantasia||d.razao],
  ["Razão social",       (d,r) => d.razao],
  ["CNPJ",               (d,r) => d.cnpj],
  ["Nome do contato",    (d,r) => r.nome],
  ["Cargo",              (d,r) => r.cargo],
  ["Email",              (d,r) => (r.email||"").trim()],
  ["Telefone",           (d,r) => r.telefone],
  ["LinkedIn",           (d,r) => r.linkedin],
  ["Etapa",              (d,r) => r.status],
  ["Responsável",        (d,r) => META.vendedor],
  ["Fonte",              (d,r) => r.fonte],
  ["Origem",             (d,r) => META.origem],
  ["Data de entrega",    (d,r) => r.entrega],
  ["Segmento",           (d,r) => d.segmento],
  ["Grau",               (d,r) => d.grau],
  ["Score",              (d,r) => d.score],
  ["Sinal comex",        (d,r) => d.comex],
  ...Object.entries(INSIGHTS).map(([k,[rot]]) => [rot, (d,r) => r[k]||""]),
  ["Cidade",             (d,r) => d.municipio],
  ["Estado",             (d,r) => d.uf],
  ["Observações",        (d,r) => [r.objecao, r.proxima && ("Próxima ação: " + r.proxima + (r.data ? " em " + r.data : ""))].filter(Boolean).join(" | ")],
];
/* data LOCAL (aaaa-mm-dd): toISOString() é UTC e vira o dia seguinte depois das 21h em Brasília */
const diaLocal = (d = new Date()) => `${d.getFullYear()}-${String(d.getMonth()+1).padStart(2,"0")}-${String(d.getDate()).padStart(2,"0")}`;
const RE_EMAIL = /^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/;
const $ = id => document.getElementById(id);
const brl = new Intl.NumberFormat("pt-BR",{style:"currency",currency:"BRL",maximumFractionDigits:0});
const usd = new Intl.NumberFormat("pt-BR",{style:"currency",currency:"USD",maximumFractionDigits:0});

let estado = {}, atual = null, visiveis = [], podeSalvar = true;
try { estado = JSON.parse(localStorage.getItem(META.chave) || "{}"); localStorage.setItem("__t","1"); }
catch(e){ podeSalvar = false; $("aviso").style.display = "block"; }

let historico = [];
try { historico = JSON.parse(localStorage.getItem(META.chave + "::historico") || "[]"); } catch(e){}

const reg = id => (estado[id] ||= {status:"Novo"});
const nomeConta = id => { const d = DADOS.find(x => x.id===id); return d ? (d.fantasia||d.razao) : ""; };
const LINKS_NOME = {empresa:"Empresa no LinkedIn", telefone:"Telefone no Maps", pessoas:"Pessoas de comex"};
const ROTULO = {nome:"Nome",cargo:"Cargo",telefone:"Telefone",linkedin:"LinkedIn do contato",fonte:"Fonte do contato",
  objecao:"Objeção / feedback",proxima:"Próxima ação",data:"Data da próxima ação"};
Object.entries(INSIGHTS).forEach(([k,[rot]]) => ROTULO[k] = rot);
function registrar(id, tipo, detalhe, extra){
  historico.push({t:new Date().toISOString(), id:id||"", empresa:id?nomeConta(id):"", tipo, detalhe,
    campo:extra?.campo||"", de:extra?.de||"", para:extra?.para||"", vendedor:META.vendedor||""});
  salvarHist(); $("qtdHist").textContent = historico.length;
  if(!$("painelHist").hidden) desenharHist();
  if(id && id===atual) desenharTimeline(id);
}
let timerH;
function salvarHist(){
  if(!podeSalvar) return;
  clearTimeout(timerH);
  timerH = setTimeout(() => { try { localStorage.setItem(META.chave + "::historico", JSON.stringify(historico)); }
    catch(e){ $("aviso").style.display = "block"; } }, 300);
}
const fmtQuando = iso => { const d = new Date(iso);
  return d.toLocaleDateString("pt-BR",{day:"2-digit",month:"2-digit"}) + " " + d.toLocaleTimeString("pt-BR",{hour:"2-digit",minute:"2-digit"}); };
function mudarStatus(id, novo, auto){
  const r = reg(id), antes = r.status || "Novo";
  if(antes === novo) return;
  r.status = novo;
  const s = document.querySelector('select[data-c="status"]'); if(s && id===atual) s.value = novo;
  registrar(id, "Status", `${antes} → ${novo}${auto ? " (automático)" : ""}`, {campo:"status", de:antes, para:novo});
  if(novo==="Descartado" && !r.motivo_perda) toast("Descartada: marque o motivo de perda na ficha");
  atualizarLinha(id);
}
const emailOk = id => RE_EMAIL.test((estado[id]?.email || "").trim());
const situacao = id => emailOk(id) ? "ok" : ((estado[id]?.nome || "").trim() ? "meio" : "");
const esc = s => String(s ?? "").replace(/[&<>"]/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c]));

let timer;
function salvar(){
  if(!podeSalvar) return;
  clearTimeout(timer);
  timer = setTimeout(() => {
    try { localStorage.setItem(META.chave, JSON.stringify(estado));
      $("salvo").textContent = "Salvo às " + new Date().toLocaleTimeString("pt-BR",{hour:"2-digit",minute:"2-digit"}); }
    catch(e){ $("aviso").style.display = "block"; }
  }, 300);
}
function toast(t){ const el=$("toast"); el.textContent=t; el.classList.add("on"); setTimeout(()=>el.classList.remove("on"),2200); }

/* topo */
$("titulo").textContent = META.carteira;
$("sub").textContent = (META.vendedor ? META.vendedor + " — " : "") + DADOS.length + " contas, gerado em " + META.gerado;
document.title = "Cockpit — " + META.carteira;

function progresso(){
  const feitos = DADOS.filter(d => emailOk(d.id)).length;
  const n = 20, cheios = Math.round(n * feitos / DADOS.length);
  $("containers").innerHTML = Array.from({length:n},(_,i)=>`<i class="${i<cheios?"cheio":""}"></i>`).join("");
  $("progresso").textContent = `${feitos} de ${DADOS.length} com e-mail (${Math.round(100*feitos/DADOS.length)}%)`;
  $("bRD").disabled = feitos === 0;
}

/* filtros */
function opcoes(sel, valores){ [...new Set(valores)].filter(Boolean).sort().forEach(v => sel.insertAdjacentHTML("beforeend",`<option>${esc(v)}</option>`)); }
opcoes($("fSeg"), DADOS.map(d=>d.segmento));
opcoes($("fUF"), DADOS.map(d=>d.uf));
STATUS.forEach(s => $("fStatus").insertAdjacentHTML("beforeend",`<option>${s}</option>`));
["busca","fSeg","fGrau","fComex","fUF","fStatus","fPend"].forEach(id => $(id).addEventListener("input", lista));

function lista(){
  const q = $("busca").value.trim().toLowerCase(), qd = q.replace(/\D/g,"");
  const f = {seg:$("fSeg").value, grau:$("fGrau").value, comex:$("fComex").value, uf:$("fUF").value, st:$("fStatus").value, pend:$("fPend").checked};
  visiveis = DADOS.filter(d => {
    if(f.seg && d.segmento!==f.seg) return false;
    if(f.grau && d.grau!==f.grau) return false;
    if(f.comex && d.comex!==f.comex) return false;
    if(f.uf && d.uf!==f.uf) return false;
    if(f.st && (estado[d.id]?.status||"Novo")!==f.st) return false;
    if(f.pend && emailOk(d.id)) return false;
    if(q){ const alvo=(d.razao+" "+d.fantasia+" "+d.municipio).toLowerCase();
      if(!alvo.includes(q) && !(qd.length>=4 && d.cnpj.replace(/\D/g,"").includes(qd))) return false; }
    return true;
  });
  $("contagem").textContent = visiveis.length === DADOS.length ? `${DADOS.length} contas` : `${visiveis.length} de ${DADOS.length}`;
  $("vazio").hidden = visiveis.length > 0;
  $("linhas").innerHTML = visiveis.map(d => {
    const st = estado[d.id]?.status || "Novo", c = ["Alta","Média","Baixa"].includes(d.comex) ? d.comex : "outro";
    return `<tr data-id="${d.id}" class="${atual===d.id?"ativo":""}" tabindex="0">
      <td class="n">${d.rank}</td><td><span class="selo g-${esc(d.grau)}">${esc(d.grau)}</span></td>
      <td class="emp">${esc(d.fantasia||d.razao)}<small>${esc(d.municipio)}/${esc(d.uf)}</small></td>
      <td>${esc(d.segmento)}</td><td><span class="selo c-${c}">${esc(d.comex||"—")}</span></td>
      <td class="status">${esc(st)}</td><td><span class="ponto ${situacao(d.id)}" title="${situacao(d.id)==="ok"?"E-mail válido":situacao(d.id)==="meio"?"Contato sem e-mail":"Sem contato"}"></span></td></tr>`;
  }).join("");
}
$("linhas").addEventListener("click", e => { const tr=e.target.closest("tr"); if(tr) abrir(tr.dataset.id); });
$("linhas").addEventListener("keydown", e => { if(e.key==="Enter"){ const tr=e.target.closest("tr"); if(tr) abrir(tr.dataset.id); }});

/* ficha */
function abrir(id){
  atual = id;
  const d = DADOS.find(x => x.id===id), r = reg(id);
  const c = ["Alta","Média","Baixa"].includes(d.comex) ? d.comex : "outro";
  if(r.comex_conf === undefined && c !== "outro") r.comex_conf = "Inferência";
  const usados = r._links || {};
  const sel = (nome, lista, val) => `<select data-c="${nome}">${lista.map(o=>`<option ${o===(val||"")?"selected":""} value="${esc(o)}">${esc(o||"—")}</option>`).join("")}</select>`;
  $("ficha").innerHTML = `
    <h2>${esc(d.fantasia||d.razao)}</h2>
    <div class="sub">${esc(d.razao)} — CNPJ ${esc(d.cnpj)}</div>
    <div class="linha-selos"><span class="selo g-${esc(d.grau)}">Grau ${esc(d.grau)}</span>
      <span class="selo c-outro">Score ${d.score ?? "—"}</span><span class="selo c-${c}">Comex ${esc(d.comex||"—")}</span>
      <span class="selo c-outro">${esc(d.segmento)}</span></div>
    <dl class="dados">
      <dt>Atividade</dt><dd>${esc(d.atividade)}</dd>
      <dt>Local</dt><dd>${esc(d.municipio)}/${esc(d.uf)}${d.unidades>1?` — ${d.unidades} unidades na base`:""}</dd>
      ${d.outras?`<dt>Outras unidades</dt><dd>${esc(d.outras)}</dd>`:""}
      <dt>Capital social</dt><dd>${d.capital!=null?brl.format(d.capital):"—"}</dd>
      <dt>Exportação da cidade no setor</dt><dd>${d.exp?usd.format(d.exp):"—"}</dd>
      <dt>Importação da cidade no setor</dt><dd>${d.imp?usd.format(d.imp):"—"}</dd>
      <dt>Principais destinos</dt><dd>${esc(d.destinos)||"—"}</dd>
    </dl>
    ${d.hipotese ? `<div class="abordagem">
      <p><b>Perfil de carga</b> — ${esc(d.carga)}</p>
      <p><b>Por que abordar</b> — ${esc(d.hipotese)}</p>
      <p><b>Pergunta de abertura</b> — “${esc(d.pergunta)}”</p></div>` : ""}
    <p class="nota">Comex e perfil de carga são inferência pelo município e pelo setor, não prova. Confirme na conversa e marque abaixo.</p>
    <div class="links">
      <a href="${d.links.empresa}" target="_blank" rel="noopener" data-l="empresa" class="${usados.empresa?"usado":""}">Empresa no LinkedIn</a>
      <a href="${d.links.telefone}" target="_blank" rel="noopener" data-l="telefone" class="${usados.telefone?"usado":""}">Telefone no Maps</a>
      <a href="${d.links.pessoas}" target="_blank" rel="noopener" data-l="pessoas" class="${usados.pessoas?"usado":""}">Pessoas de comex</a>
    </div>
    <details class="dica"><summary>Quem procurar (nesta ordem) e como conferir</summary>
      <ol>${ORDEM_DECISOR.map(o=>`<li>${esc(o)}</li>`).join("")}</ol>
      <p>Confira se a pessoa trabalha <b>hoje</b> na empresa (cargo atual, não experiência passada).
      Telefone de site de CNPJ (Econodata, Casa dos Dados) costuma ser do contador: prefira o do Maps ou do site oficial.</p>
    </details>
    <fieldset><legend>Contato</legend>
      <div class="campos">
        <label>Status ${sel("status", STATUS, r.status)}</label>
        <label>Fonte do contato ${sel("fonte", FONTES, r.fonte)}</label>
        <label>Nome<input data-c="nome" value="${esc(r.nome)}" autocomplete="off"></label>
        <label>Cargo<input data-c="cargo" value="${esc(r.cargo)}" autocomplete="off"></label>
        <label>E-mail<input data-c="email" type="email" value="${esc(r.email)}" autocomplete="off"><span class="erro" id="erroEmail"></span></label>
        <label>Telefone<input data-c="telefone" value="${esc(r.telefone)}" autocomplete="off"></label>
        <label class="full">LinkedIn do contato<input data-c="linkedin" value="${esc(r.linkedin)}" placeholder="https://www.linkedin.com/in/..." autocomplete="off"></label>
        <label>Data da próxima ação<input data-c="data" type="date" value="${esc(r.data)}"></label>
        <label class="full">Próxima ação<input data-c="proxima" value="${esc(r.proxima)}" autocomplete="off"></label>
        <label class="full">Objeção / feedback<textarea data-c="objecao">${esc(r.objecao)}</textarea></label>
      </div>
    </fieldset>
    <fieldset class="insights"><legend>O que você descobriu <small>(alimenta a melhoria da base)</small></legend>
      <div class="campos">
        ${Object.entries(INSIGHTS).map(([k,[rot,ops]]) =>
          `<label${k==="motivo_perda"?' class="full"':''}>${esc(rot)} ${sel(k, ["",...ops], r[k] || (k==="comex_conf" && c!=="outro" ? "Inferência" : ""))}</label>`).join("")}
      </div>
      <p class="nota">Preencha o que souber, mesmo que a conta seja descartada: descarte com motivo também ensina a base.</p>
    </fieldset>
    <div class="rodape-ficha"><button class="btn sinal" id="bProxima">Próxima conta</button>
      <span class="atalho">Ctrl + Enter</span></div>
    <div class="tl" id="timeline"></div>`;
  validarEmail(); desenharTimeline(id);
  document.querySelectorAll("tbody tr").forEach(tr => tr.classList.toggle("ativo", tr.dataset.id===id));
  document.querySelector(`tr[data-id="${id}"]`)?.scrollIntoView({block:"nearest"});
  $("ficha").scrollTop = 0;
}
$("ficha").addEventListener("input", e => {
  const campo = e.target.dataset.c; if(!campo || !atual) return;
  const r = reg(atual);
  if(campo==="status"){ mudarStatus(atual, e.target.value, false); salvar(); progresso(); return; }
  r[campo] = e.target.value;
  if(campo==="email"){ validarEmail();
    if(emailOk(atual) && !r.entrega) r.entrega = diaLocal();
    if(emailOk(atual) && ["Novo","Pesquisando"].includes(r.status||"Novo")) mudarStatus(atual, "Contato encontrado", true); }
  if(campo==="nome" && (r.status||"Novo")==="Novo" && e.target.value.trim()) mudarStatus(atual, "Pesquisando", true);
  salvar(); progresso(); atualizarLinha(atual);
});
/* anotações entram no histórico quando o campo é concluído (ao sair dele) */
$("ficha").addEventListener("change", e => {
  const campo = e.target.dataset.c; if(!campo || !atual || campo==="status") return;
  const r = reg(atual), v = (e.target.value||"").trim();
  r._ult ||= {};
  if((r._ult[campo]||"") === v) return;
  const anterior = r._ult[campo] || "";
  r._ult[campo] = v; salvar();
  if(CAMPOS_INS.includes(campo)){ contarIns(); if(!$("painelIns").hidden) desenharIns(); registrar(atual, "Insight", `${ROTULO[campo]}: ${v || "(apagado)"}`, {campo, de:anterior, para:v}); return; }
  if(campo==="email"){ if(emailOk(atual)) registrar(atual, "Contato", `E-mail registrado: ${v}${r.nome ? " (" + r.nome + (r.cargo ? ", " + r.cargo : "") + ")" : ""}`); return; }
  if(!v) { registrar(atual, "Anotação", `${ROTULO[campo]||campo} apagado`, {campo, de:anterior, para:""}); return; }
  const tipo = ["nome","cargo","telefone","linkedin","fonte"].includes(campo) ? "Contato" : "Anotação";
  registrar(atual, tipo, `${ROTULO[campo]||campo}: ${v}`, {campo, de:anterior, para:v});
});
$("ficha").addEventListener("click", e => {
  const a = e.target.closest("a[data-l]");
  if(a && atual){ const r=reg(atual); (r._links ||= {})[a.dataset.l]=1; a.classList.add("usado");
    registrar(atual, "Pesquisa", `Abriu ${LINKS_NOME[a.dataset.l]}`);
    if((r.status||"Novo")==="Novo") mudarStatus(atual, "Pesquisando", true);
    salvar(); }
  if(e.target.id==="bProxima") proxima();
});
function desenharTimeline(id){
  const el = $("timeline"); if(!el) return;
  const itens = historico.filter(h => h.id===id).slice(-12).reverse();
  el.innerHTML = itens.length ? `<h3>Histórico desta conta</h3><ol>${itens.map(h =>
    `<li><time>${fmtQuando(h.t)}</time><span><b>${esc(h.tipo)}</b> — ${esc(h.detalhe)}</span></li>`).join("")}</ol>` : "";
}
function validarEmail(){
  const inp = document.querySelector('input[data-c="email"]'); if(!inp) return;
  const v = inp.value.trim();
  inp.classList.toggle("invalido", v!=="" && !RE_EMAIL.test(v));
  inp.classList.toggle("valido", RE_EMAIL.test(v));
  $("erroEmail").textContent = v!=="" && !RE_EMAIL.test(v) ? "Formato inválido — não vai para o RD" : "";
}
function atualizarLinha(id){
  const tr = document.querySelector(`tr[data-id="${id}"]`); if(!tr) return;
  tr.querySelector(".status").textContent = estado[id]?.status || "Novo";
  tr.querySelector(".ponto").className = "ponto " + situacao(id);
}
function proxima(){
  const base = visiveis.length ? visiveis : DADOS;
  const i = atual ? base.findIndex(d => d.id===atual) : -1;
  const ordem = [...base.slice(i+1), ...base.slice(0, i+1)];
  const alvo = ordem.find(d => !emailOk(d.id) && (estado[d.id]?.status||"Novo")!=="Descartado");
  if(alvo) abrir(alvo.id); else toast("Todas as contas desta lista já têm contato ou foram descartadas");
}
$("bComecar")?.addEventListener("click", proxima);

/* abas */
function aba(qual){
  [["contas","abaContas","painelContas"],["hist","abaHist","painelHist"],["ins","abaIns","painelIns"]].forEach(([k,b,p]) => {
    $(b).setAttribute("aria-selected", k===qual); $(p).hidden = k!==qual; });
  if(qual==="hist") desenharHist();
  if(qual==="ins") desenharIns();
}
$("abaContas").addEventListener("click", () => aba("contas"));
$("abaHist").addEventListener("click", () => aba("hist"));
$("abaIns").addEventListener("click", () => aba("ins"));

/* insights: o que os vendedores descobriram, agregado por campo */
const temIns = r => CAMPOS_INS.some(k => r[k] && !(k==="comex_conf" && r[k]==="Inferência"));
function contarIns(){ $("qtdIns").textContent = Object.values(estado).filter(temIns).length; }
function desenharIns(){
  const regs = Object.values(estado).filter(temIns);
  $("insVazio").hidden = regs.length > 0;
  const desc = regs.filter(r => r.status==="Descartado").length;
  $("insResumo").innerHTML = `<b>${regs.length}</b> contas com insight · <b>${desc}</b> descartadas` +
    (desc ? ` · <b>${regs.filter(r=>r.status==="Descartado" && r.motivo_perda).length}</b> com motivo` : "");
  $("insGrade").innerHTML = regs.length ? Object.entries(INSIGHTS).map(([k,[rot,ops]]) => {
    const vals = regs.map(r => r[k]).filter(v => v && !(k==="comex_conf" && v==="Inferência"));
    const tot = vals.length || 1;
    const linhas = ops.map(o => [o, vals.filter(v=>v===o).length]).filter(([,n])=>n>0).sort((a,b)=>b[1]-a[1]);
    return `<div class="ins-card"><h4>${esc(rot)} <small style="color:var(--suave);font-weight:400">(${vals.length})</small></h4>` +
      (linhas.length ? linhas.map(([o,n]) => `<div class="barra"><span>${esc(o)}</span><span>${n}</span><i><b style="width:${Math.round(100*n/tot)}%"></b></i></div>`).join("")
                     : `<div class="nota">Ainda sem respostas</div>`) + `</div>`;
  }).join("") : "";
}
$("bInsExcel").addEventListener("click", () => {
  const cel = v => { const t = String(v ?? ""); return /[";\n]/.test(t) ? `"${t.replace(/"/g,'""')}"` : t; };
  const ultima = id => { const h = historico.filter(x=>x.id===id); return h.length ? h[h.length-1].t : ""; };
  const cab = ["CNPJ","Empresa","Segmento","UF","Grau","Score","Sinal comex (inferência)","Status",
    ...Object.values(INSIGHTS).map(v=>v[0]),"Objeção / feedback","Fonte do contato","Última ação","Vendedor","Carteira"];
  const linhas = DADOS.filter(d => estado[d.id] && (temIns(estado[d.id]) || (estado[d.id].status||"Novo")!=="Novo")).map(d => { const r = estado[d.id];
    return [d.cnpj,d.fantasia||d.razao,d.segmento,d.uf,d.grau,d.score,d.comex,r.status||"Novo",...CAMPOS_INS.map(k=>r[k]||""),
      r.objecao,r.fonte,ultima(d.id),META.vendedor,META.carteira]; });
  baixar(`insights_${arq(META.carteira)}_${arq(META.vendedor||"geral")}_${hoje()}.csv`,
    "\ufeff" + [cab,...linhas].map(l=>l.map(cel).join(";")).join("\r\n"), "text/csv;charset=utf-8");
  registrar("", "Exportação", `Insights baixados (${linhas.length} contas)`);
  toast(`Insights de ${linhas.length} contas baixados`);
});
["histPeriodo","histTipo"].forEach(id => $(id).addEventListener("input", desenharHist));
$("busca").addEventListener("input", () => { if(!$("painelHist").hidden) desenharHist(); });

function histFiltrado(){
  const dias = +$("histPeriodo").value, tipo = $("histTipo").value, q = $("busca").value.trim().toLowerCase();
  const corte = new Date(); corte.setHours(0,0,0,0); if(dias > 1) corte.setDate(corte.getDate() - (dias - 1));
  return historico.filter(h => (!dias || new Date(h.t) >= corte) && (!tipo || h.tipo===tipo)
    && (!q || (h.empresa + " " + h.detalhe).toLowerCase().includes(q))).slice().reverse();
}
function desenharHist(){
  const itens = histFiltrado();
  const contas = new Set(itens.filter(h=>h.id).map(h=>h.id)).size;
  const contatos = itens.filter(h => h.tipo==="Contato" && h.detalhe.startsWith("E-mail")).length;
  const avancos = itens.filter(h => h.tipo==="Status" && !h.detalhe.includes("automático")).length;
  $("histResumo").innerHTML = `<b>${itens.length}</b> ações · <b>${contas}</b> contas trabalhadas · <b>${contatos}</b> e-mails encontrados · <b>${avancos}</b> mudanças de etapa`;
  $("histVazio").hidden = itens.length > 0;
  const cls = {Status:"acao-status", Contato:"acao-contato", Pesquisa:"acao-link", "Exportação":"acao-export", Insight:"acao-insight"};
  $("histLinhas").innerHTML = itens.map(h => `<tr data-id="${h.id}" tabindex="0">
    <td class="quando">${fmtQuando(h.t)}</td><td class="emp">${esc(h.empresa||"—")}</td>
    <td class="acao ${cls[h.tipo]||""}">${esc(h.tipo)}</td><td>${esc(h.detalhe)}</td></tr>`).join("");
}
$("histLinhas").addEventListener("click", e => { const tr=e.target.closest("tr"); if(tr && tr.dataset.id) abrir(tr.dataset.id); });
$("histLinhas").addEventListener("keydown", e => { if(e.key==="Enter"){ const tr=e.target.closest("tr"); if(tr && tr.dataset.id) abrir(tr.dataset.id); }});
document.addEventListener("keydown", e => { if(e.key==="Enter" && (e.ctrlKey||e.metaKey)){ e.preventDefault(); proxima(); }});

/* exportações */
function baixar(nome, conteudo, tipo){
  const url = URL.createObjectURL(new Blob([conteudo],{type:tipo}));
  const a = Object.assign(document.createElement("a"),{href:url,download:nome});
  document.body.appendChild(a); a.click(); a.remove(); setTimeout(()=>URL.revokeObjectURL(url),1000);
}
const hoje = () => diaLocal();
const arq = t => t.normalize("NFD").replace(/[\u0300-\u036f]/g,"").toLowerCase().replace(/[^a-z0-9]+/g,"-").replace(/^-|-$/g,"");
const csvCel = v => { const s=String(v ?? ""); return /[",\n;]/.test(s) ? `"${s.replace(/"/g,'""')}"` : s; };

$("bRD").addEventListener("click", () => {
  const prontos = DADOS.filter(d => emailOk(d.id) && (estado[d.id]?.status||"") !== "Descartado");
  const linhas = prontos.map(d => RD_COLUNAS.map(([,f]) => f(d, estado[d.id])));
  baixar(`rd-station_${arq(META.carteira)}_${arq(META.vendedor||"geral")}_${hoje()}.csv`,
    "\ufeff" + [RD_COLUNAS.map(c=>c[0]), ...linhas].map(l=>l.map(csvCel).join(",")).join("\r\n"), "text/csv;charset=utf-8");
  registrar("", "Exportação", `${linhas.length} ${linhas.length===1?"negociação exportada":"negociações exportadas"} para o RD Station`);
  toast(`${linhas.length} ${linhas.length===1?"negociação":"negociações"} no arquivo do RD Station`);
});
$("bPlanilha").addEventListener("click", () => {
  const cab = ["#","Grau","Score","Segmento","Atividade","Empresa","Razão social","CNPJ","Município","UF","Capital social (R$)",
    "Sinal comex","Exportação da cidade no setor (US$)","Principais destinos","Perfil de carga",
    "Status","Contato","Cargo","E-mail","Telefone","LinkedIn","Fonte",...Object.values(INSIGHTS).map(v=>v[0]),"Objeção / feedback","Próxima ação","Data próx. ação","Data de entrega"];
  const cel = v => { const t = String(v ?? ""); return /[";\n]/.test(t) ? `"${t.replace(/"/g,'""')}"` : t; };
  const num = v => v==null ? "" : String(Math.round(v));
  const linhas = DADOS.map(d => { const r = estado[d.id] || {};
    return [d.rank,d.grau,d.score,d.segmento,d.atividade,d.fantasia||d.razao,d.razao,d.cnpj,d.municipio,d.uf,num(d.capital),
      d.comex,num(d.exp),d.destinos,d.carga,r.status||"Novo",r.nome,r.cargo,r.email,r.telefone,r.linkedin,r.fonte,...CAMPOS_INS.map(k=>r[k]||""),
      r.objecao,r.proxima,r.data,r.entrega]; });
  baixar(`planilha_${arq(META.carteira)}_${arq(META.vendedor||"geral")}_${hoje()}.csv`,
    "\ufeff" + [cab,...linhas].map(l=>l.map(cel).join(";")).join("\r\n"), "text/csv;charset=utf-8");
  registrar("", "Exportação", "Planilha da carteira baixada");
  toast("Planilha baixada — abre direto no Excel");
});
$("bHistExcel").addEventListener("click", () => {
  const itens = histFiltrado().slice().reverse();
  const cel = v => { const t = String(v ?? ""); return /[";\n]/.test(t) ? `"${t.replace(/"/g,'""')}"` : t; };
  const cab = ["Data","Hora","Data/hora ISO","Empresa","CNPJ","Ação","Campo","De","Para","Detalhe","Status atual","Vendedor","Carteira"];
  const linhas = itens.map(h => { const d = new Date(h.t), dd = DADOS.find(x=>x.id===h.id) || {};
    return [d.toLocaleDateString("pt-BR"), d.toLocaleTimeString("pt-BR",{hour:"2-digit",minute:"2-digit"}), h.t, h.empresa, dd.cnpj||"",
      h.tipo, ROTULO[h.campo]||h.campo||"", h.de||"", h.para||"", h.detalhe, h.id ? (estado[h.id]?.status||"Novo") : "", h.vendedor, META.carteira]; });
  baixar(`historico_${arq(META.carteira)}_${arq(META.vendedor||"geral")}_${hoje()}.csv`,
    "\ufeff" + [cab,...linhas].map(l=>l.map(cel).join(";")).join("\r\n"), "text/csv;charset=utf-8");
  toast(`Histórico baixado com ${linhas.length} ações`);
});
$("bRetorno").addEventListener("click", () => {
  const registros = Object.entries(estado).filter(([id,r]) => CAMPOS.some(c => (r[c]||"")!=="" && !(c==="status"&&r[c]==="Novo")))
    .map(([id,r]) => { const d = DADOS.find(x=>x.id===id) || {}; const o = {id, razao:d.razao, cnpj:d.cnpj};
      CAMPOS.forEach(c => o[c] = r[c] || ""); return o; });
  baixar(`retorno_${arq(META.carteira)}_${arq(META.vendedor||"geral")}_${hoje()}.json`,
    JSON.stringify({formato:2, meta:{...META, exportado:new Date().toISOString()}, insights:INSIGHTS, registros, historico}, null, 1), "application/json");
  registrar("", "Exportação", `Retorno exportado com ${registros.length} contas`);
  toast(`Retorno exportado com ${registros.length} contas trabalhadas`);
});
$("bImportar").addEventListener("click", () => $("arquivo").click());
$("arquivo").addEventListener("change", async e => {
  const f = e.target.files[0]; if(!f) return;
  try {
    const j = JSON.parse(await f.text()); let n = 0;
    (j.registros||[]).forEach(o => { if(!DADOS.some(d=>d.id===o.id)) return; const r = reg(o.id);
      CAMPOS.forEach(c => { if(o[c]) r[c] = o[c]; }); n++; });
    const chaves = new Set(historico.map(h => h.t + h.id + h.detalhe));
    (j.historico||[]).forEach(h => { if(!chaves.has(h.t + h.id + h.detalhe)) historico.push(h); });
    historico.sort((a,b) => a.t < b.t ? -1 : 1); salvarHist(); $("qtdHist").textContent = historico.length;
    salvar(); progresso(); lista(); contarIns(); if(atual) abrir(atual);
    toast(`${n} contas carregadas do retorno`);
  } catch(err){ toast("Arquivo inválido: use um .json exportado por este cockpit"); }
  e.target.value = "";
});

progresso(); lista(); $("qtdHist").textContent = historico.length; contarIns();
if(!podeSalvar) $("salvo").textContent = "Sem salvamento automático";
</script>
</body>
</html>
"""

ins_js = json.dumps(INSIGHTS, ensure_ascii=False).replace("</", "<\\/")
html = (HTML.replace("__DADOS__", dados).replace("__META__", meta_js).replace("__INSIGHTS__", ins_js).replace("__ORDEM__", json.dumps(ORDEM_DECISOR, ensure_ascii=False))
        .replace("__TITULO__", nome.replace("<", "").replace(">", "")))
saida = PASTA / f"cockpit_{slug(nome)}{'_' + slug(a.vendedor) if a.vendedor else ''}.html"
saida.write_text(html, encoding="utf-8")
print(f"Salvo: {saida.name} | {len(registros)} contas | carteira: {nome}")
print("Abra o arquivo com dois cliques (Chrome ou Edge).")
