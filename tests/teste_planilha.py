"""
Teste da planilha do piloto: gera numa pasta temporária e confere a divisão das contas e a aba de importação.

Uso:  python tests/teste_planilha.py
"""
import re
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from _apoio import copia_do_projeto, rodar, ids_piloto, Placar  # noqa: E402

from openpyxl import load_workbook  # noqa: E402

p_ = Placar("teste_planilha")
tmp = copia_do_projeto()
nomes = ["Ana", "Bia", "Caio", "Duda", "Eli"]
saida = rodar(tmp, "gerar_planilha_piloto.py", "--vendedores", ",".join(nomes))
p_.checa("[aviso]" not in saida, "sem aviso de CNPJ faltando")

wb = load_workbook(tmp / "piloto_semana1.xlsx")
contas = list(wb["Contas"].iter_rows(min_row=2, values_only=True))
cab = [c.value for c in wb["Contas"][1]]
p_.checa(len(contas) == len(ids_piloto(tmp)) == 50, "50 contas na aba Contas")
p_.checa(Counter(r[0] for r in contas) == {n: 10 for n in nomes}, "10 contas por vendedor, com os nomes informados")
raiz = cab.index("CNPJ raiz (8 dígitos)")
p_.checa({r[raiz] for r in contas} == set(ids_piloto(tmp)), "contas = carteira fixa (piloto_lista.txt)")
msgs = [r[cab.index("Mensagem sugerida (1º toque)")] for r in contas]
frases = [f.strip() for m in msgs for f in re.findall(r"[^.!?]+[.!?]", m)]
afirma = [f for f in frases if re.search(r"vi que|voc[eê]s (exportam|importam|embarcam)", f, re.I) and not f.endswith("?")]
p_.checa(not afirma, f"mensagem só PERGUNTA sobre comex, não afirma (regra 4) {afirma[:1] or ''}")
imp = wb["Importação RD"]
p_.checa([c.value for c in imp[2]][6] == "Lead Generator", "Importação RD com Origem = Lead Generator")
p_.checa([c.value for c in wb["Placar"]["A"]][1:6] == nomes, "aba Placar com os 5 vendedores")
sys.exit(p_.fim())
