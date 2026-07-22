# Contexto do projeto - DRE Automatizado Mercado Livre

> Leia este arquivo no início de qualquer nova conversa sobre este projeto.
> Ele resume decisões, descobertas e o estado atual pra não repetir trabalho
> já feito (principalmente investigações que exigiram dados reais da API).

## Status: funcional, Etapas 1 a 5 completas e confirmadas pelo usuário.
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
- Modelar o efeito de reembolso parcial no `lucro_liquido` (ainda só
  capturamos o valor, não ajustamos o cálculo)

## Sugestões de próximos passos (não solicitados ainda)
- Exportar o DRE em Excel/CSV pra contabilidade
- Alertas automáticos (e-mail/WhatsApp) quando algum pedido cair em
  margem crítica
- Suporte a múltiplas contas do Mercado Livre
- Revalidar `FLEX_COMPENSATION` periodicamente contra o extrato real

## Nota sobre o ambiente de desenvolvimento
Este projeto foi construído com Claude (Cowork). O sandbox de testes do
Claude não tem acesso à internet pública (bloqueio de rede) nem ao
ambiente Windows do usuário — por isso, toda mudança de código é testada
com dados mockados/reais (fornecidos pelo usuário via `/debug/order`) no
sandbox antes de ser aplicada nos arquivos reais em
`C:\Users\guga\Desktop\DRE`, e o usuário quem roda e confirma no
ambiente real dele.
