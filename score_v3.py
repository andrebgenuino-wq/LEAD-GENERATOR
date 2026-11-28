"""
Lead-generator — Account Fit Score v3
=====================================
Entrada (tudo na pasta Lead-generator, ou MDIC na subpasta mdic/):
  leads_scored.csv              base v1 (1.817 estabelecimentos)
  *EMPRECSV                     arquivo(s) Empresas da Receita → natureza jurídica + capital social
  empresas_alvo.csv             (opcional) para contar concorrentes do mesmo CNAE no município
  MDIC por município + SH4      EXP_2025_MUN.csv / IMP_2025_MUN.csv (nomes podem variar)
  UF_MUN.csv                    tabela de municípios do Comex Stat
  PAIS.csv                      (opcional) nomes dos países
  revisao_top30.xlsx            (opcional) sua revisão manual → backtest do v3

Saídas:
  base_v3.csv / base_v3.xlsx    uma linha por EMPRESA, com score_v3 e grade_v3
  base_v3_filtrados.csv         o que saiu da base, com motivo (nada é apagado)

O que muda em relação ao v1:
  1. Natureza jurídica: só entidades empresariais (códigos 2xxx)
  2. Recuperação judicial / falência / liquidação → filtrados
  3. Peso do CNAE de cosméticos (2063) reduzido
  4. Porte pelo capital social (o "Demais" da Receita não separa médio de grande)
  5. Bandeira "potencial comex" via MDIC (município × SH4) — é INFERÊNCIA, não prova
  6. Deduplicação pela raiz do CNPJ (Braskem deixa de ocupar 5 vagas)
  7. Graus por percentil, sem partir empates ao meio

Uso: python score_v3.py
"""
import re
import sys
import unicodedata
from pathlib import Path

import numpy as np
import pandas as pd

PASTA = Path(__file__).parent

# Parâmetros e tabelas vêm do config.py (arquivo único para todos os scripts)
from config import (PESO_COSMETICOS, CAPITAL_FAIXAS, PONTOS_COMEX, CORTE_A, CORTE_B, CAPITAL_MINIMO,
                    CAPITAL_MINIMO_CLASSE, NATUREZA_ISENTA, FOOD_SERVICE, TERMOS_RISCO, CNAE_SH4,
                    HOLDING_FORTE, HOLDING_FRACA, PALAVRAS_OPERACIONAIS,
                    PAISES_BANDEIRA, LIMITE_FOB_CAPITAL,
                    SEGMENTO, TON_POR_CONTEINER, TON_POR_CONTEINER_PADRAO, APELIDOS_MUN,
                    REPARTICAO_FOB, CAPITAL_PROXY_PORTE)


def norm(s):
    """MAIÚSCULO, sem acento, só letras/números/espaço."""
    if pd.isna(s):
        return ""
    s = unicodedata.normalize("NFKD", str(s)).encode("ascii", "ignore").decode()
    return re.sub(r"\s+", " ", re.sub(r"[^A-Z0-9 ]", " ", s.upper())).strip()


def achar(colunas, *chaves, excluir=()):
    for c in colunas:
        n = str(c).upper()
        if any(k in n for k in chaves) and not any(e in n for e in excluir):
            return c
    return None


def cabecalho(caminho):
    for enc in ("latin-1", "utf-8"):
        try:
            return list(pd.read_csv(caminho, sep=";", nrows=0, encoding=enc).columns), enc
        except Exception:
            continue
    return [], None


etapas = []
def etapa(nome, n):
    etapas.append((nome, n))
    print(f"  {nome}: {n:,}")


print("=" * 64 + "\nSCORE v3.1\n" + "=" * 64)

# ---------------------------------------------------------------- 1. base
base = pd.read_csv(PASTA / "leads_scored.csv", dtype=str, sep=None, engine="python")
base.columns = [c.replace("\ufeff", "").replace("ï»¿", "") for c in base.columns]
base["cnpj_basico"] = base["cnpj_basico"].str.zfill(8)
base["cnpj_ordem"] = base["cnpj_ordem"].str.zfill(4)
base["cnpj_dv"] = base["cnpj_dv"].str.zfill(2)
base["cnae_principal"] = base["cnae_principal"].str.zfill(7)
base["classe_cnae"] = base["cnae_principal"].str[:4]
for c in ("score_cnae", "score_porte", "score_uf", "score_bonus", "account_fit_score"):
    base[c] = pd.to_numeric(base[c], errors="coerce").fillna(0)
