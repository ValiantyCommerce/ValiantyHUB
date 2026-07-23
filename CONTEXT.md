# Contexto do projeto - DRE Automatizado Mercado Livre

> Leia este arquivo no início de qualquer nova conversa sobre este projeto.
> Ele resume decisões, descobertas e o estado atual pra não repetir trabalho
> já feito (principalmente investigações que exigiram dados reais da API).

## Regra fixa: acentuação e ortografia (obrigatória, definida 22/07/2026)

**Todo texto em português no projeto usa acentuação e ç corretos - nunca
texto "sem acento" tipo "nao", "voce", "comissao", "precificacao".** Vale
pra qualquer string visível ao usuário (labels, títulos, mensagens de erro/
aviso, texto de botão, placeholder, e-mail enviado, conteúdo exportado em
Excel/CSV/PDF) e também pra comentários/docstrings do código daqui pra
frente. Motivo: revisão feita em 22/07/2026 encontrou esse padrão espalhado
por `app/labels.py`, várias rotas HTML legadas (`orders.py`,
`dashboard_routes.py`, `custo_fixo_routes.py`, `conciliacao_routes.py`,
`auth.py`, `erp.py`, `main.py`), `app/custo_fixo.py` (categorias/ajuda do
formulário), `app/precificacao.py`, `app/export_service.py` e praticamente
todas as páginas/componentes do HUB em `web/` - tudo corrigido nessa
revisão. Esse texto sem acento vinha do próprio Claude escrevendo em
ambientes que historicamente tiveram problema de encoding com sessões
anteriores; a partir de agora, sempre escrever com acentuação completa
(á, à, â, ã, é, ê, í, ó, ô, õ, ú, ç), inclusive em textos novos.

## Calculadora de Precificação - 22/07/2026 (nova feature, `/precificacao`)

Pedido do usuario: uma ferramenta pra decidir o preco de venda de um
produto (novo ou ja cadastrado) no Mercado Livre ANTES de publicar ou
reajustar um anuncio - diferente do DRE (que reconstroi o resultado de um
pedido ja acontecido), aqui tudo e simulado, sem integracao com o ERP
(o produto pode nem ter SKU ainda). Mostra o resultado lado a lado no
anuncio Classico e no Premium.

**Formula** (mesma logica algebrica do DRE, generalizada pros 2 modos de
calculo): custos fixos em R$ (Frete + Custo do Produto × Kit + Embalagem +
Custo Operacional se em R$) e deducoes percentuais sobre o preco (Comissao
+ Imposto + Custo Operacional se em %).

- **Modo A (Preco → Margem)**: dado o Preco de Venda, calcula
  Lucro/Margem%/Markup%/ROI-Lucro%.
- **Modo B (Margem-alvo → Preco)**: dado o Lucro Desejado (R$ ou %),
  resolve o preco MINIMO necessario. Salvaguarda (mesmo principio do ponto
  de equilibrio da Etapa 8): se a soma de comissao+imposto+custo
  operacional%(+margem desejada%) passar de 100% da receita, a meta e
  matematicamente impossivel - mostra um aviso claro em vez de um preco
  quebrado/negativo, nunca inventa um numero.
- **Prioridade quando os 2 vem preenchidos**: Preco de Venda vence
  (comporta-se como Modo A); o Lucro Desejado vira so uma referencia
  visual (`meta_referencia` no JSON - mostra se a margem/lucro resultante
  bateu ou ficou abaixo da meta, sem derivar o preco a partir dela).
- **Investimento (base do ROI-Lucro)** = Custo do Produto (× kit) +
  Embalagem - NAO inclui frete nem comissao. Confirmado batendo
  EXATAMENTE com o caso de teste numerico fornecido pelo usuario (preco
  R$30, custo R$12, frete R$5,65, comissao 12%/17% → lucro R$8,75/R$7,25,
  ROI +72,92%/+60,42%).
- **Markup% e sobre o CUSTO, Margem% e sobre o PRECO** - mantidos
  separados na tela de proposito, pra nao confundir os 2 conceitos.
- Reaproveita `dre.classify_margem()` (mesma escala ja usada em todo o
  HUB: ≥12,01% saudavel, 8-12% atencao, <8% critica) - nao inventa uma
  escala nova.

**Implementado**:
- `app/precificacao.py` (novo): toda a logica pura de calculo
  (`calcular_precificacao`, Modo A/B, salvaguarda de meta inviavel) +
  `buscar_comissao_mlb`/`extrair_mlb_id` (integracao com a API do ML, ver
  pendencia abaixo).
- `app/precificacao_routes.py` (novo): `GET /api/precificacao` (historico),
  `POST /api/precificacao` (calcula + salva + devolve historico
  atualizado, mesmo padrao PRG-like de `POST /api/custo-fixo`),
  `GET /api/precificacao/mlb-info` (busca comissao sugerida a partir de um
  link/MLB). So JSON, sem versao HTML - mesmo padrao dos modulos mais
  recentes (`dre-mensal`).
- `app/ml_client.py`: 2 funcoes novas, `get_item(item_id)` (GET
  /items/{id}, pra descobrir category_id e o preco atual do anuncio) e
  `get_listing_prices(price, category_id)` (GET /sites/MLB/listing_prices
  - ver pendencia 1 abaixo, hipotese nao confirmada).
- `app/storage.py`: tabela nova `precificacoes` (`CREATE TABLE IF NOT
  EXISTS`, nao mexe em nenhuma tabela existente) - cada simulacao
  calculada vira uma linha nova (diferente de `custos_fixos`/
  `metas_mensais`, que sao 1 registro editavel por mes; aqui e um
  historico de simulacoes pontuais, guarda inputs completos + os 2
  resultados como JSON). Funcoes `save_precificacao`/`list_precificacoes`.
- `app/main.py`: registra `precificacao_router`.
- Frontend: `web/app/precificacao/page.tsx` + `error.tsx` (novo modulo do
  HUB, grupo "financeiro", posicionado logo apos Custo Fixo - e outra
  ferramenta de "decidir antes de vender", mesmo espirito). Formulario
  completo com toggles R$/% (Custo Operacional, Lucro Desejado), busca de
  comissao por MLB, 2 cards de resultado lado a lado (Classico/Premium,
  reaproveitando `<MargemBadge>`), toggle "Supermercado (Full Super)" so
  informativo (ver pendencia 2), e tabela de historico. `web/lib/types.ts`
  ganhou os tipos `Precificacao*`; `web/lib/modules-registry.ts` e
  `web/components/shell/module-icon.tsx` (icone `Tag`) atualizados.

**Testado no sandbox (22/07/2026)**:
- Caso de teste numerico do usuario bate EXATAMENTE (comissao R$3,60/
  R$5,10, lucro R$8,75/R$7,25, margem 29,17%/24,17%, ROI +72,92%/+60,42%
  pro Classico/Premium).
- Modo B (lucro desejado em % e em R$) resolve um preco que, recalculado
  pelo Modo A, bate com o mesmo resultado (~R$30,00) - conferido nos 2
  formatos.
- Salvaguarda de meta inviavel (soma de percentuais >= 100%) devolve aviso
  em vez de preco quebrado/negativo.
- Kit (Qtd) > 1 multiplica corretamente o custo do produto e a base do
  ROI.
- Preco de Venda + Lucro Desejado preenchidos ao mesmo tempo: Preco de
  Venda prevalece, `meta_referencia` mostra corretamente se bateu ou nao a
  meta.
- `extrair_mlb_id` reconhece link completo, MLB com/sem hifen.
- Rotas FastAPI testadas via `TestClient` com `app/ml_client.py` mockado
  (`get_item`/`get_listing_prices`): `POST /api/precificacao` calcula,
  persiste e devolve historico acumulando corretamente; `GET
  /api/precificacao/mlb-info` extrai comissao Classico/Premium da resposta
  mockada e trata sem quebrar quando o item nao tem `category_id`.
- Frontend: `tsc --noEmit` limpo (sem erro de TypeScript) - `node_modules`
  ja existia no ambiente desta sessao, entao esse typecheck rodou de
  verdade (diferente de sessoes anteriores, que so validaram por leitura
  de codigo). `next build`/`npm run dev` real (renderizacao no navegador)
  **nao** rodou nesta sessao.

**Pendencias explicitas (fica para o usuario confirmar)**:

1. **Endpoint de comissao por categoria (API do ML) - hipotese NAO
   confirmada com dado real.** Implementado com base em: `GET
   /items/{MLB_ID}` pra achar `category_id` e o preco atual do anuncio, e
   `GET /sites/MLB/listing_prices?price=&category_id=` pra achar as taxas
   de Classico (`gold_special`)/Premium (`gold_pro`) via campo
   `sale_fee_amount` (convertido pra % aqui, dividindo pelo preco). O
   sandbox de testes nao tem acesso a internet publica, entao so foi
   testado com resposta MOCKADA. **Proximo passo**: o usuario colar um MLB
   real (de um anuncio proprio) na tela `/precificacao` com o backend
   rodando local e conferir se as comissoes pre-preenchidas batem com o
   que o Mercado Livre realmente cobra naquele anuncio - se o formato da
   resposta real for diferente do hipotetico, `precificacao.
   buscar_comissao_mlb` (app/precificacao.py) e o unico lugar que precisa
   de ajuste. Os campos de % continuam editaveis manualmente mesmo se essa
   integracao nunca for confirmada.
2. **Regra de taxas do "Supermercado (Full Super)" - NAO definida, por
   falta de informacao de negocio (nao e decisao de codigo).** O toggle na
   tela e 100% informativo: quando ligado, so mostra um aviso com link pra
   Central de Vendedores do Mercado Livre (`vendedores.mercadolivre.com.br`
   - link generico, pagina especifica sobre Full Super nao foi confirmada)
   - nenhum calculo de comissao/margem muda com ele ligado. Quando o
   usuario souber como as taxas do Full Super funcionam na pratica
   (percentual diferente? Only algumas categorias? Custo extra de
   armazenagem?), essa regra precisa ser perguntada/confirmada antes de
   implementar - nao deve ser adivinhada.

## Sincronizacao em background (separar leitura da API) - 21/07/2026

Problema relatado pelo usuario: `/orders`, `/repasses` e `/api/orders`
buscavam da API do ML **a cada carregamento de pagina**, pedido por
pedido, em serie (`get_order`/`get_shipment_costs`/`get_shipment`/
`get_payment`) - com muitos pedidos isso deixava as telas lentas. O padrao
"stale-while-revalidate" que ja existia no HUB (Next.js, ver
ARCHITECTURE.md) ajudava a nao travar a 1a renderizacao, mas ainda
disparava uma sincronizacao real e SERIAL a cada vez que uma tela era
aberta - nao resolvia o problema na raiz.

**Decisoes tomadas com o usuario antes de implementar (21/07/2026):**
1. Sincronizacao automatica **a cada 5 minutos**, alem do botao "Atualizar
   agora" sob demanda.
2. Se a tela for aberta enquanto uma sincronizacao ja esta rodando: mostra
   o dado do banco (pode estar levemente desatualizado) **sem travar** -
   nunca espera a sincronizacao terminar.
3. O auto-refresh de 60s que ja existia em `/orders` e `/dashboard` passou
   a **so reler o banco local** (sem gastar API a cada 60s).

Rate limit oficial da API do Mercado Livre pesquisado antes de definir a
concorrencia: **1500 requisicoes/minuto por vendedor**
(developer.me.com.br/en/guides/ratelimit) - usamos no maximo 8 pedidos
processados em paralelo por sincronizacao (`sync_service.SYNC_CONCURRENCY`),
bem abaixo do limite mesmo com dezenas de pedidos pendentes de uma vez.

**O que mudou:**
1. **`app/ml_client.py`**: versoes assincronas das chamadas usadas na
   sincronizacao (`async_get_shipment_costs`, `async_get_shipment`,
   `async_get_shipment_lead_time`, `async_get_payment`), usando
   `httpx.AsyncClient`. As versoes sincronas originais continuam existindo
   e sendo usadas pelas rotas de debug e pela sincronizacao manual de 1
   pedido so em `/repasses/{id}?sync=1`.
