# ARCHITECTURE.md — Valianty HUB

> Leia este arquivo (junto com `web/lib/modules-registry.ts`) sempre que for
> adicionar um modulo novo ao HUB. Ele documenta a convencao de pastas, o
> padrao de integracao e as decisoes de design ja tomadas — a ideia e nunca
> redesenhar navegacao/tema/layout do zero.
>
> Para o historico de decisoes de negocio do DRE (formulas, descobertas da
> API do ML/Mercado Pago, etapas ja confirmadas com dados reais), ver
> `CONTEXT.md` — esse arquivo continua sendo a fonte de verdade do backend.

## Visao geral: dois servicos, um so roda local

O HUB e composto por dois processos rodando 100% na maquina do usuario, sem
deploy em servidor:

| Servico | Stack | Porta | Dono de |
|---|---|---|---|
| Backend | Python 3.13 + FastAPI + SQLite | 8000 | Toda a logica de negocio, OAuth com o Mercado Livre, calculo de DRE, conciliacao com o Mercado Pago, banco de dados |
| Frontend (HUB) | Next.js 16 (App Router) + TypeScript + Tailwind v4 | 3000 | Interface visual — le e mostra os dados do backend, nao guarda nem calcula nada sozinho |

### Por que nao reescrever tudo em TypeScript

O backend Python ja tinha meses de investigacao validada com dinheiro real
(comissao do ML, frete, Flex, conciliacao com Mercado Pago, prazos de
entrega — tudo documentado em `CONTEXT.md`). Reescrever essa logica em
TypeScript arriscaria reintroduzir bugs ja corrigidos. Decisao (confirmada
com o usuario em 19/07/2026): o FastAPI continua sendo o backend; o
Next.js e so a camada visual, consumindo endpoints JSON.

Consequencia direta na estrutura: o Next.js **nao tem** `/lib/integrations/`
nem `/lib/db/` como uma stack Next.js "tipica" teria — ele nao fala com
marketplace nenhum nem com o SQLite diretamente. Toda comunicacao passa por
`web/lib/api-client.ts`, que chama o FastAPI local.

### Como rodar os dois

```bash
# Terminal 1 — backend (porta 8000)
cd Desktop\DRE
venv\Scripts\python.exe -m uvicorn app.main:app --reload

# Terminal 2 — frontend (porta 3000)
cd Desktop\DRE\web
npm install    # so na primeira vez / quando package.json mudar
npm run dev
```

Abrir `http://localhost:3000`. O backend precisa estar rodando pro HUB
mostrar dado real — se nao estiver, cada modulo mostra um alerta visivel de
"backend indisponivel" (nunca esconde o problema nem mostra dado
desatualizado como se fosse atual).

## Estrutura de pastas