print("\n[1] Base")
etapa("Estabelecimentos (v1)", len(base))
etapa("Empresas únicas (raiz CNPJ)", base["cnpj_basico"].nunique())

# ------------------------------------------------- 2. Empresas: natureza + capital
print("\n[2] Natureza jurídica e capital social (arquivo Empresas da Receita)")
arqs_emp = sorted(PASTA.glob("*EMPRECSV"))
alvo = set(base["cnpj_basico"])
partes = []
cad = PASTA / "empresas_cadastro.csv"     # gerado pelo expandir_base.py (todos os arquivos Empresas)
if cad.exists():
    t = pd.read_csv(cad, dtype=str)
    t["cnpj_basico"] = t["cnpj_basico"].str.zfill(8)
    partes.append(t[t["cnpj_basico"].isin(alvo)][["cnpj_basico", "natureza_juridica", "capital_social"]])
    print(f"  lendo {cad.name} (cadastro da expansão)")
    arqs_emp = []
for arq in arqs_emp:
    print(f"  lendo {arq.name} (pode levar alguns minutos)...")
    for ch in pd.read_csv(arq, sep=";", header=None, dtype=str, encoding="latin-1",
                          usecols=[0, 2, 4], chunksize=2_000_000):
        ch.columns = ["cnpj_basico", "natureza_juridica", "capital_social"]
        partes.append(ch[ch["cnpj_basico"].isin(alvo)])
if partes:
    emp = pd.concat(partes).drop_duplicates("cnpj_basico")
    emp["capital_social"] = pd.to_numeric(emp["capital_social"].str.replace(",", ".", regex=False),
                                          errors="coerce")
    base = base.merge(emp, on="cnpj_basico", how="left")
else:
    print("  [aviso] nenhum arquivo *EMPRECSV encontrado — sem natureza jurídica e capital")
    base["natureza_juridica"] = pd.NA
    base["capital_social"] = np.nan
cobertura = base["capital_social"].notna().mean()
print(f"  Cobertura de capital social: {cobertura:.1%}")
if cobertura < 0.8:
    print("  [aviso] cobertura baixa: a Receita divide Empresas em 10 arquivos (Empresas0 a 9).\n"
          "          Baixe os que faltam para cobrir a base toda. Sem capital, usa o porte do v1.")

# ---------------------------------------------------------------- 3. filtros
print("\n[3] Filtros")
motivo = pd.Series("", index=base.index)
nat = base["natureza_juridica"].fillna("")
m_nat = (nat != "") & ~nat.str.startswith("2")
motivo[m_nat] = "Natureza jurídica não empresarial (código " + nat[m_nat] + ")"
rs = base["razao_social"].map(norm)
m_risco = rs.str.contains("|".join(TERMOS_RISCO)) & (motivo == "")
motivo[m_risco] = "Recuperação judicial / falência / liquidação"
nome_cf = (base["razao_social"].fillna("") + " " + base["nome_fantasia"].fillna("")).map(norm)
m_food = (base["classe_cnae"] == "1096") & nome_cf.str.contains(FOOD_SERVICE) & (motivo == "")
motivo[m_food] = "Food service (lanchonete, restaurante, salgados) registrado como indústria"
print(f"  Food service no CNAE 1096: {m_food.sum()}")
m_ex = (base["uf"].fillna("").str.upper() == "EX") & (motivo == "")
motivo[m_ex] = "Sede no exterior (sem operação local identificada)"
print(f"  Sede no exterior: {m_ex.sum()}")
rs_n = base["razao_social"].map(norm)
# nome fantasia em QUALQUER unidade da empresa conta (Josapar tem filial sem fantasia)
sem_fantasia = ~base["nome_fantasia"].fillna("").str.strip().ne("").groupby(base["cnpj_basico"]).transform("any")
m_hold = (rs_n.str.contains(HOLDING_FORTE)
          | (rs_n.str.contains(HOLDING_FRACA) & ~rs_n.str.contains(PALAVRAS_OPERACIONAIS) & sem_fantasia)) & (motivo == "")
motivo[m_hold] = "Holding / participações (não opera a atividade)"
print(f"  Holdings: {m_hold.sum()}")
filtrados = base[motivo != ""].assign(motivo=motivo[motivo != ""])
base = base[motivo == ""].copy()
print(f"  Natureza não empresarial: {m_nat.sum()} | Recuperação/falência: {m_risco.sum()}")
etapa("Estabelecimentos após filtros", len(base))