2. **`app/dre.py`**: `extract_order_financials_async()` - mesma formula/
   regras de calculo de `extract_order_financials` (NADA da logica de
   negocio mudou), so decide COMO buscar os dados que faltam:
   - Busca `shipment_costs` e `shipment` em paralelo (`asyncio.gather`)
     em vez de sequencial.
   - Busca os pagamentos de um pedido (quando ha mais de 1 payment_id) em
     paralelo.
   - **Cache mais agressivo** (decisao de infraestrutura, nao de calculo):
     se o pedido ja tem `lucro_liquido` calculado e `frete` sem erro no
     registro salvo, reaproveita frete/compensacao_flex/is_flex/
     logistic_type do banco **sem nenhuma chamada de API** (esses valores
     nao mudam depois que o pedido foi pago e o frete calculado). A regra
     que ja existia (nao rebuscar pagamento quando `money_release_status
     == "released"`) foi mantida. Resultado: um pedido 100% resolvido
     (dinheiro liberado, frete conhecido) **nao gasta nenhuma chamada de
     API** numa sincronizacao futura - so pedidos novos ou ainda `pending`
     entram na fila.
3. **`app/sync_service.py`** (novo modulo): orquestra a sincronizacao -
   busca `get_me`/`search_orders` (2 chamadas, continuam sincronas, rodam
   numa thread separada via `asyncio.to_thread` pra nao bloquear o event
   loop), depois processa os pedidos em paralelo (semaforo de 8) usando
   `extract_order_financials_async`. Um `asyncio.Lock` garante que nunca
   ha 2 sincronizacoes rodando ao mesmo tempo (rotina automatica + clique
   manual batendo juntos, por exemplo) - se ja houver uma rodando, so
   devolve o status da que ja esta em andamento, sem empilhar. Loop
   `background_sync_loop()` roda pra sempre (criado no `startup` do
   FastAPI via `asyncio.create_task`), sincronizando a cada 5 min.
4. **`app/storage.py`**: tabela nova `sync_state` (1 linha, `id=1`) -
   guarda `last_sync_at`, `last_sync_ok`, `last_error`, `last_count`,
   `last_duration_ms`. Persistido no banco (nao em memoria) pra sobreviver
   a restarts do processo (inclusive `--reload`).
5. **`app/main.py`**: registra o loop de background no `startup`, mais 3
   rotas novas: `POST /api/sync` (dispara e ESPERA uma sincronizacao real
   terminar - usada pelo botao "Atualizar agora"; se ja houver uma
   rodando, so devolve o status dela), `GET /api/sync/status` (status
   atual, nunca chama API), `GET /sync?next=<url>` (versao "link
   clicavel" do botao pras paginas HTML antigas, sincroniza e redireciona
   de volta).
6. **`app/orders.py`, `app/dashboard_routes.py`, `app/conciliacao_routes.py`**:
   `/orders`, `/api/orders`, `/dashboard`, `/api/dashboard`,
   `/api/lobby-kpis`, `/repasses`, `/api/repasses` **NUNCA MAIS chamam a
   API do ML** - so leem do banco local (`storage.list_orders_dre` /
   `storage.list_repasses*` / agregacoes do dashboard, todas ja existiam).
   Os parametros `sync=` antigos continuam aceitos nessas rotas (pra nao
   quebrar links/chamadas antigas), mas sao ignorados. `/repasses/{id}`
   com `?sync=1` (sincronizar 1 pedido especifico manualmente) continua
   funcionando como antes - e uma acao explicita de 1 pedido so, nao a
   listagem em massa que motivou essa mudanca.
7. **Nova funcao `orders.py::_row_to_dre()`**: converte uma linha do banco
   de volta pro mesmo formato de dict que `extract_order_financials()`
   sempre devolveu, pra renderizacao (HTML e JSON) nao precisar saber se o
   dado veio da API ou do banco. **Limitacao conhecida**: a mensagem exata
   de erro de frete (`frete_erro`) nao e persistida no banco (so o valor
   de `frete`, que fica `None` se deu erro) - se o frete ainda nao foi
   calculado, a tela mostra um aviso generico em vez do erro exato que a
   API retornou. Nao afeta nenhum calculo, so o texto exibido nesse caso
   raro.
8. **`web/lib/use-sync-status.ts`** (novo hook) + **`web/components/shared/
   sync-status-banner.tsx`** (novo componente): substituem o padrao antigo
   `syncFlag`/`syncing` que existia em `dre/page.tsx`, `dashboard/page.tsx`
   e `repasse-ml/page.tsx` (cada pagina disparava sua propria "1a
   sincronizacao real" via `sync=1` na montagem - isso deixou de fazer
   sentido porque o backend agora ignora esse parametro). O hook consulta
   `GET /api/sync/status` (polling a cada 15s) e expoe `triggerSync()`
   (chama `POST /api/sync`) pro botao "Atualizar agora" de cada pagina.

**Testado no sandbox (dados sinteticos, sem rede real, 21/07/2026):**
- `sync_service.sync_recent_orders()`: pedido ja `released` com frete
  resolvido gerou **zero chamadas de API** numa sincronizacao nova; pedido
  novo/pendente gerou exatamente 1 chamada de cada
  (`shipment_costs`/`shipment`/`payment`/`lead_time`); formula do
  `lucro_liquido` do pedido processado via `extract_order_financials_async`
  bate exatamente com o calculo manual (mesma formula de sempre). 2
  sincronizacoes disparadas ao mesmo tempo (`asyncio.gather`) nao rodam em
  paralelo - a 2a bate no lock e devolve o status da 1a, sem duplicar
  chamadas.
- Todas as rotas de leitura (`/orders`, `/api/orders`, `/dashboard`,
  `/api/dashboard`, `/api/lobby-kpis`, `/repasses`, `/api/repasses`)
  testadas via `TestClient` do FastAPI com **todas** as funcoes de API do
  ML mockadas pra levantar excecao se chamadas (`ml_client.get_me`,
  `search_orders`, `get_order`, `get_shipment*`, `get_payment` e as
  versoes `async_*`) - nenhuma rota disparou nenhuma chamada, confirmando
  que a separacao leitura/sincronizacao esta completa.
- `POST /api/sync` e `GET /api/sync/status` testados end-to-end (incluindo
  o startup do FastAPI criando o loop de background) com `TestClient`.
- Migracao do banco (`sync_state` nova via `CREATE TABLE IF NOT EXISTS`)
  nao mexe em nenhuma tabela existente, mesmo padrao ja usado nas etapas
  anteriores.

**Ainda NAO confirmado com dados reais do usuario** - falta rodar local
(`uvicorn app.main:app --reload` + `npm run dev` na pasta `web/`) e
conferir: (1) a pagina abre visivelmente mais rapida; (2) o texto
"Dados sincronizados ha X min" aparece corretamente e atualiza sozinho;
(3) o botao "Atualizar agora"/"Sincronizar agora" funciona de ponta a
ponta contra a API real do ML; (4) a sincronizacao automatica a cada 5 min
realmente atualiza o banco sozinha em segundo plano (dá pra conferir
olhando `GET /api/sync/status` foi mudando a cada 5 min sem nenhuma acao
manual); (5) `npm run build`/`npm run dev` no `web/` compila sem erro de
TypeScript com os arquivos novos (`use-sync-status.ts`,
`sync-status-banner.tsx`) - o ambiente sandbox nao conseguiu rodar
`npm install` nessa sessao (mesma limitacao ja documentada em
ARCHITECTURE.md), entao o frontend so foi validado por leitura de codigo,
nao por build real.

## Reembolso parcial no lucro_liquido - 21/07/2026 (Item 1 do modulo financeiro)

Pendencia registrada desde a Etapa 7 (`valor_reembolsado` era capturado
mas nao afetava o `lucro_liquido`). Decisao de negocio pedida ao usuario;
ele delegou pra eu decidir "visando coerencia financeira".

**Decisao tomada**: o reembolso e descontado **direto do lucro_liquido,
real a real** (dedução simples, nao proporcional aos outros componentes).
Motivo: e a interpretacao contabil padrao de uma "Devolucao/Reembolso"
como linha de deducao no DRE (Receita Bruta → Deducoes → Lucro Liquido -
exatamente o formato que o usuario pediu no item 2 da lista), e evita
inventar uma regra de recalculo proporcional de comissao/frete/imposto
sobre a parte reembolsada sem ter um caso real confirmado de como o
Mercado Livre trata isso. **Simplificacoes conhecidas, registradas aqui
pra revisao quando aparecer o 1o reembolso parcial real:**
1. Nao foi confirmado se o ML devolve uma fracao da comissao (`sale_fee`)
   quando ha reembolso parcial - se devolver, o `comissao_ml` do pedido
   ficaria levemente superestimado nesses casos (o sistema continua
   descontando a comissao cheia, mais o reembolso). So um caso real vai
   confirmar isso.
2. O `imposto` continua calculado sobre a `receita_bruta` original (antes
   do reembolso) - nao foi recalculado sobre a receita liquida de
   devolucao. Fica registrado como ponto em aberto pro item 6 da lista
   (revisao do tratamento do imposto/Simples Nacional).

**O que mudou:**
1. **`app/dre.py`** (`extract_order_financials` e `extract_order_financials_async`,
   as 2 versoes mantidas identicas): `lucro_liquido = subtotal_sem_imposto -
   imposto - valor_reembolsado`. `margem_liquida_pct` automaticamente reflete
   a reducao (e `lucro_liquido / receita_bruta`, sem mudanca de formula).
2. **`app/orders.py`**: novo componente `"reembolso"` no seletor "o que
   compoe a margem exibida" (`COMPONENTES_MARGEM`), adicionado tambem ao
   `COMPONENTES_DEFAULT` (senao a selecao padrao pararia de reproduzir o
   `lucro_liquido` oficial, quebrando o invariante ja validado na Etapa 8).
   Nova coluna "Reembolso" na tabela de `/orders` (HTML e React).
3. **`app/dashboard.py`** (`_composicao_from_rows`) e
   **`app/dashboard_routes.py`** (`_grafico_composicao`): o grafico "Para
   onde vai o meu dinheiro" ganhou 2 baldes novos, "Taxas MP extra" e
   "Reembolsos", pra continuar batendo EXATAMENTE com a receita bruta.
   **Bug pre-existente corrigido de graça nesse processo**: "Taxas MP
   extra" (Etapa 7) ja vinha sendo descontado do `lucro_liquido` desde
   19/07/2026, mas nunca tinha ganhado um balde proprio nesse grafico -
   ou seja, a soma dos baldes ja estava tecnicamente errada (faltava
   `taxas_mp_extra`) sempre que havia taxa extra do MP, so ninguem tinha
   reconferido o invariante depois da Etapa 7. Corrigido junto.
4. **`app/conciliacao_routes.py`**: linha "Reembolso ao comprador" nova na
   tabela "Composicao do DRE" de `/repasses/{order_id}`.
5. **Frontend**: `web/lib/types.ts` (`ComposicaoFinanceira` ganhou
   `taxas_mp_extra`/`reembolsos`; `OrderDre` ganhou `valor_reembolsado`),
   `web/lib/chart-colors.ts` (2 cores novas), `web/components/dashboard/
   charts.tsx` (`ComposicaoChart` com as 2 barras novas),
   `web/app/dre/page.tsx` (coluna "Reembolso" na tabela).

**Testado no sandbox (dados sinteticos, sem rede real, 21/07/2026):**
pedido sintetico com reembolso parcial de R$ 20 (payment mockado com
`transaction_amount_refunded: 20.0`) - `lucro_liquido` bate exatamente com
o calculo manual (`receita - comissao - frete - custo - taxas_mp_extra -
imposto - reembolso`); a soma dos baldes do grafico de composicao
(`comissao + frete_liquido + custo_produto + taxas_mp_extra + reembolsos +
imposto + lucro_liquido`) bate EXATAMENTE com a receita bruta; a selecao
padrao do seletor de margem em `/orders` continua reproduzindo
exatamente o `lucro_liquido` oficial com o componente `reembolso` incluido.
Rotas de leitura continuam sem chamar a API do ML (reconferido depois
dessa mudanca).

**Ainda NAO confirmado com dados reais** - falta aparecer um pedido real
com reembolso parcial (ou o usuario simular um) pra conferir se o
`lucro_liquido` reduzido faz sentido pro negocio, e se as 2 simplificacoes
conhecidas acima (comissao nao ajustada, imposto nao recalculado) precisam
de correcao depois de ver um caso real.

## DRE consolidado mensal - 21/07/2026 (Item 2 do modulo financeiro)

Pedido do usuario: uma visao de "DRE do mes" no formato contabil (Receita
Bruta → Deduções → Lucro Líquido), consolidando o periodo, pra virar a
ponte entre o operacional (DRE por pedido, ja existente) e o gerencial.

