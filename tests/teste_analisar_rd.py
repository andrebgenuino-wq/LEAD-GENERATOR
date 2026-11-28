"""
Teste do analisar_rd.py com um export FICTÍCIO do RD (contatos inventados; CNPJs da carteira fixa).

Uso:  python tests/teste_analisar_rd.py
"""
import csv
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from _apoio import copia_do_projeto, rodar, rodar_esperando_erro, ids_piloto, Placar  # noqa: E402

p_ = Placar("teste_analisar_rd")
tmp = copia_do_projeto()
ids = ids_piloto(tmp)
(tmp / "rd").mkdir()


def cnpj(raiz):
    return f"{raiz[:2]}.{raiz[2:5]}.{raiz[5:8]}/0001-00"


# Ana: 4 contas (1 sem tentativa, 1 em contato, 1 reunião, 1 perdida com motivo)
# Bia: 3 contas (cotação, ganho, perdida SEM motivo) + 1 negociação duplicada da mesma conta em etapa anterior
# Ruído: 1 de outra origem, 1 fora da carteira, 1 sem CNPJ, 1 com etapa escrita diferente ("em  CONTATO")
linhas = [
    ["Nome da negociação", "Empresa", "CNPJ", "Etapa", "Responsável", "Origem", "Motivo de perda", "Nome do contato", "Email"],
    ["Frete — A1", "A1", cnpj(ids[0]), "Entregue", "Ana", "Lead Generator", "", "", ""],
    ["Frete — A2", "A2", cnpj(ids[1]), "Em contato", "Ana", "Lead Generator", "", "Contato Um", "um@exemplo.com"],
    ["Frete — A3", "A3", cnpj(ids[2]), "Reunião", "Ana", "Lead Generator", "", "", ""],
    ["Frete — A4", "A4", cnpj(ids[3]), "Perdido", "Ana", "Lead Generator", "Preço", "", ""],
    ["Frete — B1", "B1", cnpj(ids[4]), "Cotação", "Bia", "Lead Generator", "", "", ""],
    ["Frete — B1 antiga", "B1", cnpj(ids[4]), "Em contato", "Bia", "Lead Generator", "", "", ""],
    ["Frete — B2", "B2", cnpj(ids[5]), "Ganho", "Bia", "Lead Generator", "", "", ""],
    ["Frete — B3", "B3", cnpj(ids[6]), "Perdido", "Bia", "Lead Generator", "", "", ""],
    ["Frete — B4", "B4", cnpj(ids[7]), "em  CONTATO", "Bia", "Lead Generator", "", "", ""],
    ["Outra origem", "X", cnpj(ids[8]), "Reunião", "Bia", "Site", "", "", ""],
    ["Fora da carteira", "Y", "00.000.001/0001-00", "Reunião", "Bia", "Lead Generator", "", "", ""],
    ["Sem CNPJ", "Z", "", "Reunião", "Bia", "Lead Generator", "", "", ""],
]
with open(tmp / "rd" / "export_teste.csv", "w", encoding="utf-8-sig", newline="") as f:
    csv.writer(f, delimiter=";").writerows(linhas)

saida = rodar(tmp, "analisar_rd.py")
with open(tmp / "placar_rd.csv", encoding="utf-8-sig") as f:
    placar = {r["Vendedor"]: r for r in csv.DictReader(f, delimiter=";")}

