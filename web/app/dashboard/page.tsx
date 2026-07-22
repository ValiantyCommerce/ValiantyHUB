"use client";

import { useState } from "react";
import { AlertTriangle, Bell, Target } from "lucide-react";
import { useApiQuery } from "@/lib/use-api";
import { useSyncStatus } from "@/lib/use-sync-status";
import { apiPost } from "@/lib/api-client";
import type { AlertasStatus, DashboardResponse, DreMensalResponse } from "@/lib/types";
import { formatCurrencyBRL, formatPercent, classifyMargem } from "@/lib/format";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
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
import { SyncStatusBanner } from "@/components/shared/sync-status-banner";
import { StatCard } from "@/components/shared/stat-card";
import { MargemBadge } from "@/components/shared/margem-badge";
import { VariacaoBadge } from "@/components/shared/variacao-badge";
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
  // Desde 21/07/2026 (ver CONTEXT.md): /api/dashboard SO le do banco local
  // - nunca dispara sincronizacao real. Auto-refresh de 60s so releem o
  // banco. Sincronizacao de verdade fica por conta da rotina automatica no
  // backend (a cada 5 min) + botao "Atualizar agora" (useSyncStatus).
  const { data, error, loading, refreshing, fetchedAt, refetch } = useApiQuery<DashboardResponse>(
    `/api/dashboard?limit=50&periodo=${periodo}`,
    { intervalMs: 60_000 }
  );
  const { status: syncStatus, triggering, triggerSync, refresh: refreshSyncStatus } = useSyncStatus();

  // Card "Resumo do mes" (item 3 do modulo financeiro, 21/07/2026): reusa
  // o MESMO endpoint do modulo DRE Mensal pro mes de competencia atual -
  // nao duplica nenhum calculo de MoM/YoY/meta, so consome de novo.
  const { data: resumoMes } = useApiQuery<DreMensalResponse>("/api/dre-mensal", {
    intervalMs: 60_000,
  });

  // Alerta diario de margem critica (item 5, 21/07/2026, ver CONTEXT.md):
  // status so informativo aqui - a decisao de enviar ou nao roda sozinha
  // no backend (checagem a cada 10 min). O botao "Testar agora" existe
  // so pra confirmar que o SMTP esta configurado certo sem esperar o
  // horario do dia.
  const { data: alertasStatus, refetch: refetchAlertas } = useApiQuery<AlertasStatus>(
    "/api/alertas/status",
    { intervalMs: 60_000 }
  );

  async function handleManualRefresh() {
    await triggerSync();
    refetch();
    refreshSyncStatus();
  }

  if (loading) return <DashboardLoading />;
  if (error && !data) return <ApiErrorAlert error={error} onRetry={handleManualRefresh} />;
  if (!data) return null;

  const temDados = data.composicao.pedidos > 0;

  return (
    <div className="space-y-5">
      <PageToolbar
        fetchedAt={fetchedAt}
        refreshing={refreshing || triggering}
        onRefresh={handleManualRefresh}
        autoRefreshLabel={`recarrega sozinho a cada 60s (banco local) · ${data.total_pedidos_historico} pedido(s) pagos no historico`}
      />

      <SyncStatusBanner status={syncStatus} />

      {resumoMes && <ResumoMesCard resumo={resumoMes} />}

      {alertasStatus && <AlertaMargemCriticaCard status={alertasStatus} onRefetch={refetchAlertas} />}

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

/** Resumo compacto do DRE Mensal do mes de competencia atual - decisao do
 * usuario (21/07/2026, ver CONTEXT.md item 3): a comparacao MoM/YoY e a
 * meta do mes aparecem tanto em /dre-mensal (visao completa) quanto aqui
 * no Dashboard (visao condensada), consumindo o MESMO endpoint pra nao
 * duplicar calculo nenhum. "Ver DRE Mensal completo" leva pra la. */
function ResumoMesCard({ resumo }: { resumo: DreMensalResponse }) {
  return (
    <Card>
      <CardHeader className="pb-1">
        <div className="flex items-center justify-between">
          <CardTitle className="text-foreground">Resumo de {resumo.mes_label}</CardTitle>
          <a href="/dre-mensal" className="text-xs text-accent hover:underline">
            Ver DRE Mensal completo
          </a>
        </div>
      </CardHeader>
      <CardContent>
        {!resumo.tem_vendas_no_mes ? (
          <p className="text-sm text-muted-foreground">Sem vendas pagas registradas neste mes ainda.</p>
        ) : (
          <div className="grid grid-cols-2 gap-4 sm:grid-cols-4">
            <div>
              <p className="text-xs text-muted-foreground">Lucro Liquido Final</p>
              <p
                className={`font-tabular text-lg font-semibold ${
                  resumo.dre.lucro_liquido_final >= 0 ? "text-success" : "text-danger"
                }`}
              >
                {formatCurrencyBRL(resumo.dre.lucro_liquido_final)}
              </p>
            </div>
            <div>
              <p className="text-xs text-muted-foreground">Vs. mes anterior</p>
              <VariacaoBadge pct={resumo.comparacao_mom.variacao_lucro_pct} />
            </div>
            <div>
              <p className="text-xs text-muted-foreground">Vs. mesmo mes ano passado</p>
              <VariacaoBadge pct={resumo.comparacao_yoy.variacao_lucro_pct} />
            </div>
            <div>
              <p className="flex items-center gap-1 text-xs text-muted-foreground">
                <Target className="size-3" /> Meta de margem
              </p>
              {resumo.realizado_vs_meta.margem_diferenca_pp === null ? (
                <span className="text-sm text-muted-foreground">Sem meta cadastrada</span>
              ) : (
                <span
                  className={`font-tabular text-sm font-medium ${
                    resumo.realizado_vs_meta.margem_atingida ? "text-success" : "text-warning"
                  }`}
                >
                  {formatPercent(resumo.dre.margem_final_pct)}{" "}
                  <span className="text-xs">
                    ({resumo.realizado_vs_meta.margem_diferenca_pp >= 0 ? "+" : ""}
                    {formatPercent(resumo.realizado_vs_meta.margem_diferenca_pp, 2)} p.p.)
                  </span>
                </span>
              )}
            </div>
          </div>
        )}
      </CardContent>
    </Card>
  );
}

/** Alerta diario de margem critica (item 5, 21/07/2026, ver CONTEXT.md):
 * card informativo - quem decide mandar o e-mail ou nao e o backend
 * sozinho (checagem periodica). Se ainda nao foi configurado, mostra
 * como ligar; se ja esta ativo, mostra o status do ultimo envio e um
 * botao pra testar sem esperar o horario do dia. */
function AlertaMargemCriticaCard({
  status,
  onRefetch,
}: {
  status: AlertasStatus;
  onRefetch: () => void;
}) {
  const [testando, setTestando] = useState(false);
  const [resultadoTeste, setResultadoTeste] = useState<string | null>(null);

  async function handleTestar() {
    setTestando(true);
    setResultadoTeste(null);
    try {
      const r = await apiPost<{ enviado: boolean; motivo?: string; quantidade?: number }>(
        "/api/alertas/testar",
        {}
      );
      setResultadoTeste(
        r.enviado
          ? `E-mail enviado (${r.quantidade} pedido(s) critico(s)).`
          : r.motivo ?? "Nao enviado."
      );
      onRefetch();
    } catch {
      setResultadoTeste("Falha ao testar - confira se o backend esta rodando.");
    } finally {
      setTestando(false);
    }
  }

  if (!status.ativo || !status.configurado) {
    return (
      <Card>
        <CardContent className="flex flex-wrap items-center gap-3 py-4">
          <Bell className="size-4 shrink-0 text-muted-foreground" />
          <p className="text-sm text-muted-foreground">
            Alerta diario de margem critica por e-mail ainda nao esta configurado. Preencha
            ALERTAS_EMAIL_REMETENTE/ALERTAS_EMAIL_APP_PASSWORD e ALERTAS_EMAIL_ATIVO=1 no{" "}
            <code className="font-tabular">.env</code> do backend (ver CONTEXT.md).
          </p>
        </CardContent>
      </Card>
    );
  }

  return (
    <Card>
      <CardContent className="flex flex-wrap items-center justify-between gap-3 py-4">
        <div className="flex items-center gap-2 text-sm">
          <Bell className="size-4 shrink-0 text-success" />
          <span>
            Alerta de margem critica ativo · enviando pra{" "}
            <span className="font-tabular">{status.email_destino}</span> ate{" "}
            {status.horario_configurado} · ultimo resumo:{" "}
            {status.ultimo_resumo_enviado_em ?? "nenhum ainda"}
            {status.ultimo_resumo_qtd_criticos ? ` (${status.ultimo_resumo_qtd_criticos} critico(s))` : ""}
          </span>
        </div>
        <div className="flex items-center gap-2">
          {resultadoTeste && <span className="text-xs text-muted-foreground">{resultadoTeste}</span>}
          <Button variant="outline" size="sm" onClick={handleTestar} disabled={testando}>
            {testando ? "Testando..." : "Testar agora"}
          </Button>
        </div>
      </CardContent>
    </Card>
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
