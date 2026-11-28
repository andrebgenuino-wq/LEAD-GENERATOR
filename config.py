"""
Lead-generator — CONFIGURAÇÃO ÚNICA
===================================
Todas as tabelas e parâmetros de negócio ficam aqui. Os scripts (expandir_base.py, score_v3.py,
gerar_html.py, gerar_excel_crm.py) importam deste arquivo: mudou aqui, vale para todos.

Para um novo ICP, este é o arquivo a copiar e ajustar (ver PLAYBOOK_SCORING.md).
"""

# =====================================================================================
# 1. UNIVERSO E PRIORIDADE DE CNAEs  (expandir_base.py)
# =====================================================================================
# A lista ampla vem de cnaes_industriais.csv (106 CNAEs). Estes entram além dela:
CNAES_INDUSTRIAIS_EXTRA = {
    "2219600",  # artefatos de borracha
    "2221800",  # laminados planos e tubulares de plástico (filmes, chapas)
    "2222600",  # embalagens de material plástico
    "2229301", "2229302", "2229303", "2229399",  # artefatos de material plástico
}

# CNAEs prioritários → pontos do score v1 (os que entram na base final)
CNAE_SCORE = {
    "2021500": 40, "2022300": 40, "2063100": 40, "2121101": 40, "2121102": 40, "2121103": 40,
    "2122000": 40, "2123800": 40, "2211100": 40,
    "1710900": 30, "1721400": 30, "1731100": 30, "1732000": 30, "1733800": 30,
    "2013401": 30, "2013402": 30, "2031200": 30, "2032100": 30,
    "1722200": 10,
    "1066000": 20, "1096100": 20, "1111902": 20, "2941700": 20, "2942500": 20, "2943300": 20, "2944100": 20,
    # nov/2026 — transformados plásticos e borracha (importam resina/insumo em contêiner)
    "2221800": 30, "2222600": 30, "2229302": 30,
    "2229301": 20, "2229303": 20, "2229399": 20, "2219600": 20,
}
PORTE_SCORE = {"05": 30, "03": 15}                          # 05 Demais · 03 EPP
UF_T1 = {"SP", "PR", "SC", "RS", "MG", "RJ"}                # 20 pts
UF_T2 = {"GO", "MT", "MS", "BA", "ES", "AM", "CE"}          # 12 pts (demais 5, exterior 0)

# =====================================================================================
# 2. SEGMENTOS (agrupamento comercial por classe CNAE de 4 dígitos)
# =====================================================================================
_SEGMENTOS = [
    (["2110", "2121", "2123"], "Farmacêutico"),
    (["2122"], "Veterinário"),
    (["1066"], "Pet / Rações"),
    (["2063"], "Cosméticos"),
    (["2061", "2062"], "Limpeza e Higiene"),
    (["2021", "2022"], "Petroquímico"),
    (["2012", "2013"], "Fertilizantes"),
    (["2011", "2014", "2019", "2029", "2051", "2052", "2071", "2072", "2073",
      "2091", "2092", "2093", "2094", "2099"], "Químico"),
    (["2031", "2032", "2033", "2040", "2221", "2222", "2229"], "Plásticos e Resinas"),
    (["1710", "1721", "1722", "1731", "1732", "1733", "1741", "1742", "1749"], "Papel e Embalagens"),
    (["1096"], "Alimentos"),
    (["1111"], "Bebidas"),
    (["2941", "2942", "2943", "2944"], "Autopeças"),
    (["2211", "2219"], "Borracha e Pneus"),
]
SEGMENTO = {c: nome for classes, nome in _SEGMENTOS for c in classes}