**Decisoes tomadas com o usuario antes de implementar (21/07/2026):**
1. **Inclui o Custo Fixo do mes como dedução final** - o relatorio mostra
   2 linhas de lucro: "Lucro Operacional" (soma do `lucro_liquido` de cada
   pedido pago do mes, sem custo fixo - mesma formula ja validada por
   pedido) e "Lucro Liquido Final" (Lucro Operacional − Custo Fixo Total
   do mes, ja cadastrado em `/custo-fixo`).
2. **Periodo = mes calendario**, com navegacao anterior/proximo (mesmo
   padrao ja usado em `/custo-fixo`), nao os periodos rolantes do
   dashboard (7d/30d/6m/1a).
3. **Modulo novo no HUB** (`/dre-mensal`), no grupo Financeiro, ao lado de
   Custo Fixo/DRE/Dashboard/Repasse ML - nao um bloco dentro do Dashboard
   existente.

**O que mudou:**
1. **`app/dashboard.py`**: nova funcao `get_composicao_do_mes_estrito(mes)`
   - diferente de `get_dados_do_mes` (usada pelo rateio de custo fixo, que
   cai pro historico completo se o mes nao tiver vendas, de proposito, pra
   nao travar aquele calculo), esta NUNCA usa fallback: um relatorio
   formal de "DRE de Julho/2026" nao pode silenciosamente mostrar dado de
   outro mes. Reaproveita `_composicao_from_rows` (mesma funcao usada no
   grafico "Para onde vai o meu dinheiro" do Dashboard, ja com os baldes
   de `taxas_mp_extra`/`reembolsos` da mudanca anterior).
2. **`app/dre_mensal_routes.py`** (novo arquivo): rota
   `GET /api/dre-mensal?mes=YYYY-MM`. So endpoint JSON, sem versao HTML -
   o modulo mora direto no HUB (Next.js), seguindo o padrao dos modulos
   mais recentes. Reaproveita `dashboard.get_composicao_do_mes_estrito`,
   `dashboard.custo_fixo_do_mes_com_fallback` e os helpers de navegacao de
   mes que ja existiam em `custo_fixo_routes.py` (`_mes_atual`,
   `_somar_mes`, `_label_mes`) - nao duplica nenhuma logica.
3. **Custo fixo do mes**: usa `custo_fixo_do_mes_com_fallback` (o mesmo
   fallback que `/custo-fixo` ja usa pro FORMULARIO de custo fixo em si -
   pega o ultimo mes cadastrado se o mes pedido ainda nao tiver nada). O
   relatorio deixa isso visivel (`custo_fixo_e_fallback`,
   `custo_fixo_mes_usado`) em vez de esconder que o numero e uma
   aproximacao.
4. **Frontend**: `web/app/dre-mensal/page.tsx` (pagina nova - tabela DRE
   com as linhas Receita Bruta/deducoes/Lucro Operacional/Custo
   Fixo/Lucro Liquido Final, seletor de mes, badges de margem
   reaproveitando `<MargemBadge>`), `web/lib/types.ts`
   (`DreMensalResponse`/`DreMensalLinhas`), registrado em
   `web/lib/modules-registry.ts` (slug `dre-mensal`, icone `Scale` -
   ja estava importado em `module-icon.tsx` sem uso).

**Testado no sandbox (dados sinteticos, sem rede real, 21/07/2026):** 2
pedidos sinteticos em Julho/2026 (receita R$ 100 e R$ 200) + custo fixo de
R$ 500 cadastrado pro mesmo mes - `GET /api/dre-mensal?mes=2026-07` bate
exatamente com o calculo manual (Lucro Operacional = R$ 205,00; Lucro
Liquido Final = R$ 205,00 − R$ 500,00 = -R$ 295,00, incluindo margem
negativa formatada corretamente). Mes sem nenhuma venda nem custo fixo
cadastrado (`2020-01`) devolve `tem_vendas_no_mes: false` e receita
zerada, sem quebrar (200 OK) - confirma que NAO usa o fallback de
historico (diferente de `/custo-fixo`). Rotas de leitura seguem sem
chamar a API do ML.

**Ainda NAO confirmado com dados reais** - falta o usuario rodar local
(`npm run dev`) e conferir se os numeros do mes atual fazem sentido
comparados ao que ele ja vinha calculando manualmente, e se a decisao de
incluir o custo fixo (chegando no Lucro Liquido Final negativo em meses
de custo fixo alto e poucas vendas) reflete a realidade do negocio dele.
Mesma ressalva do resto do frontend: `npm run build` nao rodou nesta
sessao (limitacao do sandbox, ver ARCHITECTURE.md).

## Comparação MoM/YoY + Metas - 21/07/2026 (Item 3 do módulo financeiro)

Pedido do usuário: o dashboard mostra o estado atual mas não "cresceu/caiu
vs período anterior" nem meta x realizado.

**Decisões tomadas com o usuário antes de implementar (21/07/2026):**
1. **Métricas com meta cadastrável**: Receita Bruta e Lucro Líquido Final
   (as 2 linhas mais usadas do DRE Mensal).
2. **Onde aparece**: nos DOIS lugares - dentro do módulo `/dre-mensal`
   (visão completa: formulário de meta + comparação MoM/YoY detalhada) E
   um card resumido dentro do `/dashboard` (decisão explícita do usuário,
   diferente da minha sugestão inicial de só um lugar). Os dois consomem o
   MESMO endpoint (`/api/dre-mensal` do mês atual) - o cálculo mora só no
   backend, o Dashboard não duplica lógica nenhuma, só renderiza de novo.
3. **MoM + YoY desde já** (não só MoM) - mesmo sabendo que o YoY ainda não
   tem dado real (o histórico do sistema começou em 2026) - decisão
   explícita do usuário de implementar os 2 agora; o YoY aparece "sem
   dado" até completar 12+ meses de operação.

**O que mudou:**
1. **`app/storage.py`**: tabela nova `metas_mensais` (`mes_referencia`
   como chave primária, `meta_receita_bruta`, `meta_lucro_liquido_final`),
   mesmo padrão de `custos_fixos` (1 registro por mês, editável, não apaga
   histórico). Funções `save_meta_mensal`/`get_meta_mensal`/
   `get_meta_mensal_mais_recente` (fallback pro último mês cadastrado, pra
   pré-preencher o formulário).
2. **`app/dashboard.py`**: refatorado - `get_dre_mensal(mes)` virou a
   função núcleo reaproveitada tanto pelo mês selecionado quanto pelos
   meses de comparação (MoM = mês - 1, YoY = mês - 12), evitando duplicar
   a fórmula do DRE mensal 3 vezes. `variacao_pct()` (wrapper público de
   `_variacao_pct`, já usada nos KPIs do lobby) calcula a variação % entre
   2 valores, `None` quando não há base de comparação.
3. **`app/dre_mensal_routes.py`**: `GET /api/dre-mensal` agora também
   devolve `comparacao_mom`, `comparacao_yoy` (mês comparado, se tem
   dados, receita/lucro do período e variação %) e `meta`/
   `realizado_vs_meta` (meta cadastrada, origem - salva/fallback/vazia - e
   % da meta atingido). Novo endpoint `POST /api/dre-mensal/meta` salva a
   meta de um mês e devolve a mesma resposta atualizada (mesmo padrão
   PRG-like de `/api/custo-fixo`).
4. **Frontend**: `web/lib/types.ts` (`DreMensalComparacao`/`DreMensalMeta`/
   `DreMensalRealizadoVsMeta`), `web/components/shared/variacao-badge.tsx`
   (novo componente compartilhado - seta verde/vermelha de variação %,
   usado nos 2 lugares), `web/app/dre-mensal/page.tsx` (cards novos
   "Comparação com outros períodos" e "Meta do mês", com formulário
   editável), `web/app/dashboard/page.tsx` (card novo "Resumo do mês" no
   topo, buscando `/api/dre-mensal` do mês atual além do `/api/dashboard`
   de sempre).

**Testado no sandbox (dados sintéticos, sem rede real, 21/07/2026):**
pedidos sintéticos em Julho/2026 (receita R$ 300), Junho/2026 (R$ 200) e
Julho/2025 (R$ 100), com custo fixo de R$ 100 cadastrado nos 3 meses -
MoM bate exatamente (300 vs 200 = +50%), YoY bate exatamente (300 vs 100
= +200%), meta de R$ 250 de receita cadastrada via `POST /api/dre-mensal/
meta` mostra corretamente 120% atingido. Mês sem nenhum histórico de
comparação (`2019-01`) devolve `tem_dados: false`/`variacao_*_pct: null`
em vez de quebrar ou mostrar uma variação inventada. Rotas de leitura
continuam sem chamar a API do ML.

**Ainda NÃO confirmado com dados reais** - falta o usuário cadastrar
metas reais em `/dre-mensal`, rodar local e conferir se a comparação
MoM (e o YoY, quando já tiver 1 ano de histórico) fazem sentido, e se o
card "Resumo do mês" no Dashboard não polui a tela (é a primeira vez que
o Dashboard mistura dados de janela rolante - 7d/30d/6m/1a - com dado de
mês calendário fechado; vale o usuário opinar se isso ficou claro
visualmente). Mesma ressalva do restante do frontend: `npm run build`
não rodou nesta sessão.

## Correções no módulo de Metas (item 3) - 21/07/2026, mesmo dia

O usuário rodou local (`npm run dev`) e reportou 2 problemas na tela
"Meta de Jul/2026":

1. **Bug de UI**: os campos numéricos de meta mostravam um "0" fixo que
   não dava pra apagar - digitar "1000" virava "01000" em vez de
   substituir. Causa: o input ficava controlado direto por um `number`
   que começava em `0` (`value={metaReceita}` com `Number(e.target.value)`
   a cada tecla) - padrão problemático em campo numérico controlado.
   **Corrigido**: os 2 campos de meta em `web/app/dre-mensal/page.tsx`
   agora guardam o valor digitado como STRING solta (`numToInput`/
   `inputToNum`), sem forçar `Number()` a cada tecla - o campo fica vazio
   de verdade (não "0") até o usuário digitar algo, e só converte pra
   número no momento de salvar. O mesmo padrão de campo numérico
   controlado existia em `web/app/custo-fixo/page.tsx` - **corrigido
   também**, ver seção "Correção do mesmo bug de input em `/custo-fixo`"
   logo abaixo.
2. **Decisão de negócio corrigida**: a meta de lucro deve ser em **% de
   margem líquida final**, não em R$ absoluto (comparar R$ de lucro entre
   meses de faturamento bem diferente não fazia sentido pro usuário - %
   de margem é o que ele realmente acompanha mês a mês). Mudança:
   - `app/storage.py`: coluna `metas_mensais.meta_lucro_liquido_final`
     (R$) trocada por `meta_margem_liquida_pct` (%). Migração defensiva
     via `ALTER TABLE ADD COLUMN` (testada simulando um banco "antigo"
     com a coluna anterior - preserva a linha existente, coluna nova fica
     `NULL` até o usuário recadastrar).
   - `app/dre_mensal_routes.py`: `realizado_vs_meta` trocou
     `lucro_pct`/`lucro_atingido` (R$) por `margem_diferenca_pp`
     (diferença em pontos percentuais entre a margem realizada e a meta)
     e `margem_atingida`.
   - Frontend: campo "Meta de Lucro Líquido Final (R$)" virou "Meta de
     Margem Líquida Final (%)" em `/dre-mensal`; card "Resumo do mês" no
     `/dashboard` também atualizado (mostra a margem realizada + diferença
     em p.p. vs a meta, em vez de "% da meta em R$ atingido").

**Testado no sandbox**: `POST /api/dre-mensal/meta` com
`meta_margem_liquida_pct: 20.0` calcula `margem_diferenca_pp` e
`margem_atingida` corretamente; migração de um banco simulado com o
schema antigo preserva a linha existente e permite salvar a meta nova sem
quebrar. **Ainda falta o usuário reconferir visualmente rodando local**
que os 2 campos aceitam digitação livre agora (inclusive apagar tudo) e
que a meta em % faz mais sentido pro fluxo dele.

## Correção do mesmo bug de input em `/custo-fixo` - 21/07/2026, mesmo dia

O usuário confirmou ("Pode arrumar sim do custo fixo") aplicar a mesma
correção do bug do "0 preso" (ver seção anterior) na calculadora de custo
fixo, que tinha o mesmo padrão problemático (campos numéricos controlados
direto por `number`, começando em `0`).