# porte mínimo (calculado antes do MDIC, usado no sinal comex e no grau)
_unid = base.groupby("cnpj_basico")["cnpj_ordem"].transform("size")
_min = base["classe_cnae"].map(CAPITAL_MINIMO_CLASSE).fillna(CAPITAL_MINIMO)
base["_pequeno"] = ((base["capital_social"].fillna(0) < _min)
                    & ~base["natureza_juridica"].fillna("").isin(NATUREZA_ISENTA) & (_unid == 1))
print(f"  Porte abaixo do mínimo (vão para Grau C): {base['_pequeno'].sum()}")

# ---------------------------------------------------------------- 4. MDIC
print("\n[4] Bandeira comex (MDIC município × SH4) — INFERÊNCIA")
URL_UF_MUN = "https://balanca.mdic.gov.br/balanca/bd/tabelas/UF_MUN.csv"
URL_PAIS = "https://balanca.mdic.gov.br/balanca/bd/tabelas/PAIS.csv"
UF_COD = {"RO": "11", "AC": "12", "AM": "13", "RR": "14", "PA": "15", "AP": "16", "TO": "17",
          "MA": "21", "PI": "22", "CE": "23", "RN": "24", "PB": "25", "PE": "26", "AL": "27",
          "SE": "28", "BA": "29", "MG": "31", "ES": "32", "RJ": "33", "SP": "35", "PR": "41",
          "SC": "42", "RS": "43", "MS": "50", "MT": "51", "GO": "52", "DF": "53"}
COD_UF = {v: k for k, v in UF_COD.items()}

candidatos = list(PASTA.glob("*.csv")) + list((PASTA / "mdic").glob("**/*.csv"))
dados, uf_mun, pais_tab, errados = [], None, None, []
for f in candidatos:
    cols, enc = cabecalho(f)
    up = [c.upper() for c in cols]
    tem = lambda *k: any(any(x in c for x in k) for c in up)
    if tem("VL_FOB") and tem("CO_MUN") and tem("SH4"):
        fluxo = "EXP" if "EXP" in f.name.upper() else "IMP" if "IMP" in f.name.upper() else None
        if fluxo:
            dados.append((f, fluxo, cols, enc))
    elif tem("VL_FOB") and tem("CO_NCM"):
        errados.append(f.name)
    elif tem("NO_MUN") and tem("SG_UF") and tem("CO_MUN"):
        uf_mun = (f, cols, enc)
    elif tem("CO_PAIS") and tem("NO_PAIS"):
        pais_tab = (f, cols, enc)


def mun_de_uf_mun(f, enc):
    t = pd.read_csv(f, sep=";", dtype=str, encoding=enc)
    c_cod = achar(t.columns, "CO_MUN")
    c_nome = achar(t.columns, "NO_MUN", excluir=("MIN",)) or achar(t.columns, "NO_MUN")
    c_uf = achar(t.columns, "SG_UF")
    return dict(zip(t[c_cod].str.strip(), t[c_nome].map(norm) + "|" + t[c_uf].str.upper().str.strip()))


def mun_de_ibge(mdic_raw):
    """Tabela DTB do IBGE + correção do prefixo de UF (MDIC usa prefixos próprios em alguns estados)."""
    arqs = sorted(PASTA.glob("RELATORIO_DTB_BRASIL_MUNICIPIO*"), key=lambda a: a.suffix != ".xlsx")
    for arq in arqs:
        try:
            bruto = pd.read_excel(arq, header=None, dtype=str)
        except Exception as e:
            print(f"  [aviso] não consegui ler {arq.name} ({type(e).__name__}). "
                  "Se for .xls, rode: pip install xlrd   | se for .ods: pip install odfpy")
            continue
        linha = next((i for i in range(min(20, len(bruto)))
                      if bruto.iloc[i].astype(str).str.upper().str.contains("NOME_MUNIC").any()), None)
        if linha is None:
            continue
        t = bruto.iloc[linha + 1:].copy()
        t.columns = bruto.iloc[linha].astype(str).str.strip()
        c_cod = achar(t.columns, "COMPLETO")
        c_nome = achar(t.columns, "NOME_MUNIC")
        if not c_cod or not c_nome:
            continue
        t = t[t[c_cod].fillna("").str.len() == 7]
        ibge = dict(zip(t[c_cod], t[c_nome].map(norm) + "|" + t[c_cod].str[:2].map(COD_UF)))
        # prefixo que o MDIC usa para cada UF, aprendido dos próprios dados
        pref = (mdic_raw.assign(p=mdic_raw["co_mun"].str[:2])
                .groupby("sg_uf")["p"].agg(lambda x: x.mode().iat[0]).to_dict())
        mapa = {}
        for cod, uf in mdic_raw[["co_mun", "sg_uf"]].drop_duplicates().itertuples(index=False):
            if uf in UF_COD and len(cod) == 7:
                mapa[cod] = ibge.get(UF_COD[uf] + cod[2:])
        dif = {uf: p for uf, p in pref.items() if uf in UF_COD and UF_COD[uf] != p}
        print(f"  Municípios via IBGE ({arq.name}); prefixos MDIC diferentes do IBGE: {dif or 'nenhum'}")
        return {k: v for k, v in mapa.items() if v}, set(ibge.values())
    return None, set()