ana, bia, tot = placar["Ana"], placar["Bia"], placar["Total"]
p_.checa(ana["Contas"] == "4" and bia["Contas"] == "4", "1 linha por conta (duplicata, outra origem, fora da lista e sem CNPJ saem)")
p_.checa(ana["Com tentativa"] == "3", "Ana: tentativa = tudo menos 'Entregue' (perdida conta)")
p_.checa(ana["Contato c/ decisor"] == "2", "Ana: decisor = reunião+ ou contato preenchido (perdida não conta)")
p_.checa(ana["Reuniões"] == "1" and ana["Perdidas"] == "1", "Ana: 1 reunião, 1 perdida")
p_.checa(ana["Principal objeção"].startswith("Preço"), "Ana: motivo principal = Preço")
p_.checa(bia["Cotações"] == "2" and bia["Reuniões"] == "2", "Bia: cotação e ganho contam como reunião e cotação")
p_.checa(bia["Com tentativa"] == "4", "Bia: etapa escrita diferente ('em  CONTATO') é reconhecida")
p_.checa(tot["Contas"] == "8" and tot["Com tentativa"] == "7", "Total soma os vendedores")
p_.checa("sem motivo" in saida, "avisa perdida sem motivo")
p_.checa("ainda não importadas: 42" in saida, "avisa contas da carteira que não estão no RD")

res = (tmp / "resultado_rd.csv").read_text(encoding="utf-8-sig")
p_.checa("exemplo.com" not in res and "Contato Um" not in res, "resultado_rd.csv não grava nome nem e-mail (LGPD)")


def export(nome, linhas_):
    with open(tmp / "rd" / nome, "w", encoding="utf-8-sig", newline="") as f:
        csv.writer(f, delimiter=";").writerows(linhas_)
    return f"rd/{nome}"


# CNPJ só com a raiz (8 dígitos) e CNPJ como número do Excel com ".0"
arq = export("raiz.csv", [["Empresa", "CNPJ", "Etapa", "Responsável", "Origem"],
                          ["R1", ids[0], "Reunião", "Ana", "Lead Generator"],
                          ["R2", ids[1].lstrip("0") + "000100.0", "Em contato", "Ana", "Lead Generator"]])
rodar(tmp, "analisar_rd.py", "--arquivo", arq)
with open(tmp / "placar_rd.csv", encoding="utf-8-sig") as f:
    pr = {r["Vendedor"]: r for r in csv.DictReader(f, delimiter=";")}
p_.checa(pr["Ana"]["Contas"] == "2", "CNPJ só raiz e CNPJ numérico do Excel casam com a carteira")

# Status do RD CRM (Perdida/Vendida) manda sobre a etapa; coluna Estado (UF) não é confundida com status
arq = export("status.csv", [["Empresa", "CNPJ", "Etapa", "Status", "Estado", "Responsável", "Origem", "Motivo de perda"],
                            ["S1", cnpj(ids[0]), "Reunião", "Perdida", "SP", "Ana", "Lead Generator", "Timing"],
                            ["S2", cnpj(ids[1]), "Cotação", "Vendida", "RS", "Ana", "Lead Generator", ""],
                            ["S3", cnpj(ids[2]), "Reunião", "Em andamento", "SC", "Ana", "Lead Generator", ""]])
rodar(tmp, "analisar_rd.py", "--arquivo", arq)
with open(tmp / "placar_rd.csv", encoding="utf-8-sig") as f:
    ps = {r["Vendedor"]: r for r in csv.DictReader(f, delimiter=";")}["Ana"]
p_.checa(ps["Perdidas"] == "1" and ps["Principal objeção"].startswith("Timing"), "status 'Perdida' conta como perdida, com motivo")
p_.checa(ps["Reuniões"] == "2" and ps["Cotações"] == "1", "status 'Vendida' conta como ganho; perdida não conta como reunião")

# Nenhuma conta da carteira: para com mensagem clara (não KeyError)
arq = export("vazio.csv", [["Empresa", "CNPJ", "Etapa", "Responsável", "Origem"],
                           ["X", "00.000.001/0001-00", "Reunião", "Ana", "Lead Generator"]])
msg = rodar_esperando_erro(tmp, "analisar_rd.py", "--arquivo", arq)
p_.checa("Nenhuma negociação da carteira fixa" in msg and "KeyError" not in msg, "export sem contas da carteira para com mensagem clara")
sys.exit(p_.fim())
