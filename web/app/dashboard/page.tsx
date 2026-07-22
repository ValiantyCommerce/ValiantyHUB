"use client";

import { useEffect, useState } from "react";
import { AlertTriangle } from "lucide-react";
import { useApiQuery } from "@/lib/use-api";
import type { DashboardResponse } from "@/lib/types";
import { formatCurrencyBRL, classifyMargem } from "@/lib/format";
import { Card, CardContent } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Tabs, TabsList, TabsTrigger } from "@/components/ui/tabs";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { ApiErrorAlert } from "@/components/shared/api-error-alert";
import { PageToolbar } from "@/components/shared/page-toolbar";
import { StatCard } from "@/components/shared/stat-card";
import { MargemBadge } from "@/components/shared/margem-badge";
import {
  ComposicaoChart,
  MargemEvolucaoChart,
  ParetoChart,
  CanalChart,
  DispersaoChart,
} from "@/components/dashboard/charts";

const PERIODOS = [
  { value: "7d", label: "7 dias" },
  { value: "30d", label: "30 dias" },
  { value: "6m", label: "6 meses" },
  { value: "1y", label: "1 ano" },
];

export default function DashboardPage() {
  const [periodo, setPeriodo] = useState("30d");
  // Mesma estrategia "stale-while-revalidate" do modulo DRE: 1a busca com
  // sync=0 (dado local, instantaneo), depois 1 sincronizacao real (sync=1)
  // em segundo plano. Auto-refresh e troca de periodo usam sync=0. Botao
  // "Atualizar agora" forca sync=1. Ver ARCHITECTURE.md.
  const [syncFlag, setSyncFlag] = useState<0 | 1>(0);
  const [syncing, setSyncing] = useState(false);
  const { data, error, loading, refreshing, fetchedAt, refetch } = useApiQuery<DashboardResponse>(
    `/api/dashboard?limit=50&periodo=${periodo}&sync=${syncFlag}`,
    {
      intervalMs: 60_000,
      onSuccess: () => {
        setSyncFlag((s) => (s === 1 ? 0 : s));
        setSyncing(false);
      },
    }
  );

  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect
    setSyncing(true);
    setSyncFlag(1);
  }, []);

  function handleManualRefresh() {
    setSyncing(true);
    setSyncFlag(1);
    refetch();
  }

  if (loading) return <DashboardLoading />;
  if (error && !data) return <ApiErrorAlert error={error} onRetry={handleManualRefresh} />;
  if (!data) return null;

  const temDados = data.composicao.pedidos > 0;

  return (
    <div className="space-y-5">
      <PageToolbar
        fetchedAt={fetchedAt}
        refreshing={refreshing}
        onRefresh={handleManualRefresh}
        autoRefreshLabel={`atualiza sozinho a cada 60s (dado local) · ${data.total_pedidos_historico} pedido(s) pagos no historico`}
      />

      {syncing && (
        <div className="flex items-center gap-1.5 text-xs text-accent">
          <span className="size-1.5 animate-pulse rounded-full bg-accent" />
          Sincronizando com o Mercado Livre em segundo plano — os numeros abaixo ja sao os
          ultimos salvos, e atualizam sozinhos quando terminar.
        </div>
      )}

      {(error || data.aviso_atualizacao) && (
        <Alert variant="warning">
          <AlertTriangle className="mt-0.5 size-4 shrink-0" />
          <div>
            <AlertTitle>Dado pode estar desatualizado</AlertTitle>
            <AlertDescription>{error?.message ?? data.aviso_atualizacao}</AlertDescription>
          </div>
        </Alert>
      )}

      <div className="grid grid-cols-2 gap-3 lg:grid-cols-5">
        <StatCard
          label="Hoje"
          value={formatCurrencyBRL(data.kpi_hoje.lucro)}
          sub={<MargemBadge status={classifyMargem(data.kpi_hoje.margem)} value={data.kpi_hoje.margem} />}
        />
        <StatCard
          label="Ultimos 7 dias"
          value={formatCurrencyBRL(data.kpi_semana.lucro)}
          sub={`${data.kpi_semana.pedidos} pedido(s)`}
        />
        <StatCard
          label="Ultimos 30 dias"
          value={formatCurrencyBRL(data.kpi_mes.lucro)}
          sub={`${data.kpi_mes.pedidos} pedido(s)`}
        />
        <StatCard
          label="Ultimos 6 meses"
          value={formatCurrencyBRL(data.kpi_6m.lucro)}
          sub={`${data.kpi_6m.pedidos} pedido(s)`}
        />
        <StatCard
          label="Ultimo 1 ano"
          value={formatCurrencyBRL(data.kpi_1y.lucro)}
          sub={`${data.kpi_1y.pedidos} pedido(s)`}
        />
      </div>

      {data.contagem_status.critica > 0 && (
        <Alert variant="danger">
          <AlertTriangle className="mt-0.5 size-4 shrink-0" />
          <div>
            <AlertTitle>{data.contagem_status.critica} pedido(s) com margem critica</AlertTitle>
            <AlertDescription>
              No historico total - vale revisar preco, frete ou custo desses produtos.
            </AlertDescription>
          </div>
        </Alert>
      )}

      <Tabs value={periodo} onValueChange={setPeriodo}>
        <TabsList>
          {PERIODOS.map((p) => (
            <TabsTrigger key={p.value} value={p.value}>
              {p.label}
            </TabsTrigger>
          ))}
        </TabsList>
      </Tabs>

      {temDados ? (
        <>
          <div className="grid grid-cols-1 gap-4 xl:grid-cols-2">
            <ComposicaoChart data={data.composicao} />
            <MargemEvolucaoChart data={data.margem_series} />
          </div>
          <div className="grid grid-cols-1 gap-4 xl:grid-cols-2">
            <ParetoChart ranking={data.ranking} />
            <CanalChart data={data.canal_breakdown} />
          </div>
          <div className="max-w-3xl">
            <DispersaoChart ranking={data.ranking} />
          </div>
        </>
      ) : (
        <p className="text-sm text-muted-foreground">
          Sem pedidos pagos nesse periodo pra montar os graficos.
        </p>
      )}

      <Card>
        <CardContent className="p-0">
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>SKU</TableHead>
                <TableHead>Produto</TableHead>
                <TableHead className="text-right">Pedidos</TableHead>
                <TableHead className="text-right">Qtd</TableHead>
                <TableHead className="text-right">Preco medio</TableHead>
                <TableHead className="text-right">Receita</TableHead>
                <TableHead className="text-right">Lucro</TableHead>
                <TableHead>Margem</TableHead>
                <TableHead>Classe ABC</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {data.ranking.slice(0, 20).map((r) => (
                <TableRow key={r.sku}>
                  <TableCell className="font-tabular">{r.sku}</TableCell>
                  <TableCell>{r.title ?? "—"}</TableCell>
                  <TableCell className="text-right font-tabular">{r.pedidos}</TableCell>
                  <TableCell className="text-right font-tabular">{r.quantidade}</TableCell>
                  <TableCell className="text-right font-tabular">
                    {formatCurrencyBRL(r.preco_medio)}
                  </TableCell>
                  <TableCell className="text-right font-tabular">
                    {formatCurrencyBRL(r.receita)}
                  </TableCell>
                  <TableCell className="text-right font-tabular">{formatCurrencyBRL(r.lucro)}</TableCell>
                  <TableCell>
                    <MargemBadge status={r.margem_status} value={r.margem} />
                  </TableCell>
                  <TableCell>{r.classe_abc ?? "—"}</TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
          {data.ranking.length === 0 && (
            <p className="p-6 text-center text-sm text-muted-foreground">
              Ainda sem dados suficientes pro ranking.
            </p>
          )}
        </CardContent>
      </Card>
    </div>
  );
}

function DashboardLoading() {
  return (
    <div className="space-y-5">
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-5">
        {Array.from({ length: 5 }).map((_, i) => (
          <Skeleton key={i} className="h-24" />
        ))}
      </div>
      <div className="grid grid-cols-1 gap-4 xl:grid-cols-2">
        <Skeleton className="h-64" />
        <Skeleton className="h-64" />
      </div>
    </div>
  );
}