base["comex_sinal"] = "Sem dados MDIC"
for c in ("fob_exp_mun_usd", "fob_imp_mun_usd", "fob_por_empresa_usd"):
    base[c] = 0.0
base["empresas_mesmo_cnae_mun"] = 1
base["paises_top3_exp"] = ""
base["kg_por_empresa"] = 0.0
base["conteineres_ano_est"] = 0.0
base["volume_sinal"] = ""
base["participacao_mun"] = np.nan

if errados:
    print(f"  [info] arquivos por NCM ignorados: {errados}")
if not dados:
    print("  [aviso] arquivos por MUNICÍPIO não encontrados (precisam ter CO_MUN e SH4).\n"
          "  → seguindo SEM a bandeira comex.")
else:
    mapa = pd.DataFrame([(k, s) for k, lst in CNAE_SH4.items() for s in lst],
                        columns=["classe_cnae", "sh4"])
    sh4_alvo = set(mapa["sh4"])
    blocos = []
    for f, fluxo, cols, enc in dados:
        nomes = [achar(cols, "CO_MUN"), achar(cols, "SG_UF"), achar(cols, "SH4"),
                 achar(cols, "VL_FOB"), achar(cols, "CO_PAIS"), achar(cols, "KG_LIQUIDO")]
        d = pd.read_csv(f, sep=";", dtype=str, encoding=enc, usecols=nomes)[nomes]
        d.columns = ["co_mun", "sg_uf", "sh4", "fob", "co_pais", "kg"]
        d["kg"] = pd.to_numeric(d["kg"], errors="coerce").fillna(0)
        d["co_mun"] = d["co_mun"].str.strip()
        d["sg_uf"] = d["sg_uf"].str.strip().str.upper()
        d["sh4"] = d["sh4"].str.zfill(4)
        d = d[d["sh4"].isin(sh4_alvo)]
        d["fob"] = pd.to_numeric(d["fob"], errors="coerce").fillna(0)
        d["fluxo"] = fluxo
        blocos.append(d)
        print(f"  [ok] {f.name} ({fluxo})")
    mdic = pd.concat(blocos, ignore_index=True)
    mdic["co_pais"] = mdic["co_pais"].str.strip().str.zfill(3)
    bandeira = (mdic["fluxo"] == "EXP") & mdic["co_pais"].isin(PAISES_BANDEIRA)
    print(f"  Exportação para bandeira de navio descartada: US$ {mdic.loc[bandeira, 'fob'].sum() / 1e6:,.1f} mi "
          f"({', '.join(PAISES_BANDEIRA.values())})")
    mdic = mdic[~bandeira]
    # mercado nacional por SH4 × país (exportação) — base da aba Destinos do Excel
    destinos_nac = (mdic[mdic["fluxo"] == "EXP"].groupby(["sh4", "co_pais"], as_index=False)[["fob", "kg"]].sum()
                    .merge(mapa, on="sh4"))

    # tabela de municípios: 1) UF_MUN na pasta  2) download do MDIC  3) tabela do IBGE
    cod2chave, todas = None, set()
    if uf_mun:
        cod2chave = mun_de_uf_mun(uf_mun[0], uf_mun[2])
        todas = set(cod2chave.values())
        print(f"  Municípios via {uf_mun[0].name}")
    else:
        try:
            import requests
            print("  UF_MUN não está na pasta — tentando baixar do MDIC...")
            r = requests.get(URL_UF_MUN, timeout=60)
            r.raise_for_status()
            (PASTA / "UF_MUN.csv").write_bytes(r.content)
            cod2chave = mun_de_uf_mun(PASTA / "UF_MUN.csv", "latin-1")
            todas = set(cod2chave.values())
            print("  [ok] UF_MUN.csv baixado e salvo na pasta")
        except Exception as e:
            print(f"  download falhou ({type(e).__name__}) — usando a tabela do IBGE")
            cod2chave, todas = mun_de_ibge(mdic)

    if not cod2chave:
        print("  [aviso] não consegui montar a tabela de municípios → seguindo SEM a bandeira comex.")
    else:
        base["chave_mun"] = (base["nome_municipio"].map(norm) + "|" + base["uf"].str.upper().str.strip()).replace(APELIDOS_MUN)
        # grafias diferentes entre Receita e IBGE/MDIC (MOJI x MOGI, D OESTE x DOESTE...):
        # para quem não casou, procura o nome mais parecido dentro da MESMA UF
        import difflib
        validas = todas  # TODOS os municípios, não só os que comercializaram
        por_uf = {}
        for k in validas:
            nome, uf = k.rsplit("|", 1)
            por_uf.setdefault(uf, {})[nome.replace(" ", "")] = k
        ajustes, sem_par = {}, []
        for k in set(base["chave_mun"]) - validas:
            nome, uf = k.rsplit("|", 1)
            cands = por_uf.get(uf, {})
            achado = difflib.get_close_matches(nome.replace(" ", ""), list(cands), n=1, cutoff=0.92)
            if achado:
                ajustes[k] = cands[achado[0]]
            else:
                sem_par.append(k)
        base["chave_mun"] = base["chave_mun"].replace(ajustes)
        print(f"  Grafias corrigidas por similaridade: {len(ajustes)} municípios"
              + (f" (ex.: {', '.join(f'{a.split(chr(124))[0]} → {b.split(chr(124))[0]}' for a, b in list(ajustes.items())[:3])})" if ajustes else ""))
        if sem_par:
            print(f"  Ainda sem par ({len(sem_par)}): {', '.join(sorted(sem_par)[:10])}"
                  + (" ..." if len(sem_par) > 10 else ""))
        mdic["chave_mun"] = mdic["co_mun"].map(cod2chave)
        casou = base["chave_mun"].isin(todas).mean()
        print(f"  Municípios da base encontrados na tabela: {casou:.1%}")
        mdic = mdic[mdic["chave_mun"].isin(set(base["chave_mun"]))]

        ligacao = base[["chave_mun", "classe_cnae"]].reset_index().merge(mapa, on="classe_cnae")
        agg = mdic.groupby(["chave_mun", "sh4", "fluxo"], as_index=False)[["fob", "kg"]].sum()
        base["kg_mun"] = (ligacao.merge(agg, on=["chave_mun", "sh4"]).groupby("index")["kg"].sum()
                          .reindex(base.index).fillna(0))
        fob = (ligacao.merge(agg, on=["chave_mun", "sh4"])
               .groupby(["index", "fluxo"])["fob"].sum().unstack(fill_value=0))
        base["fob_exp_mun_usd"] = fob.get("EXP", pd.Series(dtype=float)).reindex(base.index).fillna(0)
        base["fob_imp_mun_usd"] = fob.get("IMP", pd.Series(dtype=float)).reindex(base.index).fillna(0)

        nomes_pais = {}
        if not pais_tab:
            try:
                import requests
                r = requests.get(URL_PAIS, timeout=60)
                r.raise_for_status()
                (PASTA / "PAIS.csv").write_bytes(r.content)
                pais_tab = (PASTA / "PAIS.csv", None, "latin-1")
                print("  [ok] PAIS.csv baixado e salvo na pasta")
            except Exception as e:
                print(f"  download da tabela de países falhou ({type(e).__name__})")
        if pais_tab:
            f, cols, enc = pais_tab
            p = pd.read_csv(f, sep=";", dtype=str, encoding=enc)
            nomes_pais = dict(zip(p[achar(p.columns, "CO_PAIS")].str.strip(),
                                  p[achar(p.columns, "NO_PAIS")]))
        exp = mdic[mdic["fluxo"] == "EXP"].groupby(["chave_mun", "sh4", "co_pais"], as_index=False)["fob"].sum()
        top = (ligacao.merge(exp, on=["chave_mun", "sh4"])
               .groupby(["index", "co_pais"])["fob"].sum().reset_index()
               .sort_values("fob", ascending=False).groupby("index").head(3))
        top["nome"] = top["co_pais"].str.strip().map(nomes_pais).fillna(top["co_pais"])
        base["paises_top3_exp"] = top.groupby("index")["nome"].agg(", ".join).reindex(base.index).fillna("")
        destinos_nac["pais"] = destinos_nac["co_pais"].map(nomes_pais).fillna("código " + destinos_nac["co_pais"])
        destinos_nac.to_csv(PASTA / "destinos_mdic.csv", index=False, sep=";", encoding="utf-8-sig")
        if not nomes_pais:
            print("  [aviso] tabela de países (PAIS) não encontrada — destinos aparecem como código.\n"
                  "          Baixe a tabela de países no site do MDIC (Ctrl+F: NO_PAIS) e salve como PAIS.csv.")
        print("  Destinos por setor salvos em destinos_mdic.csv")

        den = None
        for nome_arq in ("leads_qualificados.csv", "empresas_alvo.csv"):
            f_den = PASTA / nome_arq
            if not f_den.exists():
                continue
            t = pd.read_csv(f_den, sep=None, engine="python", dtype=str)
            if not {"cnpj_basico", "cnae_principal", "municipio"} <= set(t.columns):
                continue
            ok = t["municipio"].fillna("").str.fullmatch(r"\d{1,5}").mean()
            if ok < 0.9:   # coluna municipio corrompida (ex.: empresas_alvo.csv traz CNAEs secundários)
                print(f"  [aviso] {nome_arq}: coluna municipio inválida ({ok:.0%} ok) — ignorado")
                continue
            den = t[["cnpj_basico", "cnae_principal", "municipio"] + (["porte"] if "porte" in t else [])].copy()
            den["cnpj_basico"] = den["cnpj_basico"].str.zfill(8)
            print(f"  Concorrência contada em {nome_arq}")
            break
        if den is None:
            den = base[["cnpj_basico", "cnae_principal", "municipio"]]
            print("  Concorrência contada na própria base")
        den = den.assign(classe_cnae=den["cnae_principal"].str.zfill(7).str[:4])
        n = den.groupby(["municipio", "classe_cnae"])["cnpj_basico"].nunique().rename("n")
        base["empresas_mesmo_cnae_mun"] = (base.join(n, on=["municipio", "classe_cnae"])["n"]
                                           .fillna(1).clip(lower=1).astype(int))
        # participação da empresa no município: por igual ou proporcional ao capital social
        cap_base = pd.to_numeric(base["capital_social"], errors="coerce")
        if REPARTICAO_FOB == "capital":
            cap_emp = cap_base.groupby(base["cnpj_basico"].str.zfill(8)).max()
            d2 = den.drop_duplicates(["cnpj_basico", "municipio", "classe_cnae"]).copy()
            proxy = (d2["porte"].map(CAPITAL_PROXY_PORTE) if "porte" in d2 else pd.Series(np.nan, index=d2.index))
            d2["cap"] = d2["cnpj_basico"].str.zfill(8).map(cap_emp).fillna(proxy).fillna(CAPITAL_PROXY_PORTE["03"])
            soma = d2.groupby(["municipio", "classe_cnae"])["cap"].sum().rename("soma_cap")
            meu = cap_base.fillna(CAPITAL_PROXY_PORTE["03"]).clip(lower=1)
            tot = base.join(soma, on=["municipio", "classe_cnae"])["soma_cap"].fillna(0)
            base["participacao_mun"] = meu / np.maximum(tot, meu)
        else:
            base["participacao_mun"] = 1 / base["empresas_mesmo_cnae_mun"]
        base["fob_por_empresa_usd"] = (base["fob_exp_mun_usd"] + base["fob_imp_mun_usd"]) * base["participacao_mun"]
        print(f"  Rateio do FOB entre concorrentes: {REPARTICAO_FOB}")

        tem_map = base["classe_cnae"].isin(CNAE_SH4.keys())
        tem_mun = base["chave_mun"].isin(todas)
        positivo = (base["fob_por_empresa_usd"] > 0) & ~base["_pequeno"]
        q1, q2 = base.loc[positivo, "fob_por_empresa_usd"].quantile([1 / 3, 2 / 3]) if positivo.any() else (0, 0)
        base["comex_sinal"] = np.select(
            [~tem_map, ~tem_mun, base["_pequeno"], ~positivo,
             base["fob_por_empresa_usd"] >= q2, base["fob_por_empresa_usd"] >= q1],
            ["Sem mapeamento CNAE", "Município não encontrado", "Porte pequeno", "Sem sinal", "Alta", "Média"],
            default="Baixa")
        # efeito trading/porto: única do CNAE na cidade e FOB muito acima do porte → o FOB não é dela: vira Baixa
        cap = pd.to_numeric(base["capital_social"], errors="coerce").fillna(0)
        base["_suspeito"] = ((base["empresas_mesmo_cnae_mun"] == 1) & (cap > 0)
                             & (base["fob_por_empresa_usd"] > LIMITE_FOB_CAPITAL * cap)
                             & base["comex_sinal"].isin(["Alta", "Média"]))
        base.loc[base["_suspeito"], "comex_sinal"] = "Baixa"
        # volume estimado: kg do município no SH4 ÷ concorrentes ÷ toneladas por contêiner do segmento
        ton_cont = base["classe_cnae"].map(SEGMENTO).map(TON_POR_CONTEINER).fillna(TON_POR_CONTEINER_PADRAO)
        base["kg_por_empresa"] = base["kg_mun"] * base["participacao_mun"]
        base["conteineres_ano_est"] = (base["kg_por_empresa"] / 1000 / ton_cont).round(0)
        pos_v = (base["conteineres_ano_est"] > 0) & ~base["_pequeno"] & ~base["_suspeito"] & tem_map & tem_mun
        v1, v2 = base.loc[pos_v, "conteineres_ano_est"].quantile([1 / 3, 2 / 3]) if pos_v.any() else (0, 0)
        base["volume_sinal"] = np.select(
            [~pos_v, base["conteineres_ano_est"] >= v2, base["conteineres_ano_est"] >= v1],
            ["", "Alta", "Média"], default="Baixa")
        base.loc[base["_suspeito"], "volume_sinal"] = "Baixa"
        print(f"  Sinal rebaixado por FOB > {LIMITE_FOB_CAPITAL}x o capital (provável trading/porto): "
              f"{int(base['_suspeito'].sum())} estabelecimentos")
        print("  " + base["comex_sinal"].value_counts().to_string().replace("\n", "\n  "))
        sem_map = base.loc[~tem_map, "classe_cnae"].value_counts()
        if len(sem_map):
            print(f"  Classes CNAE sem mapeamento (me mande para completar): {sem_map.to_dict()}")