- Extraído `numToInput`/`inputToNum` (antes só locais em
  `dre-mensal/page.tsx`) pro utilitário compartilhado
  `web/lib/number-input.ts`, e `dre-mensal/page.tsx` passou a importar de
  lá em vez de duas cópias locais.
- `web/app/custo-fixo/page.tsx`: os estados `categorias`/`extras`
  (numéricos) viraram `categoriasInput`/`extrasInput` (strings soltas).
  Os inputs dos gastos fixos predefinidos e da linha "outros gastos
  fixos" agora aceitam digitação livre (inclusive apagar tudo) e só
  convertem pra número (`inputToNum(...) ?? 0`) no momento de montar o
  payload do `POST /api/custo-fixo`. Nenhuma mudança de backend, rota ou
  regra de cálculo - é puramente correção de UI.

**Testado**: revisão de código completa (leitura integral do arquivo
pós-edição) confirmando que não sobrou nenhuma referência aos estados
antigos e que os bindings JSX batem com os novos nomes. **Não dá pra
rodar `npm run build`/testar no navegador dentro do sandbox** (mesma
limitação já registrada em ARCHITECTURE.md) - falta o usuário confirmar
visualmente rodando local que os campos de custo fixo aceitam digitação
livre normalmente.

## Exportar DRE para Excel/CSV/PDF - 21/07/2026 (Item 4 do módulo financeiro)

Decisões do usuário (perguntadas antes de implementar):
1. **Escopo**: os DOIS relatórios são exportáveis - o DRE Mensal
   consolidado (`/dre-mensal`) e a tabela de Pedidos (`/orders`/`/dre` no
   HUB).
2. **Formato**: quem escolhe é o usuário, na hora - por isso os 3 formatos
   (Excel/.xlsx, CSV, PDF) ficam sempre disponíveis, em vez de fixar um só.

**Backend** (`app/export_service.py`, novo arquivo): funções
`build_dre_mensal_{xlsx,csv,pdf}(payload)` e
`build_orders_{xlsx,csv,pdf}(payload)`. Nenhuma delas recalcula nada -
recebem o MESMO dict que `api_dre_mensal()`/`api_orders()` já devolvem e só
formatam pra download, pra não duplicar nenhuma fórmula financeira. Novas
rotas:
- `GET /api/dre-mensal/export?mes=YYYY-MM&formato=xlsx|csv|pdf`
  (`app/dre_mensal_routes.py`)
- `GET /api/orders/export?limit=&comp=&custom=&formato=xlsx|csv|pdf`
  (`app/orders.py`) - respeita o mesmo seletor "o que compõe a margem"
  (`COMPONENTES_MARGEM`) da tabela.

Dependência nova: `reportlab` (geração de PDF), adicionada ao
`requirements.txt`. `openpyxl`/CSV (biblioteca padrão) já existiam.
CSV sai com BOM UTF-8 (`utf-8-sig`) pra abrir com acentuação correta no
Excel do Windows.

**Frontend**: `web/components/shared/export-button.tsx` (novo, componente
compartilhado) - botão "Exportar" com um menu nativo (`<details>`/
`<summary>`, sem precisar de dependência nova de dropdown) listando os 3
formatos; cada item é um link direto pro backend (`GET` com
`Content-Disposition: attachment` - o navegador só baixa o arquivo, sem
JS extra). Usado em `/dre-mensal` (ao lado do seletor de mês, exporta o
mês selecionado) e `/dre` no HUB (ao lado do toolbar, exporta respeitando
os componentes de margem marcados). A página HTML legada `/orders`
também ganhou 3 links diretos (Excel/CSV/PDF) no rodapé.

**Testado no sandbox**: os 6 combos (2 relatórios x 3 formatos) via
`TestClient`, todos devolvendo 200 com o `Content-Type`/
`Content-Disposition` corretos; formato inválido (`?formato=docx`) devolve
400 em vez de quebrar; conferido célula por célula que o `.xlsx` gerado
bate com o cálculo esperado (reembolso descontado, lucro líquido = receita
- deduções); página `/orders` HTML continua renderizando 200 OK com os
links novos. **Ainda falta o usuário confirmar rodando local** que os 3
arquivos abrem corretamente no Excel/leitor de PDF dele (sandbox só valida
estrutura/bytes, não a experiência de abrir de verdade).

## Alerta diário de margem crítica - 21/07/2026 (Item 5 do módulo financeiro)

Contexto: pedido original do usuário era "vamos estudar o caso... por
enquanto não quero custo nenhum". Pesquisei as opções sem custo antes de
perguntar/implementar:
- **E-mail via SMTP da própria conta Gmail**: 100% grátis, confiável,
  usa infraestrutura que o usuário já tem (conta Gmail + "senha de app").
- **WhatsApp grátis**: só existe via API não-oficial (ex.: CallMeBot) -
  grátis mas restrita a uso PESSOAL (não comercial), exige opt-in manual
  (mandar uma mensagem pro bot) e não tem SLA/garantia de estabilidade
  (pode ser bloqueada pelo WhatsApp a qualquer momento por ser não-oficial).
  Twilio (oficial) tem sandbox grátis, mas cobra depois do crédito trial
  de US$15 - não é "zero custo" de verdade a longo prazo.

**Decisões do usuário** (perguntadas antes de implementar):
1. Canal: **só e-mail** (recomendado - grátis e confiável, sem depender
   de API não-oficial de terceiros).
2. Gatilho: **resumo diário** (não 1 alerta por pedido, pra não virar spam).

**Implementação**:
- `app/alerts_service.py` (novo arquivo): `montar_resumo(agora)` lê
  `orders_dre` (pedidos pagos, `margem_status = 'critica'`, ou seja
  margem líquida abaixo de 8%, zero ou negativa - mesmo critério já usado
  em `classify_margem`) com `date_created` nas últimas 24h; `enviar_email_
  resumo()` manda por `smtplib.SMTP_SSL` (Gmail por padrão);
  `verificar_e_enviar()` só dispara se: alerta ligado no `.env`, e-mail
  configurado, já passou do horário definido (`ALERTAS_HORARIO`, padrão
  08:00 local), o resumo de hoje ainda não foi enviado, e há pelo menos 1
  pedido crítico nas últimas 24h. **Decisão default** (documentada no
  código, fácil de mudar): se não houver nenhum pedido crítico, NÃO manda
  e-mail "está tudo bem" - só marca o dia como conferido, pra não ficar
  checando a mesma coisa a cada 10 min o dia inteiro.
- `app/storage.py`: tabela `alertas_state` (1 linha, mesmo padrão de
  `sync_state`) guarda a data do último resumo enviado (evita mandar 2
  e-mails no mesmo dia mesmo com `--reload` reiniciando o processo) +
  `list_orders_criticos_desde(timestamp_iso)`.
- `app/config.py`: `ALERTAS_EMAIL_ATIVO` (desligado por padrão),
  `ALERTAS_EMAIL_REMETENTE`, `ALERTAS_EMAIL_APP_PASSWORD`,
  `ALERTAS_EMAIL_DESTINO`, `ALERTAS_EMAIL_SMTP_HOST/PORT`,
  `ALERTAS_HORARIO`. Variáveis novas já adicionadas em `.env` e
  `.env.example` (desligadas - `ALERTAS_EMAIL_ATIVO=0` - até o usuário
  preencher `ALERTAS_EMAIL_REMETENTE`/`ALERTAS_EMAIL_APP_PASSWORD` e
  trocar pra `1`).
- `app/main.py`: `asyncio.create_task(alerts_service.background_alertas_
  loop())` no startup (confere a cada 10 min se já é hora de mandar,
  mesmo padrão do `sync_service`); rotas `GET /api/alertas/status` e
  `POST /api/alertas/testar` (força o envio agora, ignorando o horário
  configurado, útil pra testar o SMTP sem esperar).

**Como o usuário liga** (não fiz isso automaticamente - precisa da senha
de app pessoal dele):
1. Ativar verificação em 2 etapas na conta Gmail, se ainda não tiver.
2. Gerar uma "senha de app" em myaccount.google.com/apppasswords.
3. Preencher `ALERTAS_EMAIL_REMETENTE` e `ALERTAS_EMAIL_APP_PASSWORD` no
   `.env` (pode ser a mesma conta que recebe, `ALERTAS_EMAIL_DESTINO` já
   veio preenchido com o e-mail dele).
4. Trocar `ALERTAS_EMAIL_ATIVO` pra `1` e reiniciar o servidor.
5. Testar com `POST /api/alertas/testar` (ou esperar o horário
   configurado, se já houver pedido crítico no dia).

**Testado no sandbox** (SMTP mockado, nunca mandou e-mail de verdade):
pedido crítico dentro das últimas 24h entra no resumo, fora das 24h ou
com margem saudável não entra; envia corretamente quando passou do
horário e há pedido crítico; não reenvia no mesmo dia; não envia antes do
horário configurado; não envia (mas marca o dia como conferido) quando
não há nenhum pedido crítico. Rotas `/api/alertas/status` e
`/api/alertas/testar` respondem 200 com o alerta desligado (comportamento
padrão). **Ainda NÃO testado com envio real** - precisa que o usuário
gere a senha de app do Gmail e rode local pra confirmar que o e-mail
chega de verdade na caixa de entrada.

## Custo de reenvio Flex quando o ML reembolsa - 21/07/2026 (aviso do usuário, fora da lista original)

Usuário avisou (depois do item 5 já funcionando): quando o Mercado Livre
reembolsa o envio Flex, ele precisa pagar uma empresa terceira pra
despachar o pacote de novo - um custo real que ainda não existia em
lugar nenhum do sistema.

**Decisões do usuário** (perguntadas antes de implementar):
1. Como registrar: **categoria nova no Custo Fixo** (não desconto
   automático por pedido) - o usuário digita o TOTAL gasto com isso no
   mês, mesmo padrão das outras categorias já existentes em `/custo-fixo`.
2. Identificação automática de quais pedidos tiveram esse reembolso:
   usuário pediu pra **investigar se a API do ML/MP sinaliza isso** -
   pesquisa registrada abaixo, mas SEM implementar detecção automática
   agora (dado nunca confirmado com um caso real, então fica só como
   recomendação pra quando houver um pedido real desse tipo pra testar).

**Implementado**:
- `app/custo_fixo.py`: nova categoria `reenvio_flex_reembolsado` em
  `CATEGORIAS` ("Reenvio de pacote Flex (quando o ML reembolsa)"),
  posicionada antes de "Outros custos fixos". Aparece automaticamente em
  `/custo-fixo` (frontend lê `categorias_definicoes` dinamicamente, não
  precisou mudar nada lá).
- `app/storage.py`: migração defensiva no `init_db()` - percorre
  `CATEGORIAS_IDS` e roda `ALTER TABLE custos_fixos ADD COLUMN` pra
  qualquer categoria que ainda não exista na tabela (cobre esta categoria
  nova E qualquer categoria futura, sem precisar escrever uma migração
  específica toda vez).

**Pesquisa sobre identificação automática** (não implementada, só
recomendação pra depois): os campos hoje já coletados por pedido em
`orders_dre` que mais se aproximam desse cenário são `valor_reembolsado`
(vem da conciliação com a API do Mercado Pago, `mp_refunded_amount`),
`shipment_status`/`shipment_substatus` e `is_flex`/`logistic_type`. Em
tese, um pedido Flex (`is_flex=1`) com `valor_reembolsado > 0` E algum
`shipment_substatus` de devolução (ex.: relacionado a "returned"/
"cancelled") seria candidato a esse custo - mas isso é só uma hipótese;
nenhum pedido real com esse padrão foi visto ainda pra confirmar se o
`shipment_substatus` realmente distingue "reembolso de Flex que precisou
reenvio pago" de outros tipos de devolução/cancelamento. **Recomendação**:
quando o usuário tiver um pedido real nessa situação, rodar
`/debug/order/{order_id}` e `/debug/payment/{order_id}` pra ver os campos
brutos e confirmar (ou descartar) essa hipótese antes de automatizar.

**Testado no sandbox**: migração simulando um banco "antigo" (sem a
coluna nova) preserva os valores das categorias já existentes; categoria
nova salva e é lida corretamente pela API (`GET /api/custo-fixo`,
`POST /api/custo-fixo`). **Ainda falta o usuário cadastrar o valor real
do mês em `/custo-fixo` e conferir visualmente** que a categoria nova
aparece certa na tela.