# =====================================================================================
# 3. SINAL EXTERNO DE INTENÇÃO: classe CNAE → SH4 do MDIC  (score_v3.py)
# =====================================================================================
CNAE_SH4 = {
    "2121": ["3003", "3004"], "2122": ["3003", "3004"], "2123": ["3005", "3006"],
    "2110": ["2936", "2937", "2939", "2941"],
    "2063": ["3303", "3304", "3305", "3307"], "2061": ["3401", "3402"], "2062": ["3402", "3405"],
    "2011": ["2801", "2815"], "2012": ["2808", "2814", "2834"], "2013": ["3102", "3103", "3104", "3105"],
    "2014": ["2804", "2811"], "2019": ["2827", "2833", "2836"],
    "2021": ["2901", "2902", "2905", "2909"], "2022": ["2915", "2917", "2929"],
    "2029": ["2912", "2914", "2915", "2921", "2922"],
    "2031": ["3901", "3902", "3903", "3904", "3907"], "2032": ["3909"], "2033": ["4002"],
    "2040": ["5402", "5503"], "2051": ["3808"], "2052": ["3808"],
    "2071": ["3208", "3209", "3210"], "2072": ["3215"], "2073": ["3214", "3814"],
    "2091": ["3506"], "2093": ["3811", "3824"], "2094": ["3815"], "2099": ["3707", "3824"],
    "1710": ["4702", "4703"], "1721": ["4802", "4804", "4805", "4810"], "1722": ["4810"],
    "1731": ["4819"], "1732": ["4819"], "1733": ["4808", "4819"],
    "1741": ["4820"], "1742": ["4818"], "1749": ["4823"],
    "2221": ["3920", "3921"], "2222": ["3923"], "2229": ["3924", "3926"], "2219": ["4016"],
    "1066": ["2309"],
    "1096": ["1902", "2104", "2106"],
    "1111": ["2208"],
    "2211": ["4011", "4013"],
    "2941": ["8409", "8708"], "2942": ["8483", "8708"], "2943": ["8708"], "2944": ["8708"],
}

# =====================================================================================
# 4. SCORE v3.1  (score_v3.py)
# =====================================================================================
PESO_COSMETICOS = 0.5                       # multiplica pts de CNAE da classe 2063
# Capital social em faixas (mín, máx, pontos, rótulo). 100M+ = 20: hipótese de forwarder global (validar).
# até 1M = 0 (era 5): na revisão manual, 13 de 20 contas com capital < R$1M foram descartadas (decisor difícil de achar).
CAPITAL_FAIXAS = [(0, 1e6, 0, "até 1M"), (1e6, 1e7, 15, "1-10M"),
                  (1e7, 1e8, 25, "10-100M"), (1e8, float("inf"), 20, "100M+")]
PONTOS_COMEX = {"Alta": 20, "Média": 12, "Baixa": 5}

# Sanidade do sinal comex (INFERÊNCIA por município)
# Países de bandeira de conveniência: exportação para eles é combustível/provisão de navio, não carga.
# Panamá NÃO entra: tem carga real (fármacos, pneus, veículos).
PAISES_BANDEIRA = {"077": "Bahamas", "434": "Libéria", "467": "Malta", "476": "Ilhas Marshall"}
# Efeito trading/porto: se a empresa é a única do CNAE no município e o FOB atribuído a ela passa de
# N vezes o capital social, o FOB provavelmente é de tradings da cidade → o sinal vira Baixa.
LIMITE_FOB_CAPITAL = 50

# Volume: toneladas que cabem num contêiner de 40' por segmento (HIPÓTESE de mercado, calibrar com o retorno).
# Carga leve/volumosa (pneu, autopeça, cosmético) enche o contêiner por espaço muito antes do limite de peso.
TON_POR_CONTEINER = {
    "Plásticos e Resinas": 25, "Petroquímico": 22, "Químico": 22, "Fertilizantes": 26,
    "Papel e Embalagens": 20, "Borracha e Pneus": 9, "Autopeças": 12, "Alimentos": 22,
    "Bebidas": 20, "Pet / Rações": 24, "Cosméticos": 10, "Limpeza e Higiene": 18,
    "Farmacêutico": 8, "Veterinário": 10,
}
TON_POR_CONTEINER_PADRAO = 18
# conteineres_ano_est usa o kg do MUNICÍPIO dividido pelos concorrentes: serve para ORDENAR contas,
# não é a quantidade real da empresa. Nunca mostrar o número ao cliente.

# Rateio do FOB do município entre os concorrentes do mesmo CNAE:
#   "capital" = proporcional ao capital social (empresa 40x maior fica com ~40x mais)  |  "igual" = divisão por igual (v3.1)
REPARTICAO_FOB = "capital"
# capital estimado para concorrentes fora da base (só temos o porte da Receita): 01 = ME, 03 = EPP, 05 = demais
CAPITAL_PROXY_PORTE = {"01": 50_000, "03": 300_000, "05": 1_000_000}

# Grafias da Receita que nem a similaridade resolve (Receita → IBGE/MDIC)
APELIDOS_MUN = {"PARATI|RJ": "PARATY|RJ"}
CORTE_A, CORTE_B = 0.15, 0.50               # top 15% = A ; até 50% = B ; resto = C

