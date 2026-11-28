"""
Lê o export de negociações do RD Station e monta o placar do piloto por vendedor.

Uso (na pasta do projeto):
    python analisar_rd.py                                  # lê todos os .csv/.xlsx da pasta rd/
    python analisar_rd.py --arquivo rd/export.csv
    python analisar_rd.py --planilha piloto_semana1.xlsx   # também preenche a aba Placar da planilha

Entradas: export do RD (rd/), piloto_lista.txt (carteira FIXA), config.py (colunas, etapas, regras do placar)
Saídas:
    placar_rd.csv      1 linha por vendedor: as colunas da aba Placar
    resultado_rd.csv   1 linha por conta do piloto: etapa, resultado, motivo de perda
                       (SEM nome, e-mail ou telefone: o export do RD tem dado pessoal e fica só em rd/, fora do Git)

Regras (todas no config.py, seção 6): só contam negociações com Origem = ORIGEM_PADRAO, das contas que estão na
lista fixa. Se a mesma conta tiver mais de uma negociação, vale a de etapa mais avançada.
"""
import argparse
import re
import sys
import unicodedata
from datetime import datetime
from pathlib import Path

import pandas as pd

from config import (RD_COLUNAS_EXPORT, RD_ETAPAS, RD_PLACAR, RD_STATUS, RD_ORDEM_PERDIDO, RD_RESULTADO,
                    RD_CONTATO_CONTA_COMO_DECISOR, ORIGEM_PADRAO)

PASTA = Path(__file__).parent
ap = argparse.ArgumentParser(description="Placar do piloto a partir do export do RD Station")
ap.add_argument("--arquivo", default="", help="export do RD (.csv ou .xlsx). Padrão: todos os arquivos de rd/")
ap.add_argument("--lista", default="piloto_lista.txt", help="carteira fixa (CNPJs raiz)")
ap.add_argument("--planilha", default="", help="se informado, preenche a aba Placar desta planilha")
ap.add_argument("--saida", default="", help="pasta das saídas (padrão: pasta do projeto)")
a = ap.parse_args()
SAIDA = Path(a.saida) if a.saida else PASTA


def chave(t):
    """minúsculo, sem acento, sem pontuação: 'E-mail do Contato' → 'e mail do contato'."""
    t = unicodedata.normalize("NFKD", str(t)).encode("ascii", "ignore").decode().lower()
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9]+", " ", t)).strip()


def ler(arq):
    if arq.suffix.lower() in (".xlsx", ".xls"):
        return pd.read_excel(arq, dtype=str)
    for enc in ("utf-8-sig", "latin-1"):
        try:
            return pd.read_csv(arq, dtype=str, sep=None, engine="python", encoding=enc)
        except UnicodeDecodeError:
            continue
    raise SystemExit(f"Não consegui ler {arq.name} (codificação desconhecida).")


# ------------------------------------------------------------- 1. arquivos do RD
if a.arquivo:
    arquivos = [Path(a.arquivo) if Path(a.arquivo).is_absolute() else PASTA / a.arquivo]
else:
    arquivos = sorted(p for p in (PASTA / "rd").glob("*") if p.suffix.lower() in (".csv", ".xlsx", ".xls"))
if not arquivos or not all(f.exists() for f in arquivos):
    raise SystemExit("Nenhum export do RD encontrado. Exporte as negociações do funil no RD Station e salve em rd/ "
                     "(a pasta fica fora do Git: o arquivo tem nome e e-mail de contatos).")

partes = []
for f in arquivos:
    t = ler(f)
    normal = {chave(c): c for c in t.columns}
    mapa = {}
    for campo, nomes in RD_COLUNAS_EXPORT.items():
        achada = next((normal[chave(n)] for n in nomes if chave(n) in normal and normal[chave(n)] not in mapa), None)
        if achada:
            mapa[achada] = campo      # cada coluna do export serve a um campo só (o primeiro da lista do config)
    t = t.rename(columns=mapa)[list(mapa.values())]
    t["arquivo"] = f.name
    t["_tem_origem"] = "origem" in t
    partes.append(t)
    faltam = [c for c in ("cnpj", "etapa", "responsavel") if c not in t]
    print(f"[ok] {f.name}: {len(t)} negociações | colunas reconhecidas: {', '.join(sorted(mapa.values()))}")
    if faltam:
        print(f"  [aviso] colunas não encontradas: {faltam}. Inclua o nome usado pelo RD em config.RD_COLUNAS_EXPORT.")