base["comex_confianca"] = np.where(base["comex_sinal"].isin(PONTOS_COMEX), "INFERÊNCIA", "")
if "_suspeito" in base:
    base.loc[base["_suspeito"], "comex_confianca"] = "INFERÊNCIA FRACA (FOB muito acima do porte)"

# ---------------------------------------------------------------- 5. score v3
print("\n[5] Score v3")
base["pts_cnae"] = np.where(base["classe_cnae"] == "2063",
                            base["score_cnae"] * PESO_COSMETICOS, base["score_cnae"])
max_cap = max(f[2] for f in CAPITAL_FAIXAS)


def faixa_capital(v):
    if pd.isna(v):
        return None, None
    for lo, hi, pts, rot in CAPITAL_FAIXAS:
        if lo <= v < hi:
            return pts, rot
    return None, None


fx = base["capital_social"].map(faixa_capital)
base["pts_porte"] = fx.map(lambda t: t[0])
base["faixa_capital"] = fx.map(lambda t: t[1]).fillna("sem capital → porte v1")
max_porte_v1 = base["score_porte"].max() or 1
base["pts_porte"] = base["pts_porte"].fillna(base["score_porte"] / max_porte_v1 * max_cap)
base["pts_uf"] = base["score_uf"]
base["pts_bonus"] = base["score_bonus"]
base["pts_comex"] = base["comex_sinal"].map(PONTOS_COMEX).fillna(0)
partes_pts = ["pts_cnae", "pts_porte", "pts_uf", "pts_bonus", "pts_comex"]
bruto = base[partes_pts].sum(axis=1)
maximo = base["score_cnae"].max() + max_cap + base["score_uf"].max() + base["score_bonus"].max() \
         + max(PONTOS_COMEX.values())
