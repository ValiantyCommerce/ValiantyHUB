# Valianty HUB

Painel financeiro automatizado pro Mercado Livre: DRE por pedido, DRE
consolidado mensal, custo fixo/ponto de equilíbrio, conciliação de
repasses (Mercado Pago), dashboard com gráficos, exportação de relatórios
e alerta diário de margem crítica por e-mail. Roda 100% local, sem
deploy em servidor.

> Este README é só o ponto de entrada rápido. Para o histórico completo
> de decisões de negócio, fórmulas do DRE e descobertas da API do
> Mercado Livre/Mercado Pago, ver **`CONTEXT.md`**. Para a arquitetura
> do sistema (backend + frontend, convenções, como adicionar um módulo
> novo), ver **`ARCHITECTURE.md`**.

## Stack

| Serviço | Stack | Porta |
|---|---|---|
| Backend | Python 3.13 + FastAPI + SQLite | 8000 |
| Frontend (HUB) | Next.js 16 (App Router) + TypeScript + Tailwind v4 | 3000 |

## Setup

**Backend:**
```bash
cd Desktop\DRE
venv\Scripts\python.exe -m pip install -r requirements.txt
```

Copie `.env.example` para `.env` e preencha (credenciais do Mercado
Livre já vêm preenchidas no seu `.env` local - ver comentários no
`.env.example` para o que cada variável faz, inclusive as opcionais de
alerta por e-mail).

**Frontend:**
```bash
cd Desktop\DRE\web
npm install
```

## Rodar

```bash
# Terminal 1 - backend
cd Desktop\DRE
venv\Scripts\python.exe -m uvicorn app.main:app --reload

# Terminal 2 - frontend
cd Desktop\DRE\web
npm run dev
```

Abrir `http://localhost:3000` (o HUB). O backend em `http://localhost:8000`
precisa estar rodando - sem ele, cada módulo mostra um alerta visível de
"backend indisponível".

Primeira vez: conectar a conta do Mercado Livre em
`http://localhost:8000/login`.

## Módulos (grupo Financeiro)

- **Custo Fixo** (`/custo-fixo`) - calculadora de custo fixo mensal,
  ponto de equilíbrio (contábil/financeiro) e rateio por produto.
- **DRE** (`/dre`) - tabela de pedidos com DRE completo por venda,
  seletor de "o que compõe a margem exibida", exportável (Excel/CSV/PDF).
- **DRE Mensal** (`/dre-mensal`) - DRE consolidado do mês (formato
  contábil Receita Bruta → Deduções → Lucro Líquido), comparação com o
  mês anterior e com o mesmo mês do ano passado, meta de margem,
  exportável.
- **Dashboard** (`/dashboard`) - KPIs, gráficos (composição, margem,
  Pareto/ABC, canal de envio, dispersão), ranking de produtos, resumo do
  DRE Mensal e status do alerta de margem crítica.
- **Repasse ML** (`/repasse-ml`) - conciliação de repasses com o Mercado
  Pago: valor líquido recebido, status/data de liberação, alerta de
  prazo de entrega estourado.

Sincronização com a API do Mercado Livre roda sozinha em background no
backend (a cada 5 min) - as telas sempre leem do banco local, nunca
esperam uma chamada de API pra abrir.

## Estado do projeto

Ver a seção "Status" no final de `CONTEXT.md` para o que já foi
confirmado com dados reais do usuário vs. o que ainda está pendente de
confirmação.
