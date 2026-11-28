# B2B SALES INTELLIGENCE ENGINE — COMPILADO DO PROJETO
### Contexto completo para o chat de INSIGHTS (estratégia). A execução continua no chat original.

Autor: André · Estado conhecido em: 15/10/2026 (atualizar o que mudou desde então) · Pasta: `C:\Users\Usuario\Documents\Lead-generator`
Arquivo-irmão: `PLAYBOOK_SCORING.md` (o método técnico de scoring, reaproveitável).

---

## 0. Como usar este arquivo

Colar no primeiro chat de insights: *"Lê o PROJETO_LEAD_GENERATOR_COMPILADO.md. Este chat é para estratégia e insights; a execução (código, bases, cockpit) fica em outro chat. Quero pensar em [tema]."*

**Divisão de papéis entre os chats:**
- **Chat de execução** (original): scripts, bases, score, cockpit, correções, entregas.
- **Chat de insights** (novo): modelo de negócio, posicionamento, precificação, expansão para outros clientes, leitura dos retornos do piloto, decisões de prioridade. Sai daqui uma decisão → vira tarefa no chat de execução.

---

## 1. Aonde queremos chegar (visão)

- **Produto:** inteligência comercial B2B para empresas que vendem para quem faz comércio exterior, começando por **agentes de carga**. Não é lista fria: é conta qualificada + motivo para abordar + contato + ciclo de aprendizado.
- **Posicionamento:** *menos dados, mais inteligência por dado*. A Econodata vende "a empresa existe"; nós entregamos "a empresa provavelmente precisa do seu serviço agora, e aqui está por quê".
- **Fosso competitivo:** (1) conhecimento de comex do André; (2) verticalização em logística; (3) **ciclo fechado** — o resultado comercial do cliente recalibra o score; com meses de retorno, existe um modelo que ninguém copia.
- **Meta financeira declarada:** chegar a **~USD 5 mil/mês com pelo menos 5 clientes** (entre parceiros e compradores de base). Nesse ponto, considerar sair da CLT.
- **Expansão prevista:** vender inteligência/leads para outros agentes e outros mercados; parcerias. O irmão do André (desenvolvedor) pode entrar mais à frente para segurança e um aplicativo de extração.
- **Projeto paralelo já aberto** com o mesmo método e outro ICP: base de leads de stretch/shrink hood da Antilhas (cimento, petroquímica, plástico), em pasta e chat próprios.

---

## 2. Cliente piloto e acordo

- **Cliente:** diretora de um agente de cargas. Opera **marítimo, aéreo e rodoviário**, mais forte no **marítimo**.
- **Operação dela:** 5 vendedores, ~600 leads/mês, controle em Excel, **sem CRM** e sem follow-up da base antiga. Pretende usar **RD Station** (Marketing ou CRM ainda não confirmado).
- **Acordo (fim de set/2026):** aposta conjunta — **USD 60 por processo de contêiner 20'/40'** originado da base do André. Ele entrega listas + análises; ela devolve objeções e qualidade para refinar.
- **Lacuna do acordo:** só remunera **FCL marítimo**. Aéreo, LCL e rodoviário gerados por contas do André hoje não pagam nada a ele. Precisa de extensão (por embarque, por kg, por caminhão, ou % do lucro bruto de conta originada).
- **Proteção de atribuição:** CNPJ como chave, campo **Origem = Lead Generator** e **Data de entrega** no CRM, histórico do cockpit como prova. Regra a combinar: conta que já está na base dela não é do André (salvo reativação acordada).
- **Ideia em aberto:** o André propôs implantar CRM e campanhas de nutrição como "pré-máquina de vendas" — pode ser serviço remunerado à parte (taxa de implantação ou comissão sobre reativação).

---

## 3. O que já foi construído

### Base de contas
- Fonte: Receita Federal (dados abertos CNPJ), arquivos **Estabelecimentos 0-2** e **Empresas 0-2** processados.
- Funil: 226.481 ativos industriais → 27.626 com porte EPP/Demais → 4.250 em CNAE prioritário → **3.379 empresas** (508 Grau A · 1.036 B · 1.835 C).
- **Pendência técnica:** cobertura de Empresas de só **68%** (os arquivos de Empresas não seguem a divisão dos Estabelecimentos). Baixar **Empresas 3-9** deve levar a base para 4 mil+ empresas.

### Score (v1 → v3.1)
- v1 era achatado (45% Grau A) e não distinguia contas boas de ruins.
- **v3.1 (atual):** CNAE (cosméticos com peso reduzido) + porte por capital social + UF + bônus + **sinal de comex via MDIC** (município × produto ÷ concorrentes, rotulado como INFERÊNCIA) · porte mínimo · filtros de natureza não empresarial, falência, food service, sede no exterior · deduplicação por raiz do CNPJ · graus por percentil.
- **Validação contra revisão humana de 53 contas:** aprovadas 83,7 × descartadas 63,9; comex Alta em 18/30 aprovadas × 4/23 descartadas (no v1 eram iguais: 93,6 × 95,2).
- **Limite conhecido:** o score mede **valor (US$)**, não **volume de contêiner**. Por isso farmacêuticas dominam o topo, mas embarcam muito por aéreo/LCL (~US$ 31-35/kg). Setores com perfil de contêiner: Papel e Embalagens, Plásticos e Resinas, Petroquímico, Borracha e Pneus, Autopeças (EUA/México). Fertilizantes vai muito por rodoviário (Paraguai).

