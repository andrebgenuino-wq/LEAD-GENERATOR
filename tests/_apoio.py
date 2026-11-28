"""Apoio dos testes: copia o projeto para uma pasta temporária e roda os scripts lá (nada na pasta real é sobrescrito)."""
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

PROJETO = Path(__file__).resolve().parent.parent
SCRIPTS = ["config.py", "gerar_html.py", "gerar_planilha_piloto.py", "analisar_rd.py", "analisar_retornos.py"]
DADOS = ["base_v3.csv", "leads_qualificados.csv", "piloto_lista.txt", "cnaes_alvo.csv", "PAIS.csv"]


def copia_do_projeto():
    tmp = Path(tempfile.mkdtemp(prefix="regenleads_teste_"))
    __import__("atexit").register(shutil.rmtree, tmp, ignore_errors=True)   # apaga a cópia no fim do teste
    for nome in SCRIPTS + DADOS:
        if (PROJETO / nome).exists():
            shutil.copy2(PROJETO / nome, tmp / nome)
    faltam = [n for n in ("base_v3.csv", "piloto_lista.txt") if not (tmp / n).exists()]
    if faltam:
        raise SystemExit(f"Teste precisa de {faltam} na pasta do projeto (rode score_v3.py antes).")
    return tmp


def rodar(pasta, *args):
    r = subprocess.run([sys.executable, *args], cwd=pasta, capture_output=True, text=True, encoding="utf-8",
                       errors="replace", env={**__import__("os").environ, "PYTHONIOENCODING": "utf-8"})
    if r.returncode != 0:
        raise AssertionError(f"{' '.join(args)} falhou:\n{r.stdout}\n{r.stderr}")
    return r.stdout


def rodar_esperando_erro(pasta, *args):
    """Roda um script que DEVE parar com mensagem (SystemExit); devolve a mensagem."""
    r = subprocess.run([sys.executable, *args], cwd=pasta, capture_output=True, text=True, encoding="utf-8",
                       errors="replace", env={**__import__("os").environ, "PYTHONIOENCODING": "utf-8"})
    if r.returncode == 0:
        raise AssertionError(f"{' '.join(args)} deveria ter parado com erro")
    return r.stdout + r.stderr


def ids_piloto(pasta):
    import re
    return [re.sub(r"\D", "", l.split("#")[0]).zfill(8)
            for l in (pasta / "piloto_lista.txt").read_text(encoding="utf-8").splitlines() if re.sub(r"\D", "", l.split("#")[0])]


class Placar:
    """Conta os testes que passaram/falharam e imprime no fim."""
    def __init__(self, nome):
        self.nome, self.ok, self.falhas = nome, 0, []

    def checa(self, condicao, descricao):
        if condicao:
            self.ok += 1
            print(f"  ok    {descricao}")
        else:
            self.falhas.append(descricao)
            print(f"  FALHOU {descricao}")

    def fim(self):
        print(f"== {self.nome}: {self.ok} ok, {len(self.falhas)} falha(s)")
        return 1 if self.falhas else 0