```
Desktop/DRE/
├── app/                      # Backend FastAPI (inalterado na logica —
│                              # so ganhou endpoints JSON novos, ver abaixo)
├── data/dre.db                # SQLite — dono e o backend
├── CONTEXT.md                 # Historico de decisoes de negocio do DRE
├── ARCHITECTURE.md             # Este arquivo
└── web/                       # Frontend do HUB (Next.js)
    ├── app/
    │   ├── layout.tsx           # Root layout: fontes, ThemeProvider, AppShell
    │   ├── globals.css           # Tokens de tema (Tailwind v4, CSS-first)
    │   ├── (lobby)/page.tsx       # Rota "/" — hero, AmbientBackground,
    │   │                            QuickStats, cards de grupo (cascata)
    │   ├── [group]/page.tsx        # Rota dinamica: /financeiro, futuros
    │   │                            grupos — grid com animacao cascata
    │   ├── custo-fixo/page.tsx      # Modulo Custo Fixo (1o item de Financeiro)
    │   ├── dre/page.tsx             # Modulo DRE (pedidos)
    │   ├── dre-mensal/page.tsx       # Modulo DRE Mensal (item 2/3, 21/07/2026)
    │   ├── dashboard/page.tsx        # Modulo Dashboard
    │   └── repasse-ml/page.tsx       # Modulo Repasse ML
    ├── components/
    │   ├── ui/                   # Primitivos estilo shadcn/ui (Button, Card,
    │   │                          # Badge, Table, Tabs, Checkbox, Alert, Input...)
    │   ├── shell/                 # Sidebar, Header, AppShell, tema, icones
    │   ├── shared/                 # StatCard, MargemBadge, ApiErrorAlert,
    │   │                            # PageToolbar, AnimatedModuleGrid,
    │   │                            # AnimatedNumber — reusados entre modulos
    │   ├── lobby/                   # AmbientBackground, QuickStats (so lobby)
    │   └── dashboard/               # charts.tsx (graficos so do Dashboard)
    └── lib/
        ├── modules-registry.ts       # Registro central dos modulos e grupos
        ├── api-client.ts              # Client HTTP fino pro backend FastAPI
        ├── use-api.ts                  # Hook de fetch c/ loading/erro/polling
        │                                # + onSuccess (stale-while-revalidate)
        ├── motion.ts                    # EASE_OUT_EXPO tipado p/ framer-motion
        ├── types.ts                     # Tipos espelhando o JSON do backend
        ├── format.ts                     # Formatacao pt-BR (moeda, %, data)
        ├── chart-colors.ts                # Paleta fixa dos graficos
        └── utils.ts                        # cn() (merge de classes Tailwind)
```

## Regra de ouro: como adicionar um modulo novo

1. Ler este arquivo e `web/lib/modules-registry.ts` primeiro.
2. Criar a pasta `web/app/<slug>/page.tsx` (mais `error.tsx`, seguindo o
   padrao dos modulos existentes).
3. Se o modulo precisa de dado que o backend ainda nao expoe em JSON,
   adicionar um endpoint `GET /api/<algo>` no arquivo de rotas Python
   correspondente (`app/*.py`), **reaproveitando** as funcoes de calculo
   que ja existem (ex.: `dashboard.py`, `dre.py`) em vez de duplicar
   logica. Nunca alterar o comportamento das rotas HTML existentes.
4. Registrar o modulo em `web/lib/modules-registry.ts` (nome, icone, rota,
   descricao, status). Se o icone escolhido nao existir ainda, adicionar em
   `web/components/shell/module-icon.tsx` primeiro.
5. O lobby e a sidebar **leem o registro dinamicamente** — nao precisam ser
   editados na mao pra um modulo novo aparecer.
6. Atualizar este arquivo se a estrutura de dados ou o padrao mudar.

Um modulo novo = 1 pasta em `app/` + 1 entrada no registro. Nada de
redesenhar sidebar, tema ou layout — eles ja sao compartilhados via
`components/shell/app-shell.tsx`.

## Grupos de modulos (lobby)

A pedido do usuario (20/07/2026), o lobby nao mostra mais 1 card por
modulo — mostra 1 card por **grupo** (`moduleGroups` em
`modules-registry.ts`). Hoje existe 1 grupo, `financeiro`, contendo
`custo-fixo`, `dre`, `dashboard` e `repasse-ml`, nessa ordem. Clicar no
card do grupo abre `/[group]` (rota dinamica generica em
`app/[group]/page.tsx`), que lista os modulos daquele grupo como cards
individuais com **animacao em cascata** (`AnimatedModuleGrid`, ver abaixo).

**Ordem dentro do grupo importa:** a ordem de exibicao segue a ordem de
declaracao em `modulesRegistry` (array), nao ha sort automatico. `custo-fixo`
foi colocado **primeiro** no array a pedido explicito do usuario (20/07/2026
— e a tela que ele mais usa pra decidir preco/ponto de equilibrio antes de
olhar o resto). Ao adicionar um modulo novo num grupo existente, considere
se ele deve vir antes ou depois dos demais e posicione no array de acordo.

**Adicionar um grupo novo** (ex.: "Estoque", "Operacao") = so uma entrada
nova em `moduleGroups`, nenhuma pasta nova — a rota `/[group]` ja atende
qualquer slug cadastrado. Modulo sem `group` definido continua aparecendo
como card individual direto no lobby (`getStandaloneModules()`).