# Porte mínimo: abaixo vai para Grau C e não recebe sinal. Isentas: S.A., cooperativa, multi-unidade.
CAPITAL_MINIMO = 100_000
CAPITAL_MINIMO_CLASSE = {"1096": 1_000_000}
NATUREZA_ISENTA = {"2046", "2054", "2143"}

# Filtros (vão para base_v3_filtrados.csv com motivo). Aplicados sobre o nome normalizado
# (maiúsculo, sem acento).
TERMOS_RISCO = ["RECUPERACAO JUDICIAL", "EM RECUPERACAO", "FALID", "MASSA FALIDA",
                "EM LIQUIDACAO", "LIQUIDACAO EXTRAJUDICIAL"]
FOOD_SERVICE = (r"MARMIT|REFEI|\bCHEF\b|LANCH|RESTAUR|BUFFET|SALGAD|COZINHA|GASTRONOM|ROTISS|PIZZ|"
                r"BURG|SUSHI|TEMAKI|ESFIH|PASTE(?:L|IS)|DOCERIA|CONFEIT|QUENTINHA|CATERING|GUIOZ|BISTR|"
                r"DELIVERY|\bSABOR|FOOD ?TRUCK|COMIDA|CAFETERIA|PADARIA|PANIFICADORA|ACAI|SORVET|"
                r"\bBOLOS?\b|\bTORTAS?\b|EMPADA|EMPADARIA")
# Holdings: "Indústria, Comércio e Participações" é empresa operacional e FICA.
# Sai só quando o nome é claramente de holding:
HOLDING_FORTE = r"\bHOLDING\b|ADMINISTRACAO E PARTICIPACOES|PARTICIPACOES.*(?:INVESTIMENTOS|EMPREENDIMENTOS)"
HOLDING_FRACA = r"\bPARTICIPACOES\b"       # sai só se não tiver palavra operacional nem nome fantasia
PALAVRAS_OPERACIONAIS = (r"INDUST|\bIND\b|FABRIC|QUIMIC|FERTILIZ|ALIMENT|COMERCIO|FARMA|PAPEL|EMBALAG|"
                         r"PLAST|BORRACH|PNEU|METAL|TEXTIL|LABORAT")

# =====================================================================================
# 5. COCKPIT E EXCEL  (gerar_html.py, gerar_excel_crm.py)
# =====================================================================================
# Perfil de carga (INFERÊNCIA pelo US$/kg do setor no MDIC) · por que abordar · pergunta de abertura
PERFIL = {
    "Farmacêutico": ("Alto valor por kg (~US$ 35/kg): tende a aéreo e LCL",
                     "princípios ativos (IFA) e insumos importados da Índia e China",
                     "Vocês importam IFA ou insumos? Hoje vem por aéreo ou marítimo?"),
    "Veterinário": ("Alto valor por kg (~US$ 31/kg): tende a aéreo e LCL",
                    "princípios ativos e embalagens importados; exportação para a América Latina",
                    "Vocês exportam para a América Latina ou importam insumos? Por qual modal?"),
    "Fertilizantes": ("Baixo valor por kg: volume alto, mas Mercosul vai muito por rodoviário",
                      "matérias-primas importadas a granel ou em big bag (potássio, fosfato, ureia)",
                      "Vocês importam matéria-prima em contêiner ou só a granel?"),
    "Papel e Embalagens": ("Baixo valor por kg: carga de contêiner cheio",
                           "papel, aparas e insumos; exportação de embalagens para a América Latina",
                           "Vocês exportam embalagens ou importam papel/insumos em contêiner?"),
    "Plásticos e Resinas": ("Valor médio (~US$ 2/kg): carga típica de contêiner",
                            "resinas (PE, PP, PET) importadas dos EUA, Ásia e Oriente Médio",
                            "Vocês importam resina? Quantos contêineres por mês, em média?"),
    "Petroquímico": ("Valor baixo a médio por kg: contêiner e isotanque",
                     "insumos químicos importados; exportação para Europa e EUA",
                     "Vocês importam ou exportam em contêiner ou isotanque? Qual rota pesa mais?"),
    "Autopeças": ("Valor médio por kg: contêiner para EUA e México, rodoviário para a Argentina",
                  "componentes importados da Ásia; exportação para Argentina, EUA e México",
                  "Para EUA e México vocês embarcam em contêiner? Quem cuida do frete hoje?"),
    "Borracha e Pneus": ("Valor médio por kg: contêiner (EUA é o principal destino)",
                         "borracha natural, negro de fumo e componentes importados",
                         "Vocês exportam para os EUA? Quantos contêineres por mês?"),
    "Pet / Rações": ("Baixo valor por kg: contêiner (Colômbia, Chile) e rodoviário (Mercosul)",
                     "aminoácidos, vitaminas e premix importados",
                     "Vocês importam aditivos ou exportam ração? Por qual modal?"),
    "Cosméticos": ("Valor médio-alto por kg: muito LCL e aéreo",
                   "fragrâncias, embalagens e matérias-primas importadas",
                   "Vocês importam fragrância ou embalagem? Em contêiner cheio ou consolidado?"),
    "Alimentos": ("Valor médio por kg: contêiner (seco ou reefer)",
                  "ingredientes importados e exportação de produto acabado",
                  "Vocês exportam produto acabado? Em contêiner seco ou refrigerado?"),
    "Bebidas": ("Valor baixo por kg: contêiner",
                "garrafas, rolhas e insumos importados; exportação de destilados",
                "Vocês exportam ou importam insumos em contêiner?"),
}

