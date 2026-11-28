"""
Lê os retornos dos vendedores (retorno_*.json exportados pelo cockpit), consolida os insights
por conta e mostra onde o score acertou e onde errou. É o "backtest de verdade" do projeto.

Uso (na pasta do projeto):
    python analisar_retornos.py                 # procura retorno_*.json na pasta e em retornos/
    python analisar_retornos.py --pasta retornos

Saídas:
    insights_consolidado.csv   1 linha por conta: último valor de cada insight + score/sinal da base
                               (SEM nome, e-mail ou telefone: dá para analisar sem expor dado pessoal)
    relatorio_retornos.md      leitura pronta: cobertura, acerto do sinal comex, porte, segmento, motivos
"""
import argparse
import json
from datetime import datetime
from pathlib import Path

import pandas as pd

from config import INSIGHTS, SEGMENTO, CAPITAL_FAIXAS

PASTA = Path(__file__).parent
ap = argparse.ArgumentParser(description="Consolida retornos do cockpit e mede o acerto do score")
ap.add_argument("--pasta", default="", help="pasta com os retorno_*.json (padrão: projeto + retornos/)")
a = ap.parse_args()

locais = [PASTA / a.pasta] if a.pasta else [PASTA, PASTA / "retornos"]
arquivos = sorted({f for p in locais if p.exists() for f in p.glob("retorno_*.json")})
if not arquivos:
    raise SystemExit("Nenhum retorno_*.json encontrado. Peça aos vendedores 'Exportar retorno' no cockpit "
                     "e salve os arquivos na pasta do projeto (ou em retornos/).")

POSITIVO = {"Respondeu", "Reunião", "Proposta", "Cliente"}
CAMPOS_INS = list(INSIGHTS)

# ------------------------------------------------------------- 1. lê e junta tudo
registros, eventos = [], []
for f in arquivos:
    j = json.loads(f.read_text(encoding="utf-8"))
    meta = j.get("meta", {})
    for r in j.get("registros", []):
        registros.append({**r, "carteira": meta.get("carteira", ""), "vendedor": meta.get("vendedor", ""),
                          "exportado": meta.get("exportado", ""), "arquivo": f.name})
    for h in j.get("historico", []):
        eventos.append({**h, "carteira": meta.get("carteira", ""), "arquivo": f.name})
print(f"Arquivos lidos: {len(arquivos)} | registros: {len(registros)} | eventos no histórico: {len(eventos)}")

reg = pd.DataFrame(registros)
ev = pd.DataFrame(eventos)
if reg.empty:
    raise SystemExit("Os retornos não têm contas trabalhadas ainda.")
reg["cnpj_basico"] = reg["id"].astype(str).str.zfill(8)
# a mesma conta pode vir em vários arquivos: vale o export mais recente
reg = reg.sort_values("exportado").drop_duplicates("cnpj_basico", keep="last")
for c in CAMPOS_INS + ["status", "objecao", "fonte"]:
    if c not in reg:
        reg[c] = ""
reg[CAMPOS_INS] = reg[CAMPOS_INS].fillna("")
reg.loc[reg["comex_conf"] == "Inferência", "comex_conf"] = ""   # padrão da tela, não é resposta

# eventos: quantas ações por conta e quando foi a última
if not ev.empty:
    ev["cnpj_basico"] = ev["id"].astype(str).str.zfill(8)
    ev = ev[ev["id"].astype(str) != ""]
    resumo_ev = ev.groupby("cnpj_basico").agg(acoes=("t", "size"), primeira_acao=("t", "min"), ultima_acao=("t", "max"))
    reg = reg.join(resumo_ev, on="cnpj_basico")

# ------------------------------------------------------------- 2. junta com a base (score e sinais)
base = pd.read_csv(PASTA / "base_v3.csv", sep=";", dtype=str, encoding="utf-8-sig")
base["cnpj_basico"] = base["cnpj_basico"].str.zfill(8)
base["segmento"] = base["cnae_principal"].str.zfill(7).str[:4].map(SEGMENTO).fillna("Outros")
cols_base = ["cnpj_basico", "razao_social", "segmento", "uf", "faixa_capital", "score_v3", "grade_v3",
             "comex_sinal", "comex_confianca", "volume_sinal"]
cols_base = [c for c in cols_base if c in base]
d = reg.merge(base[cols_base], on="cnpj_basico", how="left", suffixes=("", "_base"))
d["score_v3"] = pd.to_numeric(d["score_v3"], errors="coerce")
fora = d["score_v3"].isna().sum()

