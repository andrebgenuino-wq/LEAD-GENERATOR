"""
Lead-generator — Expansão da base para os 10 arquivos da Receita

Recria o pipeline original (o filtro_leads.py se perdeu) e roda sobre TODOS os arquivos
Estabelecimentos0..9 e Empresas0..9, lendo direto dos .zip (não precisa descompactar).

Etapas (as mesmas do pipeline original):
  1. Estabelecimentos ativos (situação 02) com CNAE principal em cnaes_industriais.csv
  2. Junta Empresas: razão social, natureza jurídica, capital social, porte
  3. Porte 03 (EPP) ou 05 (Demais)                     → leads_qualificados.csv
  4. CNAE nos 26 prioritários + nome do município       → leads_scored.csv (score v1)
  Extra desta versão: guarda CNAE secundário, data de início e matriz/filial, e grava
  empresas_cadastro.csv (natureza + capital) para o score_v3 não precisar ler o EMPRECSV de 2 GB.

Antes de rodar:
  - Baixe Estabelecimentos1..9.zip e Empresas1..9.zip do MESMO mês do arquivo 0 (2026-09)
    e salve na pasta Lead-generator, sem descompactar e sem renomear.
  - Os arquivos antigos leads_qualificados.csv e leads_scored.csv são guardados
    automaticamente como *_lote0.csv antes de serem substituídos.

Uso:  python expandir_base.py
      (pode interromper e rodar de novo: arquivos já processados ficam em expansao/ e são pulados)
Depois: python score_v3.py   e   python gerar_html.py ...
"""
import re
import shutil
import sys
import time
import zipfile
from pathlib import Path

import pandas as pd

PASTA = Path(__file__).parent
TMP = PASTA / "expansao"
TMP.mkdir(exist_ok=True)

# regras do pipeline v1 (CNAEs, porte, UF) vêm do config.py
from config import CNAE_SCORE, PORTE_SCORE, UF_T1, UF_T2, CNAES_INDUSTRIAIS_EXTRA

# layout oficial (sem cabeçalho, ';', latin-1)
EST_COLS = {0: "cnpj_basico", 1: "cnpj_ordem", 2: "cnpj_dv", 3: "matriz_filial", 4: "nome_fantasia",
            5: "situacao", 10: "data_inicio", 11: "cnae_principal", 12: "cnae_secundaria",
            19: "uf", 20: "municipio"}
EMP_COLS = {0: "cnpj_basico", 1: "razao_social", 2: "natureza_juridica", 4: "capital_social", 5: "porte"}
CHUNK = 1_000_000


def so_dig(x):
    return re.sub(r"\D", "", str(x))


def fontes(prefixo, sufixo):
    """Arquivos Prefixo0..9: .zip na pasta, ou já descompactados (*.ESTABELE / *.EMPRECSV)."""
    achados = {}
    for z in PASTA.glob(f"{prefixo}*.zip"):
        m = re.search(rf"{prefixo}(\d)", z.name)
        if m:
            achados[int(m.group(1))] = ("zip", z)
    for f in list(PASTA.glob(f"*{sufixo}")) + list(PASTA.glob(f"*/*{sufixo}")):
        m = re.search(r"Y(\d)\.", f.name)
        if m and int(m.group(1)) not in achados:
            achados[int(m.group(1))] = ("csv", f)
    return dict(sorted(achados.items()))


def ler(origem, cols):
    tipo, caminho = origem
    kw = dict(sep=";", header=None, dtype=str, encoding="latin-1", usecols=list(cols),
              chunksize=CHUNK, on_bad_lines="skip")
    if tipo == "zip":
        zf = zipfile.ZipFile(caminho)
        interno = max(zf.infolist(), key=lambda i: i.file_size)
        return pd.read_csv(zf.open(interno), **kw), zf
    return pd.read_csv(caminho, **kw), None


def etapa(titulo):
    print("\n" + titulo)
    return time.time()


# --------------------------------------------------------------- CNAEs industriais
ind = pd.read_csv(PASTA / "cnaes_industriais.csv", dtype=str)
CNAES_IND = set(ind["codigo"].map(so_dig).str.zfill(7)) | CNAES_INDUSTRIAIS_EXTRA
print("=" * 64 + "\nEXPANSÃO DA BASE\n" + "=" * 64)
print(f"CNAEs industriais: {len(CNAES_IND)} | prioritários (score v1): {len(CNAE_SCORE)}")
faltam_ind = sorted(set(CNAE_SCORE) - CNAES_IND)
if faltam_ind:
    print(f"[aviso] CNAEs prioritários fora da lista industrial (nunca entram): {faltam_ind}")