base["score_v3"] = (100 * bruto / maximo).round(0).astype(int)

# ---------------------------------------------------------------- 6. dedup por empresa
print("\n[6] Deduplicação por raiz do CNPJ")
base["_matriz"] = (base["cnpj_ordem"] == "0001").astype(int)
base = base.sort_values(["score_v3", "_matriz"], ascending=False)
unidades = base.groupby("cnpj_basico").agg(
    n_estabelecimentos_base=("cnpj_ordem", "size"),
    _munis=("nome_municipio", lambda s: list(s)))
base = base.drop_duplicates("cnpj_basico").join(unidades, on="cnpj_basico")
base["outras_unidades"] = [", ".join(sorted(set(m[1:]))) if len(m) > 1 else ""
                           for m in base["_munis"]]
etapa("Empresas únicas na base v3", len(base))

# ---------------------------------------------------------------- 7. graus
s = base["score_v3"]
lim_a, lim_b = s.quantile(1 - CORTE_A), s.quantile(1 - CORTE_B)
base["grade_v3"] = np.select([base["_pequeno"], s >= lim_a, s >= lim_b], ["C", "A", "B"], default="C")
print(f"\n[7] Graus (empates ficam juntos): A = score ≥ {lim_a:.0f} | B = score ≥ {lim_b:.0f}")
print("  " + base["grade_v3"].value_counts().sort_index().to_string().replace("\n", "\n  "))
print("\n  Migração v1 → v3:")
print("  " + pd.crosstab(base["account_grade"], base["grade_v3"], margins=True,
                         margins_name="Total").to_string().replace("\n", "\n  "))