## Multi-tenant (venda do sistema pra outros clientes) - lembrete do usuário

Ver seção "Quando o sistema virar produto pra vender" mais abaixo (perto
de "Sugestões de próximos passos") - o alerta de margem crítica (item 5)
hoje manda pro e-mail fixo do `.env`; quando o sistema virar produto,
cada cliente deve cadastrar o próprio e-mail em vez de usar um valor
fixo por instância.

## Alíquota efetiva de imposto editável - 21/07/2026 (Item 6 do módulo financeiro)

Contexto original do usuário: migrou de MEI pra Simples Nacional em
abril/2026, e o sistema usava (e ainda usa como fallback) `TAX_RATE=0.04`
fixo no `.env` - queria entender o tamanho da distorção e ter como
ajustar.

**Pesquisa feita antes de implementar**: no Simples Nacional (Anexo I -
Comércio, que é o aplicável aqui), a alíquota EFETIVA não é fixa - depende
da receita bruta acumulada dos últimos 12 meses (RBT12) e usa a fórmula
`[(RBT12 × alíquota nominal) - parcela a deduzir] / RBT12`. A tabela 2026
(fonte: [Contajá](https://contaja.com.br/blog/tabela-simples-nacional/)):

| RBT12 (12 meses) | Alíquota nominal | Dedução | Alíquota efetiva no teto da faixa |
|---|---|---|---|
| até R$180mil | 4,00% | R$0 | 4,00% |
| R$180mil–360mil | 7,30% | R$5.940 | ~5,15% a 7,30% |
| R$360mil–720mil | 9,50% | R$13.860 | ~5,58% a 9,50% |
| R$720mil–1,8mi | 10,70% | R$22.500 | ~6,25% a 10,70% |
| R$1,8mi–3,6mi | 14,30% | R$87.300 | ~9,88% a 14,30% |
| R$3,6mi–4,8mi | 19,00% | R$378.000 | ~11,13% a 19,00% |

Ou seja: só é 4% de verdade enquanto o RBT12 ficar abaixo de R$180mil/ano -
acima disso a distorção cresce. Conferi o banco real do usuário (dados já
sincronizados): ~R$1.886 em receita rastreada (jun-jul/2026, 54 pedidos) -
bem abaixo de R$180mil, mas isso NÃO é o RBT12 completo (não inclui meses
anteriores como MEI nem período antes do sistema existir). Sem o RBT12
real (ou a alíquota que o contador já está aplicando no DAS), não dá pra
confirmar o tamanho exato da distorção hoje - usuário optou por não
calcular agora e só implementar o campo editável.

**Decisões do usuário** (perguntadas antes de implementar):
1. Não sabe o RBT12 real agora - quer só o campo editável, pra atualizar
   quando o contador informar a alíquota certa.
2. Onde editar: **novo campo em `/custo-fixo`, versionado por mês** (não
   só no `.env`) - mesmo padrão das metas mensais, permite ver o
   histórico de quando a alíquota mudou.

**Implementado**:
- `app/storage.py`: coluna `aliquota_imposto_pct` (nullable, em %) na
  tabela `custos_fixos` (migração `ALTER TABLE ADD COLUMN`, testada numa
  cópia do banco real sem perder nenhum dos 57 pedidos já salvos). NÃO
  entra na soma de `total_contabil`/`total_financeiro` (é uma %, não um
  valor fixo em R$). Nova função `resolver_aliquota_imposto_detalhado(mes)`
  resolve, nesta ordem: (1) alíquota cadastrada pro mês exato, (2)
  alíquota do último mês cadastrado com alíquota preenchida (mesmo
  padrão de fallback do custo fixo), (3) `TAX_RATE` fixo do `.env`
  (comportamento anterior, preservado). `resolver_aliquota_imposto(mes)`
  é o mesmo resultado já em fração decimal, pronto pra multiplicar pela
  receita.
- `app/dre.py`: `extract_order_financials`/`extract_order_financials_async`
  ganharam o parâmetro `tax_rate` (fração decimal); se `None`, cai no
  `TAX_RATE` do `.env` (comportamento antigo 100% preservado pra quem
  nunca cadastrar nada). `imposto = receita_bruta * aliquota_efetiva` em
  vez de `* settings.TAX_RATE` fixo.
- `app/sync_service.py`: antes de calcular cada pedido, resolve a
  alíquota do MÊS DE COMPETÊNCIA DO PEDIDO (`date_created[:7]`) via
  `storage.resolver_aliquota_imposto`, com cache local à sincronização
  (não bate no banco de novo pra cada pedido do mesmo mês) - passa pro
  `extract_order_financials_async`. Ou seja: pedidos de meses diferentes
  podem usar alíquotas diferentes, refletindo mudanças reais de faixa do
  Simples Nacional ao longo do tempo.
- `app/custo_fixo_routes.py` e `app/custo_fixo.py`: novo campo "Alíquota
  efetiva de imposto (%)" na página HTML `/custo-fixo` (com aviso
  explicando RBT12) e no JSON (`GET`/`POST /api/custo-fixo`) - resposta
  inclui `aliquota_imposto_pct` (o que foi cadastrado pro mês exato,
  `null` se nenhum) e `aliquota_imposto_efetiva_pct`/`aliquota_imposto_origem`
  (o que está REALMENTE em uso, já com fallback resolvido - `"salvo"`,
  `"fallback"` ou `"padrao_env"`).
- Frontend (`web/app/custo-fixo/page.tsx`, `web/lib/types.ts`): campo
  novo no formulário (mesmo padrão string-solta de `numToInput`/
  `inputToNum` dos outros campos numéricos) + texto mostrando qual
  alíquota está em uso agora e de onde veio.

**Testado no sandbox**: `resolver_aliquota_imposto_detalhado` retorna a
origem certa nos 3 cenários (cadastrado no mês, herdado do último mês
cadastrado, caindo no padrão do `.env`); `extract_order_financials`
aplica o `tax_rate` passado (ou o padrão, se `None`) corretamente no
`imposto`/`lucro_liquido`; sincronização completa (mockada) aplicou a
alíquota certa pro mês do pedido salvo no banco; rotas `GET`/`POST
/api/custo-fixo` expõem e persistem o campo corretamente; página HTML
`/custo-fixo` renderiza com o campo novo; migração testada numa CÓPIA do
banco real (57 pedidos preservados). **Ainda falta o usuário**: (1)
confirmar o RBT12 real ou pegar a alíquota efetiva com o contador, (2)
cadastrar esse valor em `/custo-fixo`, (3) rodar local e conferir
visualmente que o campo funciona e que os pedidos futuros usam a
alíquota certa.

## Status: funcional, Etapas 1 a 5 completas e confirmadas pelo usuário. Itens 4 (exportar DRE), 5 (alerta de margem crítica) e 6 (alíquota de imposto editável) do módulo financeiro implementados em 21/07/2026; custo de reenvio Flex reembolsado adicionado ao Custo Fixo no mesmo dia. Módulo financeiro original (itens 1 a 6) completo - falta só confirmação com dados/decisões reais do usuário em alguns pontos, listados nas seções acima. Calculadora de Precificação (`/precificacao`) implementada em 22/07/2026 - testada no sandbox (fórmula bate exatamente com o caso numérico do usuário), **ainda não confirmada com dados reais**: falta o usuário colar um MLB real pra validar a hipótese do endpoint de comissão, e a regra do Full Super segue indefinida (ver seção própria acima).
Etapa 6 (graficos avancados do dashboard) implementada em 17/07/2026,
ainda **nao confirmada com dados reais** pelo usuario (testada no sandbox
com dados mockados, ver secao "Graficos do dashboard" abaixo).

Etapa 7 (conciliacao de repasses) implementada em 19/07/2026, incluindo o
alerta de prazo de entrega estourado. O endpoint de pagamento
(`api.mercadopago.com/v1/payments/{id}`) E os campos de prazo de entrega
(`lead_time` no shipment com `x-format-new`) foram **confirmados com
pedidos reais** do usuario (ver secao "Conciliacao de repasses" abaixo,
incluem uma correcao de bug: `money_release_date` vem preenchido mesmo com
`money_release_status: pending`, como data PREVISTA - o codigo antes
descartava esse valor por engano). **A pagina `/repasses` foi conferida
pelo usuario rodando local com dados reais em 19/07/2026 e esta
confirmada como correta** ("Conferi e esta tudo certo").

Depois dessa confirmacao, o usuario pediu um ajuste de polimento: nenhum
codigo bruto da API (`paid`, `ready_to_ship`, `in_packing_list` etc.) deve
aparecer na tela - tudo traduzido pra termos simples (ver item 11 em
"Decisoes e descobertas" e `app/labels.py`). Essa mudanca **so foi
testada no sandbox ate agora, ainda nao foi reconferida pelo usuario
rodando local**.

Etapa 8 (calculadora de custo fixo + ponto de equilibrio + selecao de
composicao da margem) implementada em 19/07/2026, **ainda nao confirmada
com dados reais pelo usuario** (testada no sandbox com pedidos sinteticos,
ver secao "Etapa 8" abaixo). Sao os 2 passos pendentes no momento (labels
amigaveis + Etapa 8).

## Objetivo
Sistema simples que calcula o DRE automaticamente por pedido do Mercado Livre:

```
Receita Bruta (preço de venda)
(-) Comissão do ML
(-) Custo de Frete (Mercado Envios)
(+) Compensação Flex (quando aplicável)
(-) Custo do Produto (do ERP)
(-) Imposto (X% fixo sobre a receita bruta)
(=) Lucro Líquido
```

## Controle de versão (GitHub)
Repo: `https://github.com/ValiantyCommerce/ValiantyHUB` (branch `main`).
Quando o usuário pedir pra "subir uma versão nova"/"subir pro GitHub":
processo completo (onde está o token, como commitar e dar push sem
gravar o token em nenhum lugar rastreado) está em `ARCHITECTURE.md` →
"Controle de versao (GitHub)". Resumindo: o token fica só em
`.git-push-token` na raiz do projeto (fora do git, nunca commitar).

## Stack
Python 3.13 + FastAPI + SQLite no backend (dono de toda a lógica/dados).
As páginas HTML antigas renderizadas direto no backend (Chart.js via CDN)
continuam existindo, mas a interface principal agora é o **Valianty HUB**,
um frontend Next.js separado em `web/` que só consome os endpoints JSON do
backend. Detalhes de arquitetura do HUB: ver `ARCHITECTURE.md`. Roda 100%
local na máquina do usuário (Windows), sem deploy em servidor.

## REGRA DE IDENTIDADE VISUAL (marca) — obrigatória
Definida pelo usuário em 21/07/2026, vale pra QUALQUER tela nova ou ajuste
de tela existente no HUB:

- **Só tons dark (escuros) + verde esmeralda.** O fundo é preto/quase-preto
  neutro com uma leve tinta esverdeada; o acento da marca é verde esmeralda
  (`--accent`, `#00d994` aprox.), com um ciano/teal de apoio (`--accent-2`).
- **Proibido tom quente/amarelado/dourado no fundo ou nos acentos.** Já
  foram rejeitadas, nesta ordem: paleta azul/indigo/roxo, depois dourado,
  depois um fundo com hue quente que deixava tudo amarelado. Não reintroduzir
  nenhuma delas.
- Verde (`--success`) e vermelho (`--danger`) ficam reservados pros sinais
  de variação (alta/queda) dos indicadores — não usar o esmeralda da marca
  pra isso.
- Na prática: **nunca hex cru dentro de componente** — sempre a classe do
  token semântico (`bg-card`, `text-accent`, `text-danger`…), definidos em
  `web/app/globals.css`. Trocar a paleta = mexer só nos tokens lá, e ela se
  propaga por todo o app. Ver `ARCHITECTURE.md` → "Decisoes de design".

## Estrutura (`app/`)
- `main.py` — entrypoint, registra os routers, home page
- `config.py` — configurações lidas do `.env`
- `storage.py` — SQLite: tabelas `tokens`, `oauth_state`, `orders_dre` (histórico de DRE por pedido, upsert por `order_id`)
- `auth.py` — OAuth2 + PKCE com o ML (login manual via `/login` → `/finish`), renovação automática de token
- `ml_client.py` — chamadas à API do ML (`get_me`, `search_orders`, `get_order`, `get_shipment_costs`, `get_shipment`, `get_shipment_lead_time`, `get_payment`)
- `dre.py` — `extract_order_financials()` (calcula o DRE completo de 1 pedido), `extract_payment_conciliacao()`, `extract_lead_time_alert()`, `classify_margem()`
- `labels.py` — traduz códigos brutos da API (status de pedido, status/substatus de envio) pra termos simples de entender na tela (ex.: `paid` → `Pago`, `ready_to_ship` → `Pronto para envio`). NÃO usar os códigos crus em nenhuma tela nova — sempre passar por aqui. Códigos sem tradução aparecem do jeito que vieram (nunca escondidos)
- `orders.py` — rotas `/orders` (tabela HTML), `/api/orders` (JSON), `/debug/order/{id}` e `/debug/payment/{id}` (debug bruto)
- `erp.py` — custo de produto por SKU, lido de arquivo local (`ERP_SOURCE_PATH`) ou upload manual
- `erp_routes.py` — rota `/erp`
- `dashboard.py` — agregações (KPIs, série diária, ranking de SKU) a partir do histórico salvo
- `dashboard_routes.py` — rota `/dashboard`
- `conciliacao_routes.py` — rotas `/repasses` e `/repasses/{order_id}` (conciliação, ver seção própria abaixo)
- `precificacao.py` — calculadora de preço de venda (Modo A/B, Clássico x Premium), `precificacao_routes.py` — rotas `/api/precificacao*` (ver seção "Calculadora de Precificação" acima)

## Decisões e descobertas importantes (não óbvias — evitar reinvestigar)

1. **Redirect URI do ML**: exige HTTPS válido cadastrado no DevCenter. O
   usuário não tem domínio próprio, então usamos `https://httpbin.org/get`
   como placeholder neutro + fluxo manual (`/login` → autoriza no ML →
   cai no httpbin → copia a URL → cola em `/finish`). Quando o usuário
   tiver domínio HTTPS próprio, trocar `ML_REDIRECT_URI` no `.env` e a
   mesma URL no DevCenter — o código de `/callback` (automático) já está
   pronto, só não está em uso.

2. **`sale_fee`** em `order_items` é **por unidade** (confirmado com
   pedidos reais) — precisa multiplicar por `quantity`.

3. **Frete**: `GET /shipments/{id}/costs` (header `x-format-new: true`) →
   `senders[].cost` é o valor pago pelo vendedor.

4. **Mercado Envios Flex** (investigação que consumiu bastante tempo,
   não refazer):
   - `senders[].compensation` e `senders[].compensations` **sempre vêm
     zerados/vazios** nesse endpoint de custos — não é ali que fica o
     crédito que o ML paga por entrega Flex.
   - Detecção correta: `GET /shipments/{id}` **sem** o header
     `x-format-new` → campo `logistic_type == "self_service"`.
   - A API não expõe o valor exato do crédito Flex em lugar nenhum
     acessível. Usamos um valor fixo estimado (`FLEX_COMPENSATION` no
     `.env`, default R$ 11,00) somado como receita extra quando
     `is_flex=True`. **É uma estimativa, não um valor validado pela
     API** — vale conferir de vez em quando se ainda bate com o extrato
     real do usuário.
   - Detectar Flex custa 1 chamada de API extra por pedido
     (`get_shipment`, além do `get_shipment_costs`).

5. **Pedidos `cancelled`/`invalid`** = "venda nula": não contam no DRE
   nem no dashboard, não gastam chamada de API de frete/flex, aparecem
   riscados/cinza na tabela de `/orders`.

6. **Imposto** = `TAX_RATE` (`.env`, default 4%) sobre a **receita
   bruta** (não sobre o lucro).

7. **Classificação de margem líquida** (regra definida pelo usuário):
   - `>= 12,01%` → saudável (verde)
   - `8% a 12%` → atenção (amarelo)
   - `< 8%` (incluindo 0% e negativa) → crítica (vermelho)

8. **Custo do produto**: casado por SKU (`order_items[].item.seller_sku`)
   contra a planilha exportada do ERP (Olist — "Relatório de Preços de
   Produtos", colunas Descrição / Código (SKU) / Custo). O sistema lê
   **direto de um arquivo local no PC do usuário**, configurado em
   `ERP_SOURCE_PATH` no `.env` — sem cache, relê a cada carregamento de
   página, então basta o usuário salvar a planilha atualizada nesse
   caminho (sem precisar reiniciar nada). Upload manual em `/erp`
   continua funcionando como alternativa/fallback caso o arquivo local
   não seja encontrado.

9. **Ambiente Windows do usuário**: Python 3.13 (via Microsoft Store).
   Sempre orientar a rodar comandos com o Python do **venv**
   (`venv\Scripts\python.exe -m ...`), nunca `python` global nem o botão
   "Run"/Code Runner do VS Code (não ativa o venv). `pandas` recente
   exige `openpyxl >= 3.1.5`.

10. Banco `data/dre.db` (SQLite) tem 3 tabelas: `tokens`, `oauth_state`,
    `orders_dre` (histórico completo do DRE, upsert por `order_id`, é a
    base de dados do dashboard).

11. **Nenhum código bruto da API (status de pedido, status/substatus de
    envio) deve aparecer em tela pro usuário** (decisão de 19/07/2026) -
    sempre traduzir via `app/labels.py`
    (`label_order_status`/`label_shipment_status`/`label_shipment_substatus`).
    Ex.: `paid` → `Pago`, `ready_to_ship` → `Pronto para envio`,
    `in_packing_list` → `Na lista de separação`. Código sem tradução
    cadastrada aparece do jeito que veio da API (nunca em branco), pra dar
    pra perceber e adicionar a tradução depois. Rotas de debug
    (`/debug/order`, `/debug/payment`) continuam mostrando JSON bruto de
    propósito - não são tela de usuário final.

## Graficos do dashboard (Etapa 6)
`/dashboard` agora tem, alem dos cards de KPI:

1. **Barra empilhada "Para onde vai o meu dinheiro"**: Receita Bruta
   dividida em Comissao ML, Frete liquido (frete - compensacao Flex),
   Custo do Produto, Imposto e Lucro Liquido. Os 5 componentes somam
   exatamente a receita bruta (validado com dados mockados).
2. **Linha de evolucao da margem liquida %** (combinada com barras de
   lucro em R$ no eixo secundario).
3. **Curva ABC/Pareto de lucro por produto**: barras = lucro por SKU
   (top 15, ordenado desc) + linha = % acumulado de lucro. Classifica
   cada SKU em A (ate 80% acumulado), B (80-95%) ou C (95-100%).
4. **Rosca de vendas por canal/tipo de envio**: agrega por
   `logistic_type` do shipment, mapeado pra nome amigavel
   (`self_service`->Flex, `fulfillment`->Full, `cross_docking`->Coleta,
   `drop_off`/`xd_drop_off`->Correios/Agencia). Mapeamento em
   `dre.classify_canal()`/`CANAL_LABELS`, baseado na documentacao oficial
   do ME2 (ver `developers.mercadolivre.com.br/pt_br/mercado-envios-2`).
5. **Dispersao (scatter) preco de venda x margem por SKU**: eixo X =
   preco medio de venda do SKU, eixo Y = margem liquida %.

KPIs no topo agora cobrem 5 janelas fixas sempre visiveis: Hoje, 7 dias,
30 dias, 6 meses, 1 ano (`app/dashboard.py::PERIODOS_KPI`). Os 5 graficos
acima e o ranking de produtos respeitam um seletor de periodo separado
(`?periodo=7d|30d|6m|1y`, default 30d) com granularidade adaptativa pra
nao poluir o grafico (diaria ate 30d, semanal em 6m, mensal em 1y) -
`app/dashboard.py::PERIODOS_GRAFICO`.

**Nova coluna no banco**: `orders_dre.logistic_type` (TEXT), guarda o
valor bruto do shipment (ja buscado antes so pra decidir `is_flex`, agora
tambem persistido). Migracao via `ALTER TABLE` em `storage.init_db()` -
bancos antigos ganham a coluna automaticamente no proximo start do
servidor, sem perder o historico.

**Testado no sandbox** com 400 pedidos mockados (sem rede real, sem API
do ML): agregacoes batem matematicamente (soma da composicao == receita
bruta), JSON embutido nos `<script>` de cada grafico valida como JS
executavel (`node --eval`), e a pagina `/dashboard` inteira renderiza
200 OK pros 4 periodos via `TestClient` do FastAPI com `ml_client.get_me`
mockado pra simular indisponibilidade de rede. **Ainda falta o usuario
rodar com dados reais** e confirmar visualmente os 5 graficos e os
canais de envio detectados.

## Conciliacao de repasses (Etapa 7)

Objetivo do usuario: saber se cada venda ja caiu na conta do Mercado Pago,
por quanto exatamente, e ser avisado se algo ficou retido mais tempo que
o esperado ou se teve desconto de taxa inesperado.

**Confirmado com dado real em 19/07/2026** (pedido `2000017265752288`,
payment `166533390677`, pago com saldo Mercado Pago/`account_money`):

1. **`GET https://api.mercadopago.com/v1/payments/{id}`** (dominio
   SEPARADO de `api.mercadolibre.com`) funciona com o MESMO access_token
   do OAuth do ML. O `payment_id` vem dentro de `order["payments"][].id`.
2. Campos confirmados no recurso de pagamento: `money_release_date`,
   `money_release_status` (`"pending"` ou `"released"`),
   `transaction_details.net_received_amount`, `transaction_amount`,
   `transaction_amount_refunded`, `refunds` (array), e principalmente
   `charges_details` (array) - o detalhamento EXATO de tudo que foi
   descontado do valor pago pelo cliente ate sobrar o `net_received_amount`.
   No pedido testado, a soma bateu certinho: `31.91 - (6.55 frete +
   0.10 mp_financing_1x_fee + 0.92 mp_processing_fee + 2.65 ml_sale_fee)
   = 21.69 = net_received_amount`.
3. **Descoberta importante**: existem taxas do proprio Mercado Pago
   (`mp_processing_fee`, `mp_financing_1x_fee` no exemplo testado) que
   **nao apareciam em lugar nenhum do calculo antigo do DRE** (que so
   descontava `sale_fee` da API do ML). Por decisao do usuario
   (19/07/2026), essas taxas agora SAO descontadas do `lucro_liquido` -
   ver `dre.py::extract_payment_conciliacao` /
   `dre.py::_classificar_charges`. So visto com 1 metodo de pagamento
   (`account_money`) ate agora - **nao confirmado se todo metodo de
   pagamento gera as mesmas taxas** (cartao, pix, boleto podem ter outras
   ou nenhuma). Vale conferir quando aparecerem pedidos com outros
   metodos.
4. Como `_classificar_charges` separa as `charges_details`:
   - `type == "shipping"` -> mesmo frete que ja vem de
     `/shipments/{id}/costs` (nao soma de novo, so fica disponivel pra
     conferencia).
   - `type == "fee"` com `name == "ml_sale_fee"` -> mesma comissao que ja
     vem em `order_items[].sale_fee` (idem, so conferencia).
   - `type == "fee"` com qualquer OUTRO `name` -> vira `taxas_mp_extra`,
     descontado do `lucro_liquido`.
   - qualquer outro `type` nunca visto -> vai pra
     `outros_charges_nao_classificados`, aparece como alerta na tela
     `/repasses/{order_id}` em vez de ser silenciosamente ignorado ou
     descontado errado.
5. `lucro_liquido` agora so e calculado quando a conciliacao tambem deu
   certo (`conciliacao_completa`), igual ja acontecia quando faltava custo
   de SKU ou dava erro no frete. Pedido sem isso mostra "-" e entra na
   contagem de incompletos em `/orders`, com o erro exato mostrado.
6. **Cache**: se o pedido ja esta salvo no banco como `money_release_status
   == "released"`, o sistema NAO busca o pagamento de novo a cada refresh
   (taxas de um pagamento aprovado nao mudam, e "released" nao volta pra
   "pending"). So os pedidos ainda `pending` (ou nunca verificados) gastam
   a chamada de API extra a cada sincronizacao - ver `existing_dre` em
   `dre.extract_order_financials`.
7. **BUG corrigido em 19/07/2026**: `money_release_date` vem preenchido na
   API MESMO quando `money_release_status` ainda e `"pending"` - e a data
   PREVISTA de liberacao, calculada pela API ja na aprovacao do pagamento
   (confirmado com pedido real `2000017488211768`: pagamento aprovado
   19/07 com cartao de credito, `money_release_date` = 16/08, ~28 dias
   depois - bem mais que o pagamento com saldo Mercado Pago do primeiro
   exemplo, que levou 10 dias). O codigo antes descartava essa data quando
   `pending` (assumia, errado, que so vinha quando `released`). Agora
   `extract_payment_conciliacao` sempre guarda a data de qualquer pagamento
   que a tenha, seja `pending` ou `released`.
8. **Prazo de entrega (`lead_time`) - CONFIRMADO com pedido real
   `2000017488211768`** (ainda nao despachado, substatus
   `invoice_pending`): `GET /shipments/{id}` com header `x-format-new:
   true` traz `lead_time.estimated_delivery_time.date` ja preenchido
   assim que o envio e criado. `estimated_delivery_limit`/
   `estimated_delivery_final` vieram `null` nesse exemplo (pedido ainda
   nao despachado) - hipotese e que so preenchem depois do despacho, mas
   isso **nao esta confirmado**, entao o alerta usa so
   `estimated_delivery_time` por enquanto. Status do shipment confirmado
   nesse exemplo: `"ready_to_ship"` / substatus `"invoice_pending"`. Os
   valores `"delivered"`/`"not_delivered"`/`"shipped"` vem da
   documentacao oficial do ME2, **ainda nao vistos num exemplo real desta
   conta** - `dre.STATUS_ENTREGUE = {"delivered"}` e usado pra nao marcar
   como atrasado um pedido ja entregue; conferir se bate quando aparecer o
   primeiro pedido `delivered` real.
9. **Alerta implementado**: `dre.extract_lead_time_alert()` so e chamado
   quando `money_release_status == "pending"` (nao ha necessidade nem
   sentido em checar prazo de entrega de pedido cujo dinheiro ja foi
   liberado) - `prazo_entrega_estourado = True` quando
   `estimated_delivery_time.date` ja passou E o shipment nao esta em
   `STATUS_ENTREGUE`. Aparece como card no topo de `/repasses`, secao
   dedicada com lista, e banner no detalhe de cada pedido.
10. Reembolsos (`transaction_amount_refunded`, `refunds`) sao capturados e
    mostrados (`valor_reembolsado`), mas **o impacto de reembolso parcial
    no calculo do `lucro_liquido` ainda nao foi modelado** - so exemplos
    reais sem reembolso vistos ate agora, nao da pra inventar a regra sem
    ver um caso real de reembolso parcial.

### Ferramentas de investigacao (debug)
- `/debug/payment/{order_id}` - busca o(s) `payment_id` do pedido, chama
  `get_payment` em cada um, e tambem `get_shipment_lead_time` do shipment
  do pedido. Nao salva nada, so mostra os JSONs brutos - usar pra investigar
  campos novos antes de confiar neles em qualquer calculo.

### Banco (`orders_dre`, colunas novas)
`payment_id`, `taxas_mp_extra`, `money_release_status`,
`money_release_date`, `net_received_amount`, `valor_reembolsado`,
`conciliacao_erro`, `outros_charges_json`, `shipment_status`,
`shipment_substatus`, `estimated_delivery_date`,
`prazo_entrega_estourado`, `lead_time_erro`. Migradas via `ALTER TABLE` em
`storage.init_db()`, igual `logistic_type` - bancos antigos ganham as
colunas (como `NULL`) no proximo start, sem perder o historico. Testado
com um banco simulando o formato antigo (sem essas colunas) - migra sem
quebrar o pedido ja salvo.

### Testado no sandbox (dados mockados, sem rede real)
Formula do `lucro_liquido` com `taxas_mp_extra` incluida bate
matematicamente (conferido programaticamente). Flag
`prazo_entrega_estourado` testada com 2 casos (prazo no passado -> True,
prazo no futuro -> False), usando o formato real confirmado nos 2 pedidos
do usuario. Cache de pedido `released` nao gasta chamada de API de novo
(conferido contando quantas vezes `get_payment` foi chamado). Migracao de
banco antigo preserva pedido ja salvo. Paginas `/orders`, `/dashboard`,
`/repasses`, `/repasses/{id}` e
`/debug/payment/{id}` renderizam 200 OK com `TestClient` do FastAPI e
tudo mockado. **Confirmado pelo usuario rodando local com dados reais em
19/07/2026** - pagina aprovada ("Conferi e esta tudo certo").

### Labels amigaveis (polimento, 19/07/2026)
Depois da confirmacao acima, o usuario pediu pra tirar os codigos brutos
da tela (viu `paid`, `shipped / -`, `ready_to_ship / in_packing_list`).
Criado `app/labels.py` com os dicionarios `ORDER_STATUS_LABELS`,
`SHIPMENT_STATUS_LABELS`, `SHIPMENT_SUBSTATUS_LABELS` e as funcoes
`label_order_status()`/`label_shipment_status()`/`label_shipment_substatus()`,
aplicadas em `/orders` e em toda `/repasses`/`/repasses/{id}`. Testado no
sandbox: `/orders` mostra "Pago"/"Cancelado" (nao "paid"/"cancelled"),
`/repasses` mostra "Enviado / Saiu para entrega" e "Pronto para envio /
Nota fiscal pendente" (nao os codigos crus). **Ainda nao reconferido pelo
usuario rodando local**. Rotas de debug (`/debug/order`, `/debug/payment`)
continuam mostrando JSON bruto de proposito.

## Etapa 8: Calculadora de Custo Fixo + Ponto de Equilibrio + selecao de margem

Pedido do usuario: montar uma calculadora de custo fixo dentro do DRE que
(1) calcule o custo fixo total por mes, (2) mostre o Ponto de Equilibrio,
(3) rateie o custo fixo entre os produtos, e (4) permita escolher o que
compoe a margem exibida (ex.: ver a margem sem contar imposto, sem custo
fixo, etc.). Antes de implementar, foi feita uma pesquisa rapida sobre
ponto de equilibrio com multiplos produtos (o metodo recomendado e usar a
Margem de Contribuicao ponderada pelo mix real de vendas, nao uma media
simples entre produtos - isso guiou as decisoes de calculo abaixo).

**Decisoes tomadas** (perguntadas ao usuario antes de implementar, ver
respostas em 19/07/2026):
1. **Persistencia**: os custos fixos ficam salvos no banco, um registro
   por mes de competencia (`YYYY-MM`), editavel - a pessoa preenche uma
   vez e so ajusta quando algo mudar (aluguel reajustou, contratou
   alguem). Nao junta nem sobrescreve meses anteriores - da pra comparar
   depois.
2. **Rateio por produto**: decisao tomada pelo assistente (usuario pediu
   pra definir) - rateio **por participacao na receita (%)**, o criterio
   mais usado em contabilidade de custos e o recomendado pra ponto de
   equilibrio com varios produtos (produto que fatura mais absorve mais
   custo fixo, proporcionalmente).
3. **Onde entra o seletor de margem**: primeira tentativa foi colocar no
   `/dashboard` (por ser a tela analitica geral). O usuario corrigiu depois
   de ver: pediu pra ficar em `/orders` junto do detalhe por pedido, e
   pediu tambem pra mostrar o **% de custo fixo de cada venda**. O painel
   e as checkboxes foram removidos do `/dashboard` e reconstruidos em
   `/orders` (ver secao "Seletor de margem + rateio por pedido" abaixo).
4. **Campos da calculadora**: categorias predefinidas (com base no
   material que o usuario levantou) + linhas livres pra gastos que nao se
   encaixem em nenhuma categoria.

**Categorias predefinidas** (`app/custo_fixo.py::CATEGORIAS`): Aluguel/
Condominio/IPTU, Salarios fixos, Pro-labore, Encargos sociais, Plataforma
de e-commerce/Softwares/ERP/CRM, Internet/Telefone/Hospedagem/Dominio,
Contabilidade/Juridico, Tarifas bancarias, Marketing (orcamento fixo),
Depreciacao, Outros custos fixos - mais ate 5 linhas livres (nome + valor)
pra qualquer gasto fora dessas categorias.

**Formulas usadas**:
- Custo Fixo Total (contabil) = soma de todas as categorias + extras.
- Custo Fixo Total (financeiro) = total contabil - Depreciacao (unica
  categoria excluida, por nao gerar saida real de caixa).
- Margem de Contribuicao % do periodo = `lucro_liquido` / `receita_bruta`
  somados no periodo. Isso reaproveita o `lucro_liquido` que o DRE ja
  calcula por pedido - como esse calculo hoje NAO inclui custo fixo em
  lugar nenhum (so comissao, frete, custo do produto, imposto e taxas MP
  extra), ele *e* exatamente a margem de contribuicao, ja ponderada pelo
  mix real de vendas do periodo (nao e media simples entre SKUs).
- Ponto de Equilibrio (R$) = Custo Fixo Total / Margem de Contribuicao %.
  Calculado nas duas versoes (contabil e financeiro) lado a lado.
- Ponto de Equilibrio (pedidos) = Ponto de Equilibrio (R$) / ticket medio
  do periodo (receita / numero de pedidos).
- Se a margem de contribuicao do periodo for <= 0, o sistema NAO calcula
  um ponto de equilibrio (matematicamente nao existe - vender mais so
  pioraria) - mostra um aviso em vez de um numero errado.
- Rateio por produto: `custo_fixo_rateado(SKU)` = Custo Fixo Total x
  (receita do SKU / receita total do periodo). A soma do rateio de todos
  os produtos bate exatamente com o custo fixo total (conferido nos
  testes).

**Periodo de referencia pro rateio/ponto de equilibrio**: as vendas do
mesmo mes calendario do custo fixo selecionado (`dashboard.get_dados_do_mes`).
Se esse mes ainda nao tiver nenhuma venda paga registrada, cai pro
historico completo como aproximacao (em vez de travar o calculo por falta
de dado) - a tela avisa quando isso acontece.

**Persistencia** (`storage.py`): tabela nova `custos_fixos`
(`mes_referencia` como chave primaria, uma coluna por categoria,
`extras_json`, `total_contabil`, `total_financeiro`, `updated_at`),
migrada via `CREATE TABLE IF NOT EXISTS` em `storage.init_db()` - nao mexe
em nenhuma tabela existente. `get_custo_fixo_mais_recente()` e usado como
fallback pra pre-preencher o formulario quando o mes selecionado ainda nao
tem nada salvo (a maioria dos negocios tem custo fixo parecido de um mes
pro outro).

**Rota nova** (`app/custo_fixo_routes.py`): `GET /custo-fixo?mes=YYYY-MM`
(formulario + resultado, com navegacao entre meses) e
`POST /custo-fixo/calcular` (salva e redireciona de volta pro GET, padrao
PRG pra evitar reenvio duplicado do formulario com F5).

**Seletor de margem + rateio por pedido em `/orders`**
(`app/orders.py`, revisado em 19/07/2026 - a pedido do usuario, saiu do
`/dashboard` e entrou aqui): checkboxes pra Comissao ML, Frete liquido,
Custo do Produto, Imposto, Taxas extra do MP e Custo Fixo (rateado). Sem
nenhum parametro na URL, a selecao padrao reproduz **exatamente** a
formula do DRE ja validada (conferido nos testes: o lucro exibido bate
com o `lucro_liquido` ja calculado por `dre.py`). So passa a valer uma
selecao diferente depois que o usuario envia o formulario (`?custom=1`),
inclusive se ele desmarcar tudo. As colunas "Lucro Liquido" e "Margem
Liquida" da tabela, alem do resumo no topo da pagina, recalculam de
acordo com a selecao.

Cada linha da tabela ganhou uma coluna nova, **"Custo Fixo (rateado)"**,
mostrando o valor em R$ e o **% que aquele custo fixo representa sobre a
receita daquela venda especifica** - diferente do seletor (que e so pra
decidir o que aparece nas colunas de lucro/margem), essa coluna aparece
sempre, informativa. O rateio por pedido usa o mesmo criterio ja usado
pra ratear entre produtos: `custo_fixo_rateado(pedido)` = Custo Fixo Total
do mes daquele pedido x (receita do pedido / receita total do mes daquele
pedido) - `app/orders.py::_custo_fixo_info_do_mes` (com cache por mes, pra
nao recalcular a mesma coisa pra cada linha) usa
`dashboard.custo_fixo_do_mes_com_fallback()` (nova funcao) pra achar o
custo fixo do mes certo, com o mesmo fallback pro ultimo mes cadastrado
que `/custo-fixo` ja usa. Pedidos de meses sem NENHUM custo fixo
cadastrado mostram um aviso na coluna ("sem cadastro") com link pra
`/custo-fixo`, em vez de mostrar zero ou quebrar.

`/dashboard` voltou a ficar como estava antes da Etapa 8 (sem nenhum
painel de margem) - as funcoes de agregacao criadas pra Etapa 8
(`dashboard.get_dados_do_mes`, `dashboard.custo_fixo_do_mes_com_fallback`)
continuam la, reaproveitadas por `/custo-fixo` e agora por `/orders`.

### Testado no sandbox (dados sinteticos, sem rede real, 19/07/2026)
Populados 3 pedidos sinteticos (2 SKUs, datas no mes atual) direto no
banco via `storage.save_order_dre` (sem chamar a API do ML). Conferido
programaticamente: `dashboard.get_dados_do_mes` bate com os totais
esperados (receita, lucro, ranking por SKU); `custo_fixo.calcular_totais`
bate a soma manual (contabil e financeiro, com depreciacao separada);
round-trip `storage.save_custo_fixo`/`get_custo_fixo` preserva os valores
certinho; `calcular_ponto_equilibrio` bate com a formula manual
(Custo Fixo / Margem de Contribuicao) nas duas versoes e retorna aviso
(sem quebrar) quando a margem de contribuicao e <= 0; soma do rateio por
produto bate exatamente com o custo fixo total; mes sem vendas cai
corretamente no fallback do historico. Rotas `/custo-fixo` (GET e POST) e
`/dashboard` (com e sem selecao customizada de margem, inclusive com todos
os componentes desmarcados) renderizam 200 OK via `TestClient` do FastAPI.
Um bug foi encontrado e corrigido nesse processo: desmarcar todos os
componentes do seletor de margem (`?custom=1` sem nenhum `comp`) quebrava
a pagina com erro 500 - corrigido (na epoca em `dashboard_routes.py`, o
mesmo padrao foi reaproveitado em `orders.py` ja sem esse bug).

Depois do seletor ter sido movido pra `/orders`, testado de novo com
`ml_client.get_me`/`search_orders` e `dre.extract_order_financials`
mockados (retornando os 3 pedidos sinteticos direto, sem tentar montar um
JSON de pedido do ML de verdade): a coluna "Custo Fixo (rateado)" bate com
o calculo manual (R$ e %) pro pedido de SKU-A; a selecao padrao continua
reproduzindo o `lucro_liquido` original sem descontar custo fixo; marcar
so "Custo Fixo (rateado)" recalcula o lucro corretamente
(`receita - custo_fixo_rateado`); desmarcar tudo nao quebra; e apagar
todos os custos fixos cadastrados faz a coluna mostrar "sem cadastro" (com
link pra `/custo-fixo`) em vez de quebrar ou mostrar um numero errado.

Testada tambem a migracao do banco: rodar `storage.init_db()` numa copia
do `data/dre.db` real (55 pedidos ja salvos) cria a tabela `custos_fixos`
nova (vazia) sem alterar nenhuma linha de `orders_dre` nem `tokens`. Vale
mencionar: como o servidor local provavelmente estava rodando com
`--reload` enquanto os arquivos eram editados, e bem possivel que essa
migracao ja tenha rodado sozinha no banco real do usuario durante o
desenvolvimento (comportamento esperado e seguro, so criou a tabela nova
vazia - mas vale conferir ao rodar local de novo).

**Ainda NAO testado com dados reais do usuario** - unico jeito de validar
de verdade e o usuario preencher os custos fixos reais do negocio, rodar
local e conferir se os numeros do ponto de equilibrio e do rateio por
produto fazem sentido pro negocio dele.

## Rotas
| Rota | O que faz |
|---|---|
| `/` | Home, status de conexão com o ML |
| `/login`, `/finish`, `/callback` | Autenticação OAuth2 |
| `/orders` | Tabela de pedidos recentes com DRE completo; coluna "Custo Fixo (rateado)" com R$ e % por venda; seletor "o que compõe a margem exibida" (`?comp=`/`?custom=1`); salva no banco a cada load; auto-refresh 60s |
| `/api/orders` | Mesmos dados em JSON |
| `/erp` | Status dos custos carregados + upload manual |
| `/dashboard` | KPIs (hoje/7d/30d/6m/1a), 5 gráficos (composição, margem, Pareto/ABC, canal de envio, dispersão preço x margem), ranking de produtos por lucro; seletor de período `?periodo=`; auto-refresh 60s |
| `/repasses` | Conciliação: cards de total já recebido x a receber, lista "a receber" (ordenada por dias pendente) e "já recebido"; sem auto-refresh (evita gastar API à toa) |
| `/repasses/{order_id}` | Detalhe de 1 pedido: status do repasse, valor líquido, data de liberação (ou pendência), composição completa do DRE incluindo taxas MP extra, alerta de cobranças não classificadas |
| `/custo-fixo` | Calculadora de custo fixo mensal: formulario com categorias predefinidas + gastos livres, ponto de equilibrio (contabil/financeiro) e rateio do custo fixo por produto; seletor de mes `?mes=YYYY-MM` |
| `/custo-fixo/calcular` | POST: salva os custos fixos do mes e redireciona de volta pro GET (padrao PRG) |
| `/debug/order/{order_id}` | JSON bruto do pedido + shipment (usado pra investigar campos novos da API) |
| `/debug/payment/{order_id}` | JSON bruto do(s) pagamento(s) na API do Mercado Pago + shipment com `lead_time` (usado pra investigar conciliação e prazo de entrega) |
| `GET /api/dre-mensal?mes=YYYY-MM` | DRE consolidado do mês em formato contábil (Receita Bruta → Deduções → Lucro Operacional → Custo Fixo → Lucro Líquido Final) + comparação MoM/YoY + meta x realizado; só JSON, consumido pelo módulo `/dre-mensal` e pelo card "Resumo do mês" do `/dashboard` |
| `POST /api/dre-mensal/meta` | Salva a meta de Receita Bruta/Lucro Líquido Final de um mês de competência |
| `POST /api/sync` | Dispara e espera terminar uma sincronização real com a API do ML (botão "Atualizar agora"/"Sincronizar agora" das telas) |
| `GET /api/sync/status` | Status da última sincronização (nunca chama API) - usado pra exibir "atualizado há X min" |
| `GET /sync?next=<url>` | Versão "link clicável" do botão acima, sincroniza e redireciona de volta - usada pelas páginas HTML antigas |
| `GET /api/dre-mensal/export?mes=YYYY-MM&formato=xlsx\|csv\|pdf` | Exporta o DRE Mensal (item 4, 21/07/2026) no formato escolhido - reusa `api_dre_mensal()`, só formata em `app/export_service.py` |
| `GET /api/orders/export?limit=&comp=&custom=&formato=xlsx\|csv\|pdf` | Exporta a tabela de Pedidos (item 4, 21/07/2026) no formato escolhido, respeitando o mesmo seletor "o que compõe a margem" - reusa `api_orders()` |
| `GET /api/alertas/status` | Status do alerta diário de margem crítica (item 5, 21/07/2026): ligado/desligado, configurado ou não, quando foi o último envio |
| `POST /api/alertas/testar` | Força o envio do resumo agora (ignora o horário configurado, mas ainda respeita "já enviado hoje" e "sem pedido crítico") - pra testar o SMTP sem esperar o horário do dia |

## `.env` (variáveis principais)
```
ML_CLIENT_ID=<preenchido com credenciais reais do usuário>
ML_CLIENT_SECRET=<preenchido>
ML_REDIRECT_URI=https://httpbin.org/get
ML_AUTH_DOMAIN=https://auth.mercadolivre.com.br
TAX_RATE=0.04
FLEX_COMPENSATION=11.0
DATABASE_PATH=./data/dre.db
ERP_SOURCE_PATH=D:\Downloads\lista-de-precos_16-07-2026-23-30-05.xls
```

## Como rodar
```
cd Desktop\DRE
venv\Scripts\python.exe -m pip install -r requirements.txt
venv\Scripts\python.exe -m uvicorn app.main:app --reload
```
Abrir `http://localhost:8000`.

## O que já foi testado e confirmado com dados reais pelo usuário
- Login/autenticação completa
- Comissão do ML e frete batendo com pedidos reais
- Custo do produto batendo com a planilha real do ERP
- Detecção de Flex validada com pedido real (`2000017301329924`,
  `logistic_type: self_service`)
- Leitura direta do arquivo local do ERP funcionando (sem upload)
- Cancelados excluídos corretamente do DRE e do dashboard
- Persistência no banco (upsert, sem duplicar)
- Endpoint `api.mercadopago.com/v1/payments/{id}` funciona com o token do
  ML; matemática de `charges_details` bate com `net_received_amount`
  (pedidos `2000017265752288` e `2000017488211768`, 19/07/2026)
- `lead_time.estimated_delivery_time.date` vem preenchido no shipment
  (`x-format-new`) mesmo antes do despacho (pedido `2000017488211768`)
- `money_release_date` vem preenchido mesmo com `money_release_status:
  pending` (mesmo pedido, cartão de crédito, previsão ~28 dias)
- Página `/repasses` (lista "a receber"/"já recebido", detalhe por
  pedido, cards de totais) - usuário rodou local com dados reais e
  aprovou ("Conferi e está tudo certo", 19/07/2026)

## Pendências (ver seções acima pra detalhes)
- **Etapa 8 - Custo Fixo/Ponto de Equilíbrio/rateio por venda em `/orders`**:
  ainda não testada com dados reais. Rodar local, cadastrar os custos
  fixos reais do mês em `/custo-fixo`, e conferir se o ponto de
  equilíbrio, o rateio por produto (em `/custo-fixo`) e o % de custo fixo
  por venda + seletor de margem (em `/orders`) fazem sentido pro negócio
- **Labels amigáveis** (`app/labels.py`, item 11): rodar local e conferir
  visualmente que `/orders` e `/repasses` mostram os termos traduzidos
  (Pago, Enviado, Pronto para envio, etc.) e não os códigos crus da API
- Confirmar se `mp_processing_fee`/`mp_financing_fee` aparecem em outros
  métodos de pagamento além de `account_money`/cartão de crédito (só 2
  exemplos vistos, ambos com essas taxas)
- Confirmar `estimated_delivery_limit`/`estimated_delivery_final` depois
  do despacho (só vistos `null`, num pedido ainda não despachado)
- Confirmar o status `"delivered"` com um pedido real já entregue (usado
  no alerta pra não marcar pedido entregue como atrasado, mas baseado só
  na documentação oficial até agora)
- **Reembolso parcial no `lucro_liquido`** (implementado 21/07/2026, ver
  seção própria acima): falta confirmar com um pedido real que teve
  reembolso parcial - inclusive as 2 simplificações conhecidas (comissão
  não ajustada, imposto não recalculado sobre a receita líquida de
  devolução).

## Sugestões de próximos passos (não solicitados ainda)
- Suporte a múltiplas contas do Mercado Livre
- Revalidar `FLEX_COMPENSATION` periodicamente contra o extrato real

## Quando o sistema virar produto pra vender (multi-cliente) - nota do usuário, 21/07/2026
Hoje o alerta diário de margem crítica (item 5, ver seção própria acima)
manda e-mail só pro próprio usuário (`ALERTAS_EMAIL_DESTINO` fixo no
`.env`, single-tenant). **Quando o sistema for colocado à venda pra
outros clientes**, o usuário pediu pra lembrar de mudar esse fluxo: cada
cliente cadastra o próprio e-mail (em vez de um valor fixo no `.env`), e o
sistema manda o relatório/alerta pra esse e-mail cadastrado. Implica,
nessa hora, repensar `ALERTAS_EMAIL_DESTINO` como um campo por
usuário/conta (banco, não `.env`) - guardado aqui pra não esquecer quando
chegar a etapa de multi-tenant/venda do produto. Nenhuma mudança de
código feita agora - é só um lembrete pro futuro.

## Nota sobre o ambiente de desenvolvimento
Este projeto foi construído com Claude (Cowork). O sandbox de testes do
Claude não tem acesso à internet pública (bloqueio de rede) nem ao
ambiente Windows do usuário — por isso, toda mudança de código é testada
com dados mockados/reais (fornecidos pelo usuário via `/debug/order`) no
sandbox antes de ser aplicada nos arquivos reais em
`C:\Users\guga\Desktop\DRE`, e o usuário quem roda e confirma no
ambiente real dele.
