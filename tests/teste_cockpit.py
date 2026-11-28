"""
Teste do cockpit: gera o cockpit do piloto numa pasta temporária e usa como um vendedor usaria (Playwright, Chromium).

Uso:  python tests/teste_cockpit.py
Precisa: pip install playwright  &&  python -m playwright install chromium
"""
import csv
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from _apoio import copia_do_projeto, rodar, ids_piloto, Placar  # noqa: E402

from playwright.sync_api import sync_playwright  # noqa: E402

p_ = Placar("teste_cockpit")
tmp = copia_do_projeto()
saida = rodar(tmp, "gerar_html.py", "--lista", "piloto_lista.txt", "--nome", "Piloto - Contêiner (top 50)",
              "--vendedor", "Vendedor Teste")
html = next(tmp.glob("cockpit_*vendedor-teste.html"))
p_.checa("[aviso]" not in saida, "gerar_html.py sem aviso de CNPJ faltando")
texto = html.read_text(encoding="utf-8")
p_.checa("conteineres_ano_est" not in texto and "kg_por_empresa" not in texto,
         "estimativa de contêiner não vai para o cockpit (regra 4)")

erros = []
with sync_playwright() as pw:
    nav = pw.chromium.launch(headless=True)
    ctx = nav.new_context(accept_downloads=True, timezone_id="America/Sao_Paulo")
    pg = ctx.new_page()
    pg.on("pageerror", lambda e: erros.append(str(e)))
    pg.on("console", lambda m: m.type == "error" and erros.append(m.text))
    pg.goto(html.as_uri())
    pg.wait_for_timeout(300)

    meta = pg.evaluate("META")
    p_.checa(pg.locator("#linhas tr").count() == len(ids_piloto(tmp)), "lista mostra as 50 contas da carteira fixa")
    p_.checa(meta["vendedor"] == "Vendedor Teste", "vendedor gravado no cockpit")
    p_.checa(meta["chave"].endswith("::vendedor-teste"), "chave do navegador é por vendedor (não 'geral')")

    pg.locator("#linhas tr").first.click()
    pg.fill('input[data-c="nome"]', "Contato Teste")
    pg.locator('input[data-c="nome"]').blur()
    pg.fill('input[data-c="email"]', "contato@exemplo.com.br")
    pg.locator('input[data-c="email"]').blur()
    pg.select_option('select[data-c="modal"]', "Marítimo FCL")
    pg.wait_for_timeout(500)
    p_.checa(pg.input_value('select[data-c="status"]') == "Contato encontrado", "e-mail válido muda o status sozinho")

    pg.reload()
    pg.wait_for_timeout(300)
    p_.checa("1 de 50" in pg.text_content("#progresso"), "preenchimento continua depois de recarregar")

    with pg.expect_download() as dl:
        pg.click("#bRetorno")
    nome_ret = dl.value.suggested_filename
    j = json.loads(Path(dl.value.path()).read_text(encoding="utf-8"))
    p_.checa("vendedor-teste" in nome_ret, f"arquivo de retorno tem o vendedor no nome ({nome_ret})")
    p_.checa(j["meta"]["vendedor"] == "Vendedor Teste" and len(j["registros"]) == 1, "retorno traz vendedor e a conta trabalhada")
    reg = j["registros"][0]
    p_.checa(reg["modal"] == "Marítimo FCL", "insight estruturado vai no retorno")
    p_.checa(len(reg["entrega"]) == 10 and reg["entrega"][4] == "-", "data no formato aaaa-mm-dd (horário local)")
    p_.checa(any(h.get("campo") == "modal" and h.get("para") == "Marítimo FCL" for h in j["historico"]),
             "histórico grava o insight como evento campo/de/para")

    with pg.expect_download() as dl:
        pg.click("#bRD")
    linhas = list(csv.reader(Path(dl.value.path()).read_text(encoding="utf-8-sig").splitlines()))
    cab = linhas[0]
    p_.checa(len(linhas) == 2, "CSV do RD só com contas com e-mail válido")
    p_.checa(linhas[1][cab.index("Responsável")] == "Vendedor Teste", "CSV do RD com o Responsável preenchido")
    p_.checa(linhas[1][cab.index("Origem")] == "Lead Generator", "CSV do RD com Origem = Lead Generator")
    nav.close()

p_.checa(not erros, f"sem erro de JavaScript {erros or ''}")
sys.exit(p_.fim())