d["resultado"] = d["status"].map(lambda s: "positivo" if s in POSITIVO else ("descartado" if s == "Descartado" else "em aberto"))
d["faz_comex"] = d["comex_conf"].map(lambda v: "" if v in ("", "Não soube dizer") else ("não" if v == "Não faz comex" else "sim"))
d["faz_fcl"] = d.apply(lambda r: "" if not r["modal"] and not r["volume"] else
                       ("sim" if r["modal"] == "Marítimo FCL" or r["volume"] in ("3 a 10", "11 a 30", "Mais de 30") else "não"), axis=1)
d["decisor_achado"] = d["decisor"].map(lambda v: "" if not v else ("não" if v == "Não encontrado" else "sim"))

saida = ["cnpj_basico", "razao_social", "segmento", "uf", "faixa_capital", "grade_v3", "score_v3", "comex_sinal",
         "comex_confianca", "volume_sinal", "status", "resultado", *CAMPOS_INS, "faz_comex", "faz_fcl",
         "decisor_achado", "objecao", "fonte", "acoes", "primeira_acao", "ultima_acao", "carteira", "vendedor"]
saida = [c for c in saida if c in d]
d[saida].to_csv(PASTA / "insights_consolidado.csv", index=False, sep=";", encoding="utf-8-sig")


# ------------------------------------------------------------- 3. relatório
def taxa(serie, valor="sim"):
    s = serie[serie != ""]
    return f"{(s == valor).mean():.0%} ({(s == valor).sum()}/{len(s)})" if len(s) else "—"


def tabela(por, titulo):
    if por not in d or d[por].isna().all():
        return ""
    g = d.groupby(d[por].fillna("—"))
    t = pd.DataFrame({
        "contas": g.size(),
        "faz comex": g["faz_comex"].apply(taxa),
        "faz FCL": g["faz_fcl"].apply(taxa),
        "decisor achado": g["decisor_achado"].apply(taxa),
        "positivo": g["resultado"].apply(lambda s: f"{(s == 'positivo').sum()}"),
        "descartado": g["resultado"].apply(lambda s: f"{(s == 'descartado').sum()}"),
    })
    try:
        corpo = t.to_markdown()
    except ImportError:          # sem a biblioteca tabulate: tabela em texto simples
        corpo = "```\n" + t.to_string() + "\n```"
    return f"\n### {titulo}\n\n" + corpo + "\n"


L = [f"# Relatório de retornos — {datetime.now():%d/%m/%Y %H:%M}", "",
     f"Arquivos: {len(arquivos)} · contas trabalhadas: **{len(d)}** · eventos de conta: {len(ev)}"
     + (f" · {fora} contas não estão mais na base_v3" if fora else ""), "",
     "## Cobertura dos insights", ""]
for k, (rot, _) in INSIGHTS.items():
    n = (d[k] != "").sum()
    L.append(f"- {rot}: {n} de {len(d)} contas ({n / len(d):.0%})")

g = d.groupby("resultado")["score_v3"].mean().round(1)
L += ["", "## O score separa as contas boas das ruins?", "",
      "Score médio por resultado (o score acerta se **positivo > em aberto > descartado**):", ""]
L += [f"- {k}: {v}" for k, v in g.items()]
L.append(tabela("comex_sinal", "Sinal comex (inferência) × realidade"))
L.append(tabela("faixa_capital", "Porte (capital social) × realidade"))
L.append(tabela("segmento", "Segmento × realidade"))
L.append(tabela("grade_v3", "Grau × realidade"))

mot = d.loc[d["motivo_perda"] != "", "motivo_perda"].value_counts()
L += ["", "## Motivos de perda", ""] + ([f"- {m}: {n}" for m, n in mot.items()] or ["- Nenhum motivo registrado ainda"])
sem_motivo = ((d["resultado"] == "descartado") & (d["motivo_perda"] == "")).sum()
if sem_motivo:
    L.append(f"\n**Atenção:** {sem_motivo} contas descartadas sem motivo. Sem motivo, o descarte não ensina nada à base.")

L += ["", "## Leitura", "",
      "- Com menos de ~30 contas por linha, trate as taxas como pista, não como regra.",
      "- Ajuste no score só entra se melhorar o backtest (ver CLAUDE.md).",
      "- Os campos de insight estão no config.py (INSIGHTS)."]
(PASTA / "relatorio_retornos.md").write_text("\n".join(x for x in L if x is not None), encoding="utf-8")

print(f"Contas consolidadas: {len(d)} | positivas: {(d['resultado'] == 'positivo').sum()} | "
      f"descartadas: {(d['resultado'] == 'descartado').sum()}")
print("Score médio por resultado: " + " | ".join(f"{k}: {v}" for k, v in g.items()))
print("Salvo: insights_consolidado.csv, relatorio_retornos.md")