rd = pd.concat(partes, ignore_index=True)
for c in RD_COLUNAS_EXPORT:
    if c not in rd:
        rd[c] = ""
rd = rd.fillna("")
if (rd["cnpj"] == "").all():
    raise SystemExit("O export não tem a coluna CNPJ preenchida: sem ela não dá para atribuir as contas. "
                     "Peça à diretora para incluir o campo CNPJ no export.")

# ------------------------------------------------------------- 2. filtros: origem + lista fixa
# Origem só é checada nos arquivos que têm a coluna; arquivo sem a coluna gera aviso e entra
sem_col = ~rd["_tem_origem"].astype(bool)
if sem_col.any():
    print(f"  [aviso] {', '.join(sorted(set(rd.loc[sem_col, 'arquivo'])))}: sem coluna Origem, "
          f"não deu para confirmar Origem = '{ORIGEM_PADRAO}'")
fora = ~sem_col & (rd["origem"].str.strip() != ORIGEM_PADRAO)
if fora.any():
    print(f"  Negociações de outra origem ignoradas: {int(fora.sum())} "
          f"(valores: {', '.join(sorted(set(rd.loc[fora, 'origem'].str.strip()) - {''})) or 'vazio'})")
rd = rd[~fora]


def raiz_cnpj(v):
    """CNPJ completo (14 dígitos), só a raiz (até 8) ou número vindo do Excel ('12345678000190.0') → raiz de 8 dígitos."""
    v = re.sub(r"\.0$", "", str(v).strip())
    d = re.sub(r"\D", "", v)
    if not d:
        return ""
    return d.zfill(8) if len(d) <= 8 else d.zfill(14)[:8]


arq_lista = Path(a.lista) if Path(a.lista).is_absolute() else PASTA / a.lista
ids = [re.sub(r"\D", "", l.split("#")[0]).zfill(8) for l in arq_lista.read_text(encoding="utf-8").splitlines()
       if re.sub(r"\D", "", l.split("#")[0])]
rd["cnpj_basico"] = rd["cnpj"].map(raiz_cnpj)
sem_cnpj = rd["cnpj_basico"] == ""
fora_lista = ~rd["cnpj_basico"].isin(ids) & ~sem_cnpj
if sem_cnpj.any():
    print(f"  [aviso] {int(sem_cnpj.sum())} negociações sem CNPJ (não entram no placar)")
if fora_lista.any():
    print(f"  Negociações de contas fora da carteira fixa ignoradas: {int(fora_lista.sum())}")
rd = rd[~sem_cnpj & ~fora_lista].copy()
if rd.empty:
    raise SystemExit("Nenhuma negociação da carteira fixa sobrou depois dos filtros (Origem e CNPJ). Confira se o export "
                     f"é posterior à importação, se a Origem está como '{ORIGEM_PADRAO}' e se a coluna CNPJ está preenchida.")

# ------------------------------------------------------------- 3. etapa normalizada e 1 linha por conta
por_chave = {chave(e): e for e in RD_ETAPAS}
rd["etapa_n"] = rd["etapa"].map(lambda e: por_chave.get(chave(e), ""))
desconhecidas = sorted(set(rd.loc[rd["etapa_n"] == "", "etapa"]) - {""})
if desconhecidas:
    print(f"  [aviso] etapas que não estão em config.RD_ETAPAS (contadas como 'Entregue'): {desconhecidas}")
rd.loc[rd["etapa_n"] == "", "etapa_n"] = "Entregue"
# status do RD CRM (Vendida/Perdida), quando existe, manda sobre a etapa do funil
st = rd["status"].map(lambda s: RD_STATUS.get(chave(s), ""))
if (st != "").any():
    print(f"  Status Vendida/Perdida aplicado em {int((st != '').sum())} negociações")
rd.loc[st != "", "etapa_n"] = st[st != ""]
ordem = {e: i for i, e in enumerate(RD_ETAPAS)}
ordem["Perdido"] = RD_ORDEM_PERDIDO
rd["_ordem"] = rd["etapa_n"].map(ordem)
rd["tem_contato"] = (rd["contato"].str.strip() != "") | (rd["email"].str.contains("@", na=False))
contas = (rd.sort_values("_ordem", kind="stable").groupby("cnpj_basico", as_index=False).last())
contas["tem_contato"] = contas["cnpj_basico"].map(rd.groupby("cnpj_basico")["tem_contato"].any())