# se a lista de CNAEs mudou desde a última rodada, os checkpoints antigos não servem mais
marca = TMP / "cnaes_usados.txt"
assinatura = "\n".join(sorted(CNAES_IND))
antigos = list(TMP.glob("estab_*.csv"))
if antigos and (not marca.exists() or marca.read_text() != assinatura):
    for f in list(TMP.glob("estab_*.csv")) + list(TMP.glob("empresas_*.csv")):
        f.unlink()
    print("[info] lista de CNAEs mudou: reprocessando todos os arquivos (os checkpoints antigos foram descartados)")
marca.write_text(assinatura)

est_fontes = fontes("Estabelecimentos", ".ESTABELE")
emp_fontes = fontes("Empresas", ".EMPRECSV")
print(f"Estabelecimentos encontrados: {list(est_fontes)} | Empresas encontrados: {list(emp_fontes)}")
faltam_est = sorted(set(range(10)) - set(est_fontes))
faltam_emp = sorted(set(range(10)) - set(emp_fontes))
if faltam_est or faltam_emp:
    print(f"[aviso] faltam Estabelecimentos {faltam_est} e Empresas {faltam_emp}. "
          "Sigo com o que tem; rode de novo depois de baixar o resto.")
if not est_fontes or not emp_fontes:
    sys.exit("Nenhum arquivo Estabelecimentos/Empresas encontrado na pasta.")

# --------------------------------------------------------------- 1. estabelecimentos
t0 = etapa("[1] Estabelecimentos ativos com CNAE industrial")
novos = False
for n, origem in est_fontes.items():
    destino = TMP / f"estab_{n}.csv"
    if destino.exists():
        print(f"  Estabelecimentos{n}: já processado — pulando")
        continue
    t = time.time()
    novos = True
    leitor, zf = ler(origem, EST_COLS)
    partes, lidas = [], 0
    for ch in leitor:
        lidas += len(ch)
        ch.columns = [EST_COLS[c] for c in sorted(EST_COLS)]
        ch = ch[(ch["situacao"] == "02") & ch["cnae_principal"].isin(CNAES_IND)]
        partes.append(ch.drop(columns="situacao"))
        print(f"    {lidas:,} linhas lidas...", end="\r")
    if zf:
        zf.close()
    df = pd.concat(partes, ignore_index=True)
    df.to_csv(destino.with_suffix(".tmp"), index=False)
    destino.with_suffix(".tmp").replace(destino)          # só marca como pronto no fim
    print(f"  Estabelecimentos{n}: {lidas:,} lidos → {len(df):,} ativos industriais ({time.time() - t:.0f}s)")

estab = pd.concat([pd.read_csv(f, dtype=str) for f in sorted(TMP.glob("estab_*.csv"))], ignore_index=True)
estab = estab.drop_duplicates(["cnpj_basico", "cnpj_ordem", "cnpj_dv"])
alvo = set(estab["cnpj_basico"])
print(f"  Total: {len(estab):,} estabelecimentos | {len(alvo):,} empresas (raiz)")

# --------------------------------------------------------------- 2. empresas
etapa("[2] Empresas: razão social, natureza, capital e porte")
if novos:   # entraram estabelecimentos novos: o cruzamento com Empresas precisa ser refeito
    for f in TMP.glob("empresas_*.csv"):
        f.unlink()
for n, origem in emp_fontes.items():
    destino = TMP / f"empresas_{n}.csv"
    if destino.exists():
        print(f"  Empresas{n}: já processado — pulando")
        continue
    t = time.time()
    leitor, zf = ler(origem, EMP_COLS)
    partes, lidas = [], 0
    for ch in leitor:
        lidas += len(ch)
        ch.columns = [EMP_COLS[c] for c in sorted(EMP_COLS)]
        partes.append(ch[ch["cnpj_basico"].isin(alvo)])
        print(f"    {lidas:,} linhas lidas...", end="\r")
    if zf:
        zf.close()
    df = pd.concat(partes, ignore_index=True)
    df.to_csv(destino.with_suffix(".tmp"), index=False)
    destino.with_suffix(".tmp").replace(destino)
    print(f"  Empresas{n}: {lidas:,} lidas → {len(df):,} casadas ({time.time() - t:.0f}s)")