A sidebar segue o mesmo agrupamento, mas em formato **accordion**
(`components/shell/sidebar.tsx`, atualizado 20/07/2026 a pedido do
usuario): o cabecalho do grupo e um `<button>` (nao um link) — clicar nele
so abre/fecha (slide down/up, `AnimatePresence` + `height: "auto"`) a
lista de modulos daquele grupo, sem navegar. O grupo abre sozinho quando a
pessoa entra direto numa pagina de um modulo dele (ex.: link direto pra
`/dre`), mas depois disso o estado aberto/fechado fica sob controle da
pessoa. A pagina de overview do grupo (`/[group]`, com a animacao cascata)
continua acessivel pelo card correspondente no lobby. Nao existe mais item
"Lobby" separado na sidebar — clicar na marca "Valianty HUB" no topo ja
volta pra `/`.

**Adicionar um grupo novo na sidebar** nao exige nenhum codigo extra alem
da entrada em `moduleGroups` — o accordion, o icone e o estado de
aberto/fechado ja sao genericos por grupo.

## `modules-registry.ts`

```ts
interface ModuleDefinition {
  slug: string;
  name: string;
  description: string;
  icon: string;              // chave em components/shell/module-icon.tsx
  route: string;
  status: "active" | "beta" | "coming-soon";
}
```

Estado atual: `custo-fixo`, `precificacao`, `dre`, `dre-mensal`, `dashboard`
e `repasse-ml`, todos `status: "active"`. `precificacao` (22/07/2026) foi
posicionado logo apos `custo-fixo` - e outra ferramenta de "decidir antes
de vender/publicar", mesmo espirito.

## Padrao de integracao com o backend

Toda chamada do frontend passa por `lib/api-client.ts::apiGet<T>(path)` —
nunca `fetch()` cru espalhado pelos componentes. Erros de rede ou do
backend viram `ApiError` (com flag `offline` quando o backend nem respondeu)
e sao tratados de forma visivel via `<ApiErrorAlert>`, nunca escondidos.

O hook `useApiQuery<T>(path, { intervalMs, onSuccess })` centraliza
loading, erro, refresh manual e polling automatico (usado no DRE e no
Dashboard, que tinham auto-refresh de 60s na versao HTML antiga; o
Repasse ML **nao** usa polling automatico de proposito — cada
sincronizacao pode gastar uma chamada extra na API do Mercado Pago por
pedido pendente, mesma logica que ja existia na pagina HTML).

### v3 — sincronizacao em background no backend, frontend so consome status (21/07/2026)