### Cockpit de prospecção (HTML offline, um arquivo por carteira)
- Lista + ficha, filtros, "Próxima conta", progresso.
- Por conta: dados da empresa, sinal comex, **perfil de carga, motivo para abordar e pergunta de abertura**, 3 links (LinkedIn empresa · Maps telefone · pessoas de comex).
- Campos de contato, status, fonte do contato (Apollo × links), comex confirmado, objeção, próxima ação.
- **Histórico** automático com exportação para Excel (prova de atribuição).
- Exportações: CSV para RD Station (layout provisório), planilha completa, arquivo de retorno (.json).
- Carteiras geradas: **Piloto Contêiner (top 50)** · Carteira 1 Contêiner (383) · Carteira 2 Farma/Vet (183) · Base completa.

### Arquitetura de papéis
Cockpit = pesquisa e qualificação · RD Station = relacionamento e funil · retorno do RD volta para a base e recalibra o score. **Integração por arquivo, não por API**, por enquanto (segurança do token, duplicidade, volume baixo).

### Arquivos principais
`expandir_base.py` (pipeline Receita completo) · `score_v3.py` · `gerar_html.py` · `gerar_excel_crm.py` · `base_v3.csv` / `base_v3_filtrados.csv` · `cockpit_*.html` · `PROMPT_MESTRE_V3.md` · `PROMPT_PILOTO_CRM.md` · `PLAYBOOK_SCORING.md`.

---

## 4. Decisões já tomadas (e por quê)

1. **Não entregar Apollo em lista fria.** Créditos do Apollo só por carteira/segmento, com insight, depois de ter a estatística e a base da diretora.
2. **Piloto começa por contêiner** — é onde ela é forte e onde a comissão existe.
3. **Uma carteira por segmento, 30-50 contas por vendedor**, não a base inteira.
4. **Dois chats:** execução aqui, insights em outro — para não sobrecarregar.
5. **Inferência é rotulada como inferência.** Nunca vender "empresa exportadora" sem prova.
6. **Primeiro o teste com a diretora, depois o enriquecimento.**

---

## 5. Pendências (estado em 15/10 — confirmar o que andou)

**Com a diretora**
- [ ] Liberar o piloto (top 50 contêiner) e combinar exportar o retorno no fim do dia.
- [ ] Qual RD Station (Marketing ou CRM) + planilha modelo de importação.
- [ ] Criar no RD os campos **CNPJ** e **Origem**.
- [ ] Amostra (20 linhas ou só cabeçalho) da **base de contatos já prospectados** e da **estatística de portos/TEUs**, com o nome do fornecedor.
- [ ] Extensão do acordo para aéreo, LCL e rodoviário.
- [ ] Regra de atribuição para contas que já estão na base dela.

**Técnico (chat de execução)**
- [ ] Empresas 3-9 → rodar `expandir_base.py` e `score_v3.py`.
- [ ] Ajustar exportação ao layout real do RD.
- [ ] Revisar 20 contas novas de Grau A; filtro de holdings ("Participações").
- [ ] Campo "Motivo do descarte" com opções fixas.
- [ ] Script de análise do histórico/retornos dos vendedores.

---

## 6. Roadmap

| Fase | Objetivo | Marco de sucesso |
|---|---|---|
| 1. Piloto | Primeira carteira na mão dos vendedores | Contatos achados, primeiras reuniões, **primeiro contêiner atribuído** |
| 2. Base 2.0 | Cruzar base da diretora (exclusão + aprendizado) e estatística de TEUs | Score v4 ordenado por **volume real de contêiner**; modal provável por conta |
| 3. Ciclo fechado | Retorno do RD recalibrando o score | Taxa de conversão por segmento/grau medida |
| 4. Produto | Replicar para outros agentes/mercados | 5 clientes · ~USD 5 mil/mês |

---

## 7. Riscos e pontos de atenção

- **Nenhum lead chegou ainda a um vendedor** (até 15/10). Toda a validação até aqui é "o score concorda com o André", não "o score gera contêiner".
- **Atribuição/comissão** sem regra escrita vira discussão.
- **Acordo só cobre FCL**; parte do valor gerado pode não remunerar.
- **Licenças de dados:** a estatística comprada pela diretora serve à prospecção dela; reusar para outros clientes provavelmente não é permitido. Dados do Global Wits da Antilhas **não** podem entrar neste projeto (licença da empresa e conflito com o acordo de 24 meses com os diretores).
- **LGPD:** nome/e-mail/telefone de decisores são dados pessoais; base legal típica em B2B é legítimo interesse; definir controlador e descadastro no RD.
- **Padrão de comportamento a vigiar:** abrir frente nova antes de validar a anterior (ferramenta à frente da validação comercial).
- **Dados no navegador:** o cockpit guarda o preenchimento no localStorage; sem exportar o retorno, perde-se trabalho.

---

## 8. Perguntas para o chat de insights

1. Qual é a **oferta comercial** para um 2º cliente: assinatura por carteira, comissão por embarque, setup + mensalidade? Como precificar sem depender só de USD 60/FCL?
2. Como **estender o acordo** com a diretora para aéreo, LCL e rodoviário de forma simples e defensável?
3. Qual o **ICP do 2º cliente** (outro agente de carga? despachante? trading? seguradora de carga?) e o que muda no score?
4. Que **métricas do piloto** provam valor rápido o bastante para vender o próximo cliente (ex.: reuniões por 50 contas, custo por contato, tempo até a 1ª cotação)?
5. Quando vale **pagar dados** (Apollo, base de BL/TEU própria) versus continuar com fontes públicas?
6. Como transformar o **ciclo fechado** (retorno → score) em argumento de venda e em barreira de entrada?
7. Qual o caminho realista até **USD 5 mil/mês e 5 clientes**, e em que ordem?
8. O que delegar ao irmão (dev) e quando: app, segurança, API com o CRM?