emp = pd.concat([pd.read_csv(f, dtype=str) for f in sorted(TMP.glob("empresas_*.csv"))], ignore_index=True)
emp = emp.drop_duplicates("cnpj_basico")
cobertura = len(alvo & set(emp["cnpj_basico"])) / max(len(alvo), 1)
print(f"  Cobertura de empresas: {cobertura:.1%}")
if cobertura < 0.95:
    print("  [aviso] cobertura baixa: faltam arquivos Empresas. As sem cadastro ficam de fora da base.")

base = estab.merge(emp, on="cnpj_basico", how="inner")

# --------------------------------------------------------------- 3. porte e prioritários
etapa("[3] Filtros do pipeline")
qual = base[base["porte"].isin(PORTE_SCORE)].copy()
print(f"  Porte EPP ou Demais: {len(qual):,}")
for arq in ("leads_qualificados.csv", "leads_scored.csv"):
    velho, backup = PASTA / arq, PASTA / arq.replace(".csv", "_lote0.csv")
    if velho.exists() and not backup.exists():
        shutil.copy2(velho, backup)
        print(f"  Backup: {arq} → {backup.name}")
qual[["cnpj_basico", "cnpj_ordem", "cnpj_dv", "nome_fantasia", "cnae_principal", "uf", "municipio",
      "razao_social", "porte"]].to_csv(PASTA / "leads_qualificados.csv", index=False)

ref = qual[qual["cnae_principal"].isin(CNAE_SCORE)].copy()
print(f"  CNAE prioritário: {len(ref):,} estabelecimentos | {ref['cnpj_basico'].nunique():,} empresas")

# nome do município (tabela da própria Receita)
mun_arq = next(iter(list(PASTA.glob("*.MUNICCSV")) + list(PASTA.glob("*/*.MUNICCSV"))), None)
if mun_arq is None:
    sys.exit("Tabela de municípios da Receita (*.MUNICCSV) não encontrada.")
mun = pd.read_csv(mun_arq, sep=";", header=None, dtype=str, encoding="latin-1", names=["municipio", "nome_municipio"])
ref = ref.merge(mun, on="municipio", how="left")

# --------------------------------------------------------------- 4. score v1
ref["score_cnae"] = ref["cnae_principal"].map(CNAE_SCORE)
ref["score_porte"] = ref["porte"].map(PORTE_SCORE)
ref["score_uf"] = ref["uf"].map(lambda u: 20 if u in UF_T1 else 12 if u in UF_T2 else 0 if u == "EX" else 5)
ref["score_bonus"] = ref["nome_fantasia"].fillna("").str.strip().ne("").map({True: 10, False: 5})
ref["account_fit_score"] = ref[["score_cnae", "score_porte", "score_uf", "score_bonus"]].sum(axis=1)
ref["account_grade"] = pd.cut(ref["account_fit_score"], [-1, 59, 79, 1000], labels=["C", "B", "A"]).astype(str)

cols = ["cnpj_basico", "cnpj_ordem", "cnpj_dv", "nome_fantasia", "cnae_principal", "uf", "municipio",
        "razao_social", "porte", "nome_municipio", "score_cnae", "score_porte", "score_uf", "score_bonus",
        "account_fit_score", "account_grade", "matriz_filial", "data_inicio", "cnae_secundaria"]
ref[cols].to_csv(PASTA / "leads_scored.csv", index=False)

# cadastro enxuto para o score_v3 (evita reler o EMPRECSV)
emp[emp["cnpj_basico"].isin(set(ref["cnpj_basico"]))][["cnpj_basico", "natureza_juridica", "capital_social"]] \
    .to_csv(PASTA / "empresas_cadastro.csv", index=False)

print("\n" + "=" * 64)
print(f"Estabelecimentos lidos (arquivos {list(est_fontes)}) → ativos industriais: {len(estab):,}")
print(f"  → porte EPP/Demais: {len(qual):,}  → CNAE prioritário: {len(ref):,} ({ref['cnpj_basico'].nunique():,} empresas)")
print(f"  Graus v1: {ref['account_grade'].value_counts().to_dict()}")
print("Salvo: leads_qualificados.csv, leads_scored.csv, empresas_cadastro.csv")
print(f"Tempo total: {(time.time() - t0) / 60:.1f} min")
print("Próximo passo: python score_v3.py")
python expandir_base.py
python score_v3.py
