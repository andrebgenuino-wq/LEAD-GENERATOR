"""
Utilitário: mostra as 3 primeiras linhas de um arquivo bruto do MDIC (Comex Stat) sem abrir no Excel.

Antes, este arquivo continha só a linha de terminal
    python -c "import pandas as pd; print(pd.read_csv('EXP_2025_MUN.csv', sep=';', nrows=3, encoding='latin-1'))"
e dava erro de sintaxe se fosse executado. (O filtro_leads.py original se perdeu; o pipeline atual é o expandir_base.py.)

Uso:  python filtro_leads_antigo.py [arquivo]      (padrão: EXP_2025_MUN.csv)
"""
import sys

import pandas as pd

arquivo = sys.argv[1] if len(sys.argv) > 1 else "EXP_2025_MUN.csv"
print(pd.read_csv(arquivo, sep=";", nrows=3, encoding="latin-1"))