faltando = sorted(set(ids) - set(contas["cnpj_basico"]))
print(f"\nContas da carteira no RD: {len(contas)} de {len(ids)}"
      + (f" | ainda não importadas: {len(faltando)}" if faltando else ""))

# ------------------------------------------------------------- 4. placar por vendedor
contas["vendedor"] = contas["responsavel"].str.strip().replace("", "(sem responsável)")
linhas = []
for vend, g in contas.groupby("vendedor"):
    lin = {"Vendedor": vend, "Contas": len(g)}
    for col, etapas in RD_PLACAR.items():
        ok = g["etapa_n"].isin(etapas)
        if col == "Contato c/ decisor" and RD_CONTATO_CONTA_COMO_DECISOR:
            ok = ok | (g["tem_contato"] & (g["etapa_n"] != "Perdido"))
        lin[col] = int(ok.sum())
    lin["% tentativa"] = round(lin["Com tentativa"] / lin["Contas"], 2)
    lin["% contato"] = round(lin["Contato c/ decisor"] / lin["Contas"], 2)
    mot = g.loc[g["etapa_n"] == "Perdido", "motivo_perda"].str.strip()
    mot = mot[mot != ""]
    lin["Principal objeção"] = f"{mot.mode().iat[0]} ({(mot == mot.mode().iat[0]).sum()})" if len(mot) else ""
    linhas.append(lin)
placar = pd.DataFrame(linhas)
tot = {"Vendedor": "Total", **{c: int(placar[c].sum()) for c in ["Contas", *RD_PLACAR]}}
tot["% tentativa"] = round(tot["Com tentativa"] / max(tot["Contas"], 1), 2)
tot["% contato"] = round(tot["Contato c/ decisor"] / max(tot["Contas"], 1), 2)
tot["Principal objeção"] = ""
placar = pd.concat([placar, pd.DataFrame([tot])], ignore_index=True)

contas["resultado"] = contas["etapa_n"].map(RD_RESULTADO).fillna("em andamento")
perdidas_sem_motivo = int(((contas["etapa_n"] == "Perdido") & (contas["motivo_perda"].str.strip() == "")).sum())

SAIDA.mkdir(parents=True, exist_ok=True)
placar.to_csv(SAIDA / "placar_rd.csv", index=False, sep=";", encoding="utf-8-sig")
contas[["cnpj_basico", "empresa", "vendedor", "etapa_n", "resultado", "motivo_perda", "tem_contato", "arquivo"]] \
    .rename(columns={"etapa_n": "etapa"}).to_csv(SAIDA / "resultado_rd.csv", index=False, sep=";", encoding="utf-8-sig")

print("\n" + placar.to_string(index=False))
if perdidas_sem_motivo:
    print(f"\n[atenção] {perdidas_sem_motivo} contas perdidas sem motivo: o descarte sem motivo não ensina nada à base.")
print(f"\nSalvo: placar_rd.csv, resultado_rd.csv ({datetime.now():%d/%m/%Y %H:%M})")

# ------------------------------------------------------------- 5. aba Placar da planilha (opcional)
if a.planilha:
    from openpyxl import load_workbook
    arq_p = Path(a.planilha) if Path(a.planilha).is_absolute() else PASTA / a.planilha
    wb = load_workbook(arq_p)
    ws = wb["Placar"]
    cab = [c.value for c in ws[1]]
    idx = {nome: i + 1 for i, nome in enumerate(cab)}
    por_vend = placar.set_index("Vendedor")
    preenchidos = []
    for r in range(2, ws.max_row + 1):
        nome = ws.cell(r, 1).value
        if nome in por_vend.index and nome != "Total":
            for col in [*RD_PLACAR, "Principal objeção"]:
                if col in idx:
                    ws.cell(r, idx[col]).value = por_vend.loc[nome, col]
            preenchidos.append(nome)
    sem_linha = sorted(set(por_vend.index) - set(preenchidos) - {"Total"})
    try:
        wb.save(arq_p)
    except PermissionError:
        raise SystemExit(f"{arq_p.name} está aberto (provavelmente no Excel). Feche o arquivo e rode de novo; "
                         "placar_rd.csv já foi salvo.")
    print(f"Aba Placar de {arq_p.name} preenchida para: {', '.join(preenchidos) or 'ninguém'}")
    if sem_linha:
        print(f"  [aviso] responsáveis do RD sem linha na planilha (nome diferente?): {sem_linha}")