# ---------------------------------------------------------------- 8. backtest
rev = PASTA / "revisao_top30.xlsx"
if rev.exists():
    print("\n[8] Backtest com a sua revisão manual (revisao_top30.xlsx)")
    r = pd.concat([pd.read_excel(rev, sheet_name=a, header=3, dtype=str)
                   for a in ("Top 30", "Alternativas")])
    r["cnpj_basico"] = r["CNPJ"].str.replace(r"\D", "", regex=True).str[:8]
    r["manter"] = r["Manter no lote? (S/N)"].fillna("").str.strip().str.upper()
    r = r.drop_duplicates("cnpj_basico").merge(
        base[["cnpj_basico", "score_v3", "comex_sinal", "account_fit_score"]],
        on="cnpj_basico", how="left")
    r["no_v3"] = r["score_v3"].notna()
    tab = r.groupby("manter").agg(contas=("cnpj_basico", "size"),
                                  saiu_nos_filtros=("no_v3", lambda x: int((~x).sum())),
                                  score_v1_medio=("account_fit_score", "mean"),
                                  score_v3_medio=("score_v3", "mean"))
    print("  " + tab.round(1).to_string().replace("\n", "\n  "))
    print("  Comex por decisão:")
    print("  " + pd.crosstab(r["manter"], r["comex_sinal"].fillna("filtrada")).to_string()
          .replace("\n", "\n  "))
    print("  Leitura: o v3 é melhor se o score médio das 'S' ficar acima das 'N'\n"
          "  (no v1 eram iguais) e se as 'S' tiverem mais sinal comex.")

