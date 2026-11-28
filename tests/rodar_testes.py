"""Roda todos os testes:  python tests/rodar_testes.py   (sai com erro se algum falhar)."""
import subprocess
import sys
from pathlib import Path

PASTA = Path(__file__).parent
falhou = []
for t in sorted(PASTA.glob("teste_*.py")):
    print(f"\n### {t.name}")
    if subprocess.run([sys.executable, str(t)]).returncode != 0:
        falhou.append(t.name)
print("\n" + ("TODOS OS TESTES PASSARAM" if not falhou else f"FALHARAM: {', '.join(falhou)}"))
sys.exit(1 if falhou else 0)