As duas versoes anteriores (`sync=1` toda carga, depois "stale-while-
revalidate" com `sync=1` so na 1a carga) ainda faziam o **backend**
disparar uma busca real e SERIAL na API do ML sempre que uma tela era
aberta - so adiavam ou escondiam a espera, nao eliminavam as chamadas. A
pedido do usuario (21/07/2026, ver CONTEXT.md "Sincronizacao em
background"), a arquitetura mudou de raiz:

- O **backend** passou a ter sua propria rotina de sincronizacao
  (`app/sync_service.py`), independente de qualquer requisicao HTTP: roda
  automaticamente a cada 5 min (`asyncio.create_task` no `startup` do
  FastAPI) e sob demanda via `POST /api/sync`. Ela busca varios pedidos em
  **paralelo** (nao mais serial) e pula pedidos ja totalmente resolvidos
  (sem gastar API neles de novo) - ver CONTEXT.md pros detalhes de cache e
  concorrencia.
- **Todas as rotas GET** (`/api/orders`, `/api/dashboard`,
  `/api/lobby-kpis`, `/api/repasses`) **nunca mais chamam a API do ML** -
  so leem o SQLite (sempre instantaneo). O parametro `sync=` continua
  aceito por compatibilidade mas e ignorado nelas.
- O **frontend** nao dispara mais sincronizacao nenhuma sozinho. O hook
  `web/lib/use-sync-status.ts` (`useSyncStatus()`) so consulta
  `GET /api/sync/status` (polling a cada 15s, nunca chama API do ML) pra
  mostrar "Dados sincronizados ha X min" (`<SyncStatusBanner>`,
  `web/components/shared/sync-status-banner.tsx`) e expoe `triggerSync()`
  (chama `POST /api/sync`, espera terminar) pro botao "Atualizar agora"
  de cada pagina. Isso substituiu o padrao antigo `syncFlag`/`syncing`
  que existia em `dre/page.tsx`, `dashboard/page.tsx` e
  `repasse-ml/page.tsx` (cada pagina disparava sua propria "1a
  sincronizacao real" via `sync=1` na montagem via `useEffect` - nao faz
  mais sentido, ja que o backend ignora esse parametro agora).
- Auto-refresh de 60s (DRE e Dashboard) e trocas de filtro continuam
  chamando o backend normalmente, so que agora isso e sempre uma leitura
  pura do banco (rapida por natureza, nao precisa de nenhum tratamento
  especial).

O modulo Custo Fixo continua nao precisando de nada disso — os endpoints
dele (`/api/custo-fixo`) so leem/escrevem no SQLite local, nunca chamam a
API do ML/MP.

Se um modulo novo precisar de dado de uma API externa lenta, seguir o
mesmo padrao: a sincronizacao vive no backend (rotina propria, nao presa
a nenhuma requisicao HTTP), as rotas GET so leem o banco, e o frontend so
consome `GET /api/sync/status` + `POST /api/sync` via `useSyncStatus()`
(reaproveitar o hook existente, nao criar um novo).

### Endpoints JSON adicionados nesta sessao (aditivos, nao mudam HTML)

| Endpoint | Modulo | Reaproveita |
|---|---|---|
| `GET /api/orders?limit&comp&custom&sync` | DRE | `dre.extract_order_financials`, `orders.py::COMPONENTES_MARGEM`, rateio de custo fixo; retorna `status_label` (traduzido, nunca o codigo cru da API) |
| `GET /api/dashboard?limit&periodo&sync` | Dashboard | `dashboard.get_dashboard_data` (identico ao usado por `/dashboard` HTML) |
| `GET /api/repasses?limit&sync` | Repasse ML | `storage.list_repasses`, `list_repasses_erro`, `list_repasses_atrasados`, `get_repasses_totais` |
| `GET /api/custo-fixo?mes=YYYY-MM` | Custo Fixo | `custo_fixo.calcular_totais/calcular_ponto_equilibrio/ratear_por_produto`, `dashboard.get_dados_do_mes` |
| `POST /api/custo-fixo` | Custo Fixo | `custo_fixo.calcular_totais`, `storage.save_custo_fixo` — body JSON `{mes_referencia, categorias, extras}` |
| `GET /api/lobby-kpis?range=7d\|30d\|90d\|12m&sync` | Lobby | `dashboard.get_lobby_data` (novo) — KPIs hoje/7d/30d/YTD com `variacao_pct` vs periodo anterior equivalente + serie diaria do intervalo escolhido. `sync=0` por padrao (diferente de `/api/dashboard`) — o lobby nunca deve esperar sincronizacao real com o ML. |
| `GET /api/dre-mensal?mes=YYYY-MM` | DRE Mensal + card "Resumo do mes" do Dashboard | `dashboard.get_dre_mensal` (novo, 21/07/2026 — nucleo do DRE do mes, reaproveitado tambem pros meses de comparacao MoM/YoY, sem fallback de historico, diferente de `get_dados_do_mes`). Tambem devolve `meta`/`realizado_vs_meta` (item 3) e `comparacao_mom`/`comparacao_yoy`. So JSON, sem versao HTML. |
| `POST /api/dre-mensal/meta` | DRE Mensal | `storage.save_meta_mensal` — salva meta de Receita Bruta (R$) e Margem Liquida Final (%) de 1 mes, devolve a mesma resposta de `GET /api/dre-mensal` atualizada. |
| `GET /api/dre-mensal/export?mes&formato=xlsx\|csv\|pdf` | DRE Mensal | `app/export_service.py` (novo, item 4, 21/07/2026) — reusa `api_dre_mensal()`, so formata o download (`openpyxl`/csv nativo/`reportlab`). `Content-Disposition: attachment`. |
| `GET /api/orders/export?limit&comp&custom&formato=xlsx\|csv\|pdf` | DRE (pedidos) | `app/export_service.py` — reusa `api_orders()`, mesmo seletor "o que compoe a margem". |
| `GET /api/sync/status` / `POST /api/sync` / `GET /sync?next=` | Global (banner de sync) | `app/sync_service.py` — ver secao "v3" acima. |
| `GET /api/alertas/status` / `POST /api/alertas/testar` | Dashboard (card de alerta) | `app/alerts_service.py` (novo, item 5, 21/07/2026) — resumo diario por e-mail (SMTP Gmail) quando ha pedido com margem critica nas ultimas 24h; loop de background separado (`background_alertas_loop`, checa a cada 10 min), desligado por padrao (`ALERTAS_EMAIL_ATIVO=0`). |
| `GET /api/precificacao?limit` / `POST /api/precificacao` | Precificacao | `app/precificacao.py` (novo, 22/07/2026 — ver CONTEXT.md) — calculadora de preco (Modo A "preco->margem" / Modo B "margem->preco"), Classico x Premium lado a lado. `POST` calcula, persiste (`storage.save_precificacao`) e devolve o resultado + historico atualizado (padrao PRG-like). |
| `GET /api/precificacao/mlb-info?mlb&preco` | Precificacao | `precificacao.buscar_comissao_mlb` — pre-preenche comissao Classico/Premium a partir de um link/MLB colado (hipotese do endpoint `listing_prices` AINDA NAO confirmada com dado real, ver CONTEXT.md pendencia 1). |

Todos testados no sandbox com `TestClient` do FastAPI e pedidos sinteticos
(2 SKUs, 1 pago, 1 cancelado) antes de aplicar — os totais batem com o
calculo manual (mesma conferencia que o proprio projeto ja fazia pra cada
etapa, ver `CONTEXT.md`). CORS liberado em `app/main.py` só para
`localhost:3000`/`127.0.0.1:3000` (uso 100% local).

## Integracoes de marketplace/banco — estado atual

| Integracao | Status | Onde vive |
|---|---|---|
| Mercado Livre | Funcionando, confirmado com dados reais | `app/ml_client.py`, `app/auth.py` (backend) |
| Mercado Pago | Funcionando, confirmado com dados reais — reaproveita o token OAuth do ML, nao e um cadastro separado | `app/conciliacao_routes.py` (backend) |
| Shopee | Nao implementada — sem codigo, sem credencial no `.env` | — |
| TikTok Shop | Nao implementada — sem codigo, sem credencial no `.env` | — |
| Inter (banco) | Nao implementada — sem codigo, sem credencial no `.env` | — |

Decisao do usuario (19/07/2026): Shopee/TikTok/Inter **nao aparecem** no
lobby como "em breve" — so entram no `modules-registry.ts` quando forem
pedidas de fato, com credenciais em maos.

Quando uma integracao nova for pedida: o cliente de API dela entra em
`Desktop/DRE/app/<nome>.py` (mesmo padrao de `ml_client.py`), **nao** em
`web/lib/`. O Next.js continua sem falar com marketplace nenhum
diretamente — sempre via endpoint JSON do backend.

## Schema de dados (SQLite — dono e o backend, nao o frontend)

Banco: `Desktop/DRE/data/dre.db`, gerenciado por `app/storage.py`. Tabelas:
`tokens`, `oauth_state`, `orders_dre` (historico de DRE por pedido, upsert
por `order_id`), `custos_fixos`. Colunas detalhadas em `CONTEXT.md`.

O frontend **nao tem schema proprio nem migracao propria** — nao acessa o
SQLite diretamente em nenhuma hipotese, so consome os endpoints JSON.

## Decisoes de design (frontend)

- **REGRA DE MARCA (obrigatoria, definida 21/07/2026): so tons dark +
  verde esmeralda. Nada de tom quente/amarelado/dourado.** Vale pra
  qualquer tela nova ou ajuste. Historico das paletas ja rejeitadas pelo
  usuario (nao reintroduzir): (1) azul/indigo/roxo, (2) dourado/ouro,
  (3) fundo com hue quente 75/85 que deixava tudo amarelado. A regra tambem
  esta em `CONTEXT.md`.
- **Tema escuro como padrao**, com toggle pra claro (`next-themes`,
  `attribute="class"`, `defaultTheme="dark"`). Tokens semanticos definidos
  em `app/globals.css` (Tailwind v4, CSS-first — sem `tailwind.config.js`):
  `background`, `foreground`, `card`, `border`, `muted`, `accent`,
  `accent-2`, `success`, `warning`, `danger`. Nunca usar hex cru dentro de
  componente — sempre a classe utilitaria do token (`bg-card`,
  `text-danger` etc.), pra uma paleta nova se propagar sozinha por todo o
  app sem precisar tocar em componente nenhum.
  **Paleta atual:** fundo preto/quase-preto **neutro com leve tinta
  esverdeada** — os tokens neutros (`--background`, `--card`, `--muted`,
  `--border`, `--sidebar`) usam hue 165 com chroma baixissima (0.006-0.012),
  entao leem como "preto/cinza esverdeado", **nunca amarelado**; o preto nao
  e puro de proposito (evita "smear" em tela OLED). `--accent` = **verde
  esmeralda** (`#00d994` aprox. em dark), `--accent-2` = ciano/teal — a
  dupla usada nos blobs do brilho ambiente, no `gradient-text` e nos
  graficos. `--success` (verde-grama, hue 145) e `--danger` (vermelho)
  ficam reservados pras setas de alta/queda dos KPIs — nao usar `--accent`
  pra isso (nao confundir "cor de marca" com "sinal de variacao"); por isso
  o esmeralda do accent (hue 162) e propositalmente diferente do success.
- **Brilho ambiente (`components/lobby/ambient-background.tsx`)**: camada de
  blobs esmeralda/teal desfocados (`.blob-1..4`, `filter: blur(90px)`)
  renderizada no **AppShell** (nao mais so no lobby), como `absolute inset-0`
  dentro da coluna de conteudo (`relative`), cobrindo a area inteira a
  direita da sidebar atras de TODAS as telas — pedido do usuario
  (21/07/2026: "coloca esse efeito verde na tela toda" + "esta cortando").
  Antes ficava preso no container `max-w-6xl overflow-hidden` do lobby, que
  recortava os blobs numa borda reta (a sensacao de "cortado"). Uma vinheta
  radial suaviza as quinas. O padrao de grade/quadriculado que existia atras
  dos blobs foi removido. Dentro dos modulos as tabelas/cards continuam com
  fundo opaco (`bg-card`), entao o brilho so aparece nas margens — densidade
  de dado preservada.
- **Numeros financeiros**: classe `.font-tabular` (Geist Mono +
  `font-variant-numeric: tabular-nums`) — colunas de tabela alinham e
  leitura de valor fica mais rapida.
- **Navegacao (lobby/sidebar/header)**: poucos elementos, hierarquia clara.
  **Dentro de cada modulo**: densidade de informacao — tabelas completas,
  variacoes percentuais, filtros por periodo, nada simplificado "pra
  parecer bonito".
- **Componentes-base** em `components/ui/` seguem o padrao shadcn/ui
  (Button, Card, Badge, Table, Skeleton, Tabs, Checkbox, Alert, Separator),
  escritos a mao porque o CLI oficial (`npx shadcn@latest init`) depende de
  uma chamada de rede pra `ui.shadcn.com` que nao funcionou no ambiente de
  build usado nesta sessao. Na maquina do usuario (com internet normal),
  `npx shadcn@latest add <componente>` deve funcionar normalmente pra
  adicionar componentes novos — só confirmar que o `components.json` local
  aponta pros aliases certos (`@/components`, `@/lib/utils`) antes.
- **Graficos**: Recharts (diferente do Chart.js usado na versao HTML
  antiga) — foi a troca mais direta pra um dashboard React declarativo.
  Paleta fixa em `lib/chart-colors.ts`, mantendo as mesmas cores da versao
  anterior (verde=lucro, vermelho=comissao, laranja=frete, roxo=custo do
  produto, cinza=imposto) pra continuidade visual.
- **Lobby**: grid responsivo (`grid-cols-1 sm:grid-cols-2 lg:grid-cols-3
  xl:grid-cols-4`), pensado pra crescer alem dos 3 modulos atuais sem
  precisar mudar layout.
- **KPIs do lobby** (`components/lobby/quick-stats.tsx`, reescrito
  20/07/2026): 4 cards fixos — hoje, 7 dias, 30 dias, ano corrente (YTD) —
  cada um com valor absoluto (`AnimatedNumber`) + badge de variacao % vs o
  periodo anterior equivalente (seta pra cima/verde ou pra baixo/vermelho;
  "—" quando nao ha base de comparacao). Abaixo, grafico de faturamento
  diario com seletor de intervalo (7d/30d/90d/12m — `Tabs`) mais pedidos
  totais e ticket medio do intervalo escolhido. Dados vem de
  `GET /api/lobby-kpis` (`sync=0` sempre — ver tabela de endpoints acima).
  Indicadores de "tempo real": relogio ticando a cada segundo no cabecalho
  do lobby, ponto pulsante "Painel ao vivo" e um segundo ponto com anel
  expandindo (`animate-ping`) ao lado do titulo do grafico.

## Controle de versao (GitHub)

Repo: `https://github.com/ValiantyCommerce/ValiantyHUB` (branch `main`).
Primeiro push feito em 21/07/2026, unindo o commit inicial que ja existia
la (so backend, DRE + Dashboard) com a versao completa atual (backend
atualizado + todo o frontend Next.js) via merge com `--allow-unrelated-histories
-X ours` — o commit antigo continua no historico como ancestral, nada foi
sobrescrito com force-push.

**Quando o usuario pedir pra "subir uma versao nova"/"subir pro GitHub":**
1. Ler `GITHUB_TOKEN` e `GITHUB_REPO_URL` do arquivo `.git-push-token` na
   raiz do projeto (`Desktop/DRE/.git-push-token`, fora do git — esta no
   `.gitignore`). **Nunca copiar o valor do token pra nenhum arquivo
   rastreado pelo git** (nem aqui, nem em `CONTEXT.md`, nem em codigo).
2. `git add -A && git commit -m "<resumo do que mudou>"`.
3. Push autenticado sem deixar o token gravado em `.git/config`: usar o
   token so na URL do comando (`git push
   https://<token>@github.com/ValiantyCommerce/ValiantyHUB.git main`), nao
   com `git remote set-url` (isso gravaria o token em texto puro no
   `.git/config`, que fica em disco indefinidamente).
4. Depois de qualquer commit/push, explicar em texto pro usuario tudo que
   mudou nessa atualizacao (ele pede isso sempre).
5. Se o token algum dia parar de funcionar (revogado/expirado), avisar o
   usuario e pedir um novo — nunca inventar/reusar um token antigo.

**Nota sobre o ambiente sandbox usado nas sessoes:** a pasta montada do
Windows tem uma particularidade — comandos git que precisam escrever no
`.git` (`add`, `commit`, `merge`) ocasionalmente deixam arquivos
`*.lock` orfaos (`index.lock`, `HEAD.lock`, `ORIG_HEAD.lock`) porque o
mount as vezes falha em apagar o lock antigo (`Operation not permitted`,
o mesmo problema ja documentado abaixo pra `rm`). Se um comando git
reclamar "Unable to create .git/X.lock: File exists", mover (`mv`, nao
`rm`) o `.lock` orfao pra outro nome dentro do mesmo `.git/` e tentar de
novo — geralmente resolve. Depois de um merge/commit que reportou warnings
de "unable to unlink" mas ainda assim criou o commit (`git log` confirma),
o estado costuma estar correto mesmo com o warning — so limpar os
`*.lock`/`MERGE_HEAD` orfaos que sobraram antes do proximo comando.

## Pendencias / proximos passos

- **`npm install` na pasta `web/` precisa rodar no Windows do usuario.**
  O ambiente de build usado nesta sessao (sandbox Linux montando a pasta
  do Windows) nao conseguiu instalar `node_modules` direto na pasta
  montada (erros de permissao do lado do mount ao gravar/apagar arquivos).
  O app foi construido e validado (build + lint + typecheck limpos, testes
  funcionais dos 3 endpoints novos) numa copia local, e so o codigo-fonte
  (sem `node_modules`) foi copiado pra `Desktop/DRE/web`. Rodar
  `npm install` normalmente resolve.
- Depois do `npm install`, rodar `npm run dev` e conferir visualmente os 3
  modulos com o backend rodando e dados reais do Mercado Livre — o que foi
  validado ate agora usou pedidos sinteticos via `TestClient`, nao a
  interface renderizada com dado real.
- **Sincronizacao em background (21/07/2026)**: os arquivos novos do
  frontend (`web/lib/use-sync-status.ts`,
  `web/components/shared/sync-status-banner.tsx`) e os 3 modulos que os
  usam (`dre/page.tsx`, `dashboard/page.tsx`, `repasse-ml/page.tsx`) so
  foram validados por leitura de codigo - o `npm install`/`npm run build`
  nao rodou nesta sessao (mesma limitacao do item acima). Rodar
  `npm run build` (ou `npm run dev` + abrir cada modulo) local pra
  confirmar que compila sem erro de TypeScript e que o botao "Atualizar
  agora"/"Sincronizar agora" e o texto "Dados sincronizados ha X min"
  aparecem corretamente.
- **DRE Mensal + reembolso + MoM/YoY/metas (21/07/2026)**: mesma ressalva
  acima pros arquivos novos `web/app/dre-mensal/page.tsx`,
  `web/components/shared/variacao-badge.tsx`, e pro card "Resumo do mes"
  adicionado em `web/app/dashboard/page.tsx` - so validados por leitura de
  codigo + os testes do backend (`TestClient`), nao por build/render real.
- `/erp` continua existindo so como pagina HTML no backend — nao virou
  modulo do HUB ainda (`/custo-fixo` ja virou, ver `modules-registry.ts`).
  Pode ser pedido como modulo novo quando fizer sentido (regra de ouro
  acima).
- **Itens 4/5/6 do modulo financeiro (21/07/2026)**: exportar DRE
  (`ExportButton`, `web/lib/number-input.ts` reaproveitado), card de
  alerta de margem critica no Dashboard, e o campo de aliquota de imposto
  em `/custo-fixo` - mesma ressalva de sempre: validados por leitura de
  codigo + testes de backend (`TestClient`, SMTP mockado), nao por
  build/render real no navegador. Rodar `npm run build` e conferir
  visualmente.
- Shopee, TikTok Shop, Inter: aguardando credenciais e pedido explicito do
  usuario antes de qualquer codigo.
- **Calculadora de Precificacao (22/07/2026)**: `web/app/precificacao/
  page.tsx` foi validado com `tsc --noEmit` (limpo, sem erro de
  TypeScript — `node_modules` ja existia nesta sessao) + testes de backend
  via `TestClient` com `ml_client` mockado, mas **nao** por
  `npm run build`/`npm run dev` real no navegador. Falta o usuario: (1)
  rodar local e conferir visualmente o formulario, os 2 cards de resultado
  e o historico; (2) colar um MLB real pra confirmar (ou corrigir) a
  hipotese do endpoint de comissao — ver CONTEXT.md, secao "Calculadora de
  Precificacao", pendencias 1 e 2 (endpoint de comissao e regra do Full
  Super, respectivamente).