# Nome de busca (links do cockpit): marca curta que as pessoas escrevem no LinkedIn.
# Palavras genéricas saem do nome; fantasia de filial (fazenda, unidade, depósito) não vira marca.
PALAVRAS_GENERICAS_NOME = (r"\b(LTDA|LIMITADA|S\.?/?A\.?|EIRELI|EPP|ME|IND(USTRIA|UST)?S?|COM(ERCIO)?|E|DE|DO|DA|DOS|DAS|"
                           r"BRASIL|BRAZIL|NORDESTE|SUDESTE|PAPEL|PAPEIS|EMBALAGENS?|PLASTICOS?|QUIMICAS?|QUIMICOS?|"
                           r"PRODUTOS?|PARTICIPACOES|SOCIEDADE|COMPANHIA|CIA|IMPORTACAO|EXPORTACAO|DISTRIBUICAO|"
                           r"FABRICACAO|INDUSTRIAL|AUTOMOTIVA|AUTOMOTIVOS|PECAS|ACESSORIOS|MATERIAIS|POLIMEROS|RESINAS|"
                           r"CELULOSE|BORRACHAS?|PNEUS|ADITIVOS|EXTRUDADOS|METALIZADOS)\b\.?")
FANTASIA_DE_FILIAL = r"\b(FAZENDA|UNIDADE|FILIAL|DEPOSITO|CD|CENTRO DE DISTRIBUICAO|EST UNIF|ARMAZEM|ESCRITORIO|LOJA)\b"

# Link "Pessoas de comex": cargos como as pessoas escrevem no LinkedIn
CARGOS_BUSCA = ["comércio exterior", "comex", "importação", "exportação", "supply chain", "suprimentos",
                "logística internacional"]
# Marca curta (1 palavra, até 6 letras) é ambígua (KARINA, DOW, CABOT): a busca ganha o setor ou a cidade
PALAVRA_SETOR = {
    "Plásticos e Resinas": "plásticos", "Petroquímico": "química", "Químico": "química", "Borracha e Pneus": "pneus",
    "Papel e Embalagens": "embalagens", "Autopeças": "autopeças", "Farmacêutico": "farmacêutica",
    "Veterinário": "veterinária", "Fertilizantes": "fertilizantes", "Alimentos": "alimentos", "Bebidas": "bebidas",
    "Cosméticos": "cosméticos", "Pet / Rações": "rações", "Limpeza e Higiene": "higiene",
}
# Ordem de cargos que o vendedor procura (aparece na ficha do cockpit e no roteiro)
ORDEM_DECISOR = ["Gerente/coordenador de comércio exterior, importação ou exportação",
                 "Analista sênior de comex ou logística internacional",
                 "Gerente de supply chain, suprimentos ou compras internacionais",
                 "Diretor industrial ou sócio (só em empresa média sem área de comex)"]

SUFIXOS = r"\b(LTDA|S\.?/?A\.?|EIRELI|EPP|ME|IND(USTRIA)?|COM(ERCIO)?)\b\.?"
STATUS = ["Novo", "Pesquisando", "Contato encontrado", "Abordado", "Respondeu",
          "Reunião", "Proposta", "Cliente", "Descartado"]
FONTE = ["Apollo", "Links", "Ambos", "Não encontrado"]
CONF_COMEX = ["Inferência", "Confirmado", "Não faz comex"]

