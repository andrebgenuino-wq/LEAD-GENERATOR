"""
Compara duas versões da base_v3.csv (antes x depois de uma mudança de score) e confere a carteira fixa.
Só usa a biblioteca padrão: roda mesmo sem pandas.

Uso:
    python comparar_base.py --antes base_v3_antes.csv --depois base_v3.csv --lista piloto_lista.txt

Referência atual (CLAUDE.md): 3.285 empresas · 499 A / 1.032 B / 1.754 C · piloto 50 contas.
"""
import argparse
import csv
import re
import sys
from collections import Counter

REF_TOTAL = 3285
REF_GRAUS = {"A": 499, "B": 1032, "C": 1754}


def ler(caminho):
    with open(caminho, encoding="utf-8-sig", newline="") as f:
        return {r["cnpj_basico"].zfill(8): r for r in csv.DictReader(f, delimiter=";")}


def lista(caminho):
    ids = []
    with open(caminho, encoding="utf-8") as f:
        for linha in f:
            d = re.sub(r"\D", "", linha.split("#")[0])
            if d:
                ids.append(d.zfill(8))
    return ids


ap = argparse.ArgumentParser()
ap.add_argument("--antes", required=True)
ap.add_argument("--depois", required=True)
ap.add_argument("--lista", default="piloto_lista.txt")
a = ap.parse_args()

antes, depois = ler(a.antes), ler(a.depois)
ga, gd = Counter(r["grade_v3"] for r in antes.values()), Counter(r["grade_v3"] for r in depois.values())
alertas = []

print("== Totais")
print(f"  empresas: antes {len(antes):,} -> depois {len(depois):,} (referência {REF_TOTAL:,})")
for g in "ABC":
    print(f"  Grau {g}: antes {ga[g]:,} -> depois {gd[g]:,} (referência {REF_GRAUS[g]:,})")

saiu, entrou = set(antes) - set(depois), set(depois) - set(antes)
print(f"  saíram da base: {len(saiu)} | entraram: {len(entrou)}")

print("\n== Migração de grau (antes -> depois, só quem está nas duas)")
mig = Counter((antes[k]["grade_v3"], depois[k]["grade_v3"]) for k in set(antes) & set(depois))
for (x, y), n in sorted(mig.items()):
    if x != y:
        print(f"  {x} -> {y}: {n}")

print("\n== Sinal comex (depois)")
for s, n in Counter(r["comex_sinal"] for r in depois.values()).most_common():
    print(f"  {s}: {n}")

print("\n== Carteira fixa")
ids = lista(a.lista)
falta = [i for i in ids if i not in depois]
caiu = [i for i in ids if i in depois and i in antes and depois[i]["grade_v3"] != antes[i]["grade_v3"]]
print(f"  contas na lista: {len(ids)} | faltando na base nova: {len(falta)}")
if falta:
    alertas.append(f"{len(falta)} contas da carteira fixa sumiram da base: {', '.join(falta)}")
if caiu:
    print(f"  mudaram de grau (informativo, a carteira NÃO muda): "
          + ", ".join(f"{i} {antes[i]['grade_v3']}->{depois[i]['grade_v3']}" for i in caiu))

print("\n== Maiores variações de score (top 10)")
var = sorted(((int(depois[k]["score_v3"]) - int(antes[k]["score_v3"]), k) for k in set(antes) & set(depois)),
             key=lambda t: -abs(t[0]))[:10]
for d, k in var:
    if d:
        print(f"  {d:+d}  {k}  {depois[k]['razao_social'][:50]}")

print("\n== Resultado")
if alertas:
    for x in alertas:
        print(f"  [ALERTA] {x}")
    sys.exit(1)
print("  Nenhum alerta estrutural. Falta conferir o backtest [8] (S - N) na saída do score_v3.py.")
