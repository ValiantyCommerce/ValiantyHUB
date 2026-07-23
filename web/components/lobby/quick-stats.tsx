"use client";

import { useState } from "react";
import { motion } from "framer-motion";
import { TrendingUp, TrendingDown, Minus, Activity } from "lucide-react";
import { AreaChart, Area, ResponsiveContainer, Tooltip, XAxis, CartesianGrid } from "recharts";
import { useApiQuery } from "@/lib/use-api";
import type { LobbyKpisResponse, LobbyRange, KpiComVariacao } from "@/lib/types";
import { formatCurrencyBRL, formatDate, formatNumber } from "@/lib/format";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { Tabs, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { Badge } from "@/components/ui/badge";
import { AnimatedNumber } from "@/components/shared/animated-number";
import { EASE_OUT_EXPO } from "@/lib/motion";

const itemVariants = {
  hidden: { opacity: 0, y: 16 },
  show: { opacity: 1, y: 0, transition: { duration: 0.5, ease: EASE_OUT_EXPO } },
};

const RANGES: { value: LobbyRange; label: string }[] = [
  { value: "7d", label: "7 dias" },
  { value: "30d", label: "30 dias" },
  { value: "90d", label: "90 dias" },
  { value: "12m", label: "12 meses" },
];

/**
 * Painel de faturamento do lobby: 4 KPIs fixos (hoje/7d/30d/YTD) com
 * variacao % vs o periodo anterior equivalente, e um grafico de faturamento
 * diario com seletor de intervalo (7d/30d/90d/12m) + pedidos totais e
 * ticket medio do periodo escolhido.
 *
 * Usa sync=0 de proposito: o lobby e a primeira tela que a pessoa ve,
 * entao NUNCA deve disparar uma sincronizacao real com a API do ML (isso e
 * lento e fica pro usuario decidir dentro de cada modulo, no botao
 * "Atualizar agora") — aqui so le o que ja esta salvo no banco local, e
 * atualiza sozinho a cada 60s.
 */
export function QuickStats() {
  const [range, setRange] = useState<LobbyRange>("30d");
  const { data, error, loading, fetchedAt } = useApiQuery<LobbyKpisResponse>(
    `/api/lobby-kpis?range=${range}&sync=0`,
    { intervalMs: 60_000 }
  );

  if (loading) {
    return (
      <div className="space-y-3">
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
          {Array.from({ length: 4 }).map((_, i) => (
            <Skeleton key={i} className="h-28" />
          ))}
        </div>
        <Skeleton className="h-64" />
      </div>
    );
  }

  // Falha aqui nao deve derrubar o lobby inteiro - so esconde o painel.
  if (error || !data) return null;

  const chartData = data.daily_series.map((s) => ({ label: s.label, receita: s.receita }));

  return (
    <div className="space-y-3">
      <motion.div
        initial="hidden"
        animate="show"
        variants={{ show: { transition: { staggerChildren: 0.07 } } }}
        className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4"
      >
        <KpiHeroCard label="Faturamento hoje" kpi={data.kpi_hoje} comparativo="vs. ontem" />
        <KpiHeroCard label="Últimos 7 dias" kpi={data.kpi_7d} comparativo="vs. 7 dias anteriores" />
        <KpiHeroCard label="Últimos 30 dias" kpi={data.kpi_30d} comparativo="vs. 30 dias anteriores" />
        <KpiHeroCard label="Ano corrente (YTD)" kpi={data.kpi_ytd} comparativo="vs. mesmo período do ano passado" />
      </motion.div>

      <motion.div variants={itemVariants} initial="hidden" animate="show">
        <Card className="glass-card glow-on-hover">
          <CardHeader className="flex-row flex-wrap items-center justify-between gap-3 space-y-0">
            <div className="flex items-center gap-2">
              <Activity className="size-3.5 text-accent-2" />
              <CardTitle>Faturamento diário</CardTitle>
              <LiveDot />
            </div>
            <Tabs value={range} onValueChange={(v) => setRange(v as LobbyRange)}>
              <TabsList>
                {RANGES.map((r) => (
                  <TabsTrigger key={r.value} value={r.value}>
                    {r.label}
                  </TabsTrigger>
                ))}
              </TabsList>
            </Tabs>
          </CardHeader>
          <CardContent className="pt-0">
            <div className="mb-3 flex flex-wrap items-center gap-x-6 gap-y-1 text-xs text-muted-foreground">
              <span>
                Pedidos no período:{" "}
                <span className="font-tabular font-semibold text-foreground">
                  {formatNumber(data.pedidos_periodo)}
                </span>
              </span>
              <span>
                Ticket médio:{" "}
                <span className="font-tabular font-semibold text-foreground">
                  {formatCurrencyBRL(data.ticket_medio_periodo)}
                </span>
              </span>
              {fetchedAt && (
                <span className="ml-auto">Atualizado {fetchedAt.toLocaleTimeString("pt-BR")}</span>
              )}
            </div>
            {chartData.length > 1 ? (
              <ResponsiveContainer width="100%" height={220}>
                <AreaChart data={chartData} margin={{ top: 8, right: 8, left: 0, bottom: 0 }}>
                  <defs>
                    <linearGradient id="lobbyRevenue" x1="0" y1="0" x2="0" y2="1">
                      <stop offset="0%" stopColor="var(--color-accent)" stopOpacity={0.55} />
                      <stop offset="100%" stopColor="var(--color-accent)" stopOpacity={0} />
                    </linearGradient>
                  </defs>
                  <CartesianGrid vertical={false} stroke="var(--color-border)" strokeOpacity={0.4} />
                  <XAxis
                    dataKey="label"
                    tickFormatter={(v) => formatDate(v as string)}
                    tick={{ fontSize: 10, fill: "var(--color-muted-foreground)" }}
                    axisLine={false}
                    tickLine={false}
                    minTickGap={40}
                  />
                  <Tooltip
                    contentStyle={{
                      background: "var(--color-card)",
                      border: "1px solid var(--color-border)",
                      borderRadius: 8,
                      fontSize: 11,
                    }}
                    labelFormatter={(v) => formatDate(v as string)}
                    formatter={(v) => [formatCurrencyBRL(Number(v)), "Receita"]}
                  />
                  <Area
                    type="monotone"
                    dataKey="receita"
                    stroke="var(--color-accent)"
                    fill="url(#lobbyRevenue)"
                    strokeWidth={2.5}
                  />
                </AreaChart>
              </ResponsiveContainer>
            ) : (
              <p className="py-8 text-center text-xs text-muted-foreground">Sem dados suficientes ainda.</p>
            )}
          </CardContent>
        </Card>
      </motion.div>
    </div>
  );
}

/** Bolinha pulsante + anel expandindo, reforca "isso e ao vivo" perto do
 * titulo do grafico (alem do indicador "Conectado" la em cima do lobby). */
function LiveDot() {
  return (
    <span className="relative flex size-1.5" aria-hidden>
      <span className="absolute inline-flex size-full animate-ping rounded-full bg-success opacity-75" />
      <span className="relative inline-flex size-1.5 rounded-full bg-success" />
    </span>
  );
}

function VariacaoBadge({ pct }: { pct: number | null }) {
  if (pct === null) {
    return (
      <Badge variant="secondary" className="gap-1">
        <Minus className="size-3" />
        —
      </Badge>
    );
  }
  const positivo = pct >= 0;
  return (
    <Badge variant={positivo ? "success" : "danger"} className="gap-1">
      {positivo ? <TrendingUp className="size-3" /> : <TrendingDown className="size-3" />}
      {positivo ? "+" : ""}
      {pct.toLocaleString("pt-BR", { minimumFractionDigits: 1, maximumFractionDigits: 1 })}%
    </Badge>
  );
}

function KpiHeroCard({
  label,
  kpi,
  comparativo,
}: {
  label: string;
  kpi: KpiComVariacao;
  comparativo: string;
}) {
  return (
    <motion.div variants={itemVariants}>
      <Card className="glass-card glow-on-hover h-full">
        <CardHeader className="pb-1">
          <CardTitle>{label}</CardTitle>
        </CardHeader>
        <CardContent className="space-y-2 pt-0">
          <div className="font-tabular text-2xl font-semibold tracking-tight">
            <AnimatedNumber value={kpi.receita} format={formatCurrencyBRL} />
          </div>
          <div className="flex items-center gap-2">
            <VariacaoBadge pct={kpi.variacao_pct} />
            <span className="text-[11px] text-muted-foreground">{comparativo}</span>
          </div>
          <div className="text-xs text-muted-foreground">{kpi.pedidos} pedido(s)</div>
        </CardContent>
      </Card>
    </motion.div>
  );
}