# ---------------------------------------------------------------- 9. saídas
base["cnpj"] = (base["cnpj_basico"] + base["cnpj_ordem"] + base["cnpj_dv"]).str.replace(
    r"(\d{2})(\d{3})(\d{3})(\d{4})(\d{2})", r"\1.\2.\3/\4-\5", regex=True)
saida = [
    "cnpj", "cnpj_basico", "razao_social", "nome_fantasia", "cnae_principal", "classe_cnae",
    "uf", "nome_municipio", "natureza_juridica", "capital_social", "faixa_capital",
    "n_estabelecimentos_base", "outras_unidades",
    "comex_sinal", "comex_confianca", "fob_exp_mun_usd", "fob_imp_mun_usd",
    "empresas_mesmo_cnae_mun", "participacao_mun", "fob_por_empresa_usd", "paises_top3_exp",
    "kg_por_empresa", "conteineres_ano_est", "volume_sinal",
    *partes_pts, "score_v3", "grade_v3", "account_fit_score", "account_grade",
]
base = base.sort_values("score_v3", ascending=False)
base[saida].to_csv(PASTA / "base_v3.csv", index=False, sep=";", encoding="utf-8-sig")
base[saida].to_excel(PASTA / "base_v3.xlsx", index=False)
filtrados.to_csv(PASTA / "base_v3_filtrados.csv", index=False, sep=";", encoding="utf-8-sig")

print("\n" + "=" * 64 + "\nFUNIL")
for nome, n in etapas:
    print(f"  {nome:<34} {n:>7,}")
print(f"\nSalvo: base_v3.csv, base_v3.xlsx, base_v3_filtrados.csv ({len(filtrados)} linhas)")