# Insights coletados pelo vendedor no cockpit (lista FIXA: é o que permite analisar e recalibrar o score).
# chave: (rótulo na tela, opções). Mudar opções aqui muda cockpit, export do RD e analisar_retornos.py juntos.
INSIGHTS = {
    "comex_conf": ("Comex confirmado", ["Inferência", "Importa", "Exporta", "Importa e exporta",
                                        "Não faz comex", "Não soube dizer"]),
    "modal": ("Modal principal", ["Marítimo FCL", "Marítimo LCL", "Aéreo", "Rodoviário", "Misto"]),
    "volume": ("Contêineres por mês", ["Não usa contêiner", "Até 2", "3 a 10", "11 a 30", "Mais de 30"]),
    "frete": ("Quem compra o frete", ["Nós (a empresa)", "O outro lado (EXW/FCA ou CIF/CFR)", "Depende da operação",
                                      "Não soube dizer"]),
    "decisor": ("Decisor de frete", ["Achado no LinkedIn", "Achado por telefone/site", "Achado por indicação",
                                     "Não encontrado"]),
    "motivo_perda": ("Motivo de perda", ["Não usa contêiner / só aéreo", "Frete controlado pelo outro lado",
                                         "Já tem agente e está satisfeito", "Volume baixo / só LCL", "Preço",
                                         "Sem acesso ao decisor", "Timing", "Já é cliente da diretora",
                                         "Dado errado / empresa inativa"]),
}
ORIGEM_PADRAO = "Lead Generator"

# =====================================================================================
# 6. LEITURA DO EXPORT DO RD STATION  (analisar_rd.py) — não afeta o score
# =====================================================================================
# Nomes possíveis de cada coluna no export do RD (comparação sem acento e sem maiúscula).
# PROVISÓRIO até termos um export real da conta da diretora: se o script não achar uma coluna, inclua o nome aqui.
RD_COLUNAS_EXPORT = {
    "cnpj": ["cnpj", "cnpj da empresa", "cnpj (empresa)"],
    "empresa": ["empresa", "nome da empresa", "organizacao", "conta"],
    "negociacao": ["nome da negociacao", "negociacao", "nome"],
    "etapa": ["etapa", "etapa do funil", "estagio", "fase"],
    "responsavel": ["responsavel", "dono", "vendedor", "usuario responsavel"],
    "origem": ["origem", "fonte da negociacao"],
    "motivo_perda": ["motivo de perda", "motivo da perda", "motivo perda"],
    "data_entrega": ["data de entrega"],
    # RD CRM: Em andamento / Vendida / Perdida. NÃO incluir "estado": no export do cockpit "Estado" é a UF.
    "status": ["status", "status da negociacao", "situacao da negociacao"],
    "contato": ["nome do contato", "contato", "contatos"],        # só para saber se há contato; nunca é gravado
    "email": ["email", "e-mail", "email do contato"],             # idem
}
# Etapas do funil do piloto, na ordem (PILOTO_SEMANA1.md). "Perdido" pode vir de qualquer etapa.
RD_ETAPAS = ["Entregue", "Em contato", "Reunião", "Cotação", "Ganho", "Perdido"]
# PENDÊNCIA (confirmar no 1º export real, 04/12): no RD CRM, ganho/perda costuma ser um STATUS separado da etapa.
# Se a coluna status existir, ela manda: "Perdida" em qualquer etapa vira Perdido; "Vendida" vira Ganho.
RD_STATUS = {"perdida": "Perdido", "perdido": "Perdido", "vendida": "Ganho", "ganha": "Ganho", "ganho": "Ganho"}
# Peso de "Perdido" ao escolher a negociação mais avançada da mesma conta: acima de "Entregue" (0), abaixo de "Em contato" (1)
RD_ORDEM_PERDIDO = 0.5
# Resultado por conta (resultado_rd.csv); etapa que não está aqui = "em andamento"
RD_RESULTADO = {"Ganho": "ganho", "Perdido": "perdido", "Entregue": "sem tentativa"}
# Colunas da aba Placar → etapas que contam. HIPÓTESE: revisar com a diretora quando vier o export real.
RD_PLACAR = {
    "Com tentativa": ["Em contato", "Reunião", "Cotação", "Ganho", "Perdido"],
    "Contato c/ decisor": ["Reunião", "Cotação", "Ganho"],
    "Reuniões": ["Reunião", "Cotação", "Ganho"],
    "Cotações": ["Cotação", "Ganho"],
    "Perdidas": ["Perdido"],
}
# "Contato c/ decisor" também conta negociação com contato preenchido (nome ou e-mail), se não estiver perdida
RD_CONTATO_CONTA_COMO_DECISOR = True
