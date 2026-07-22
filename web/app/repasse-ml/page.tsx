"use client";

import { useEffect, useState } from "react";
import { AlertTriangle, Clock } from "lucide-react";
import { useApiQuery } from "@/lib/use-api";
import type { RepasseRow, RepassesResponse } from "@/lib/types";
import { formatCurrencyBRL, formatDate } from "@/lib/format";
import { Card, CardContent } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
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

export default function RepasseMlPage() {
  // Mesma estrategia "stale-while-revalidate" do DRE/Dashboard: 1a busca
  // com sync=0 (dado local, instantaneo), depois 1 sincronizacao real
  // (sync=1) em segundo plano. Continua SEM polling automatico depois
  // disso - cada sincronizacao pode gastar uma chamada extra na API do
  // Mercado Pago por pedido pendente. O botao "Sincronizar agora" forca
  // sync=1 de novo.
  const [syncFlag, setSyncFlag] = useState<0 | 1>(0);
  const [syncing, setSyncing] = useState(false);
  const { data, error, loading, refreshing, fetchedAt, refetch } = useApiQuery<RepassesResponse>(
    `/api/repasses?limit=30&sync=${syncFlag}`,
    {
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

  if (loading) return <RepasseLoading />;
  if (error && !data) return <ApiErrorAlert error={error} onRetry={handleManualRefresh} />;
  if (!data) return null;

  const { totais } = data;

  return (
    <div className="space-y-5">
      <PageToolbar
        fetchedAt={fetchedAt}
        refreshing={refreshing}
        onRefresh={handleManualRefresh}
        autoRefreshLabel="sincronizacao manual (nao gasta API sozinho)"
      />

      {syncing && (
        <div className="flex items-center gap-1.5 text-xs text-accent">
          <span className="size-1.5 animate-pulse rounded-full bg-accent" />
          Sincronizando com o Mercado Pago em segundo plano — os numeros abaixo ja sao os
          ultimos salvos, e atualizam sozinhos quando terminar.
        </div>
      )}

      {(error || data.aviso_sync) && (
        <Alert variant="warning">
          <AlertTriangle className="mt-0.5 size-4 shrink-0" />
          <div>
            <AlertTitle>Nao consegui sincronizar agora</AlertTitle>
            <AlertDescription>
              {error?.message ?? data.aviso_sync} Mostrando o que ja esta salvo no banco.
            </AlertDescription>
          </div>
        </Alert>
      )}

      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <StatCard
          label="Ja recebido (liberado)"
          value={formatCurrencyBRL(totais.total_recebido)}
          sub={`${totais.qtd_recebidos} pedido(s)`}
          valueClassName="text-success"
        />
        <StatCard
          label="A receber (retido no MP)"
          value={formatCurrencyBRL(totais.total_a_receber)}
          sub={`${totais.qtd_a_receber} pedido(s)`}
          valueClassName="text-warning"
        />
        {totais.qtd_atrasados > 0 && (
          <StatCard
            label="Prazo de entrega estourado"
            value={totais.qtd_atrasados}
            sub="dinheiro retido - ver secao abaixo"
            valueClassName="text-danger"
          />
        )}
        {totais.qtd_erro > 0 && (
          <StatCard
            label="Sem conciliacao confirmada"
            value={totais.qtd_erro}
            sub="ver secao de erros abaixo"
            valueClassName="text-danger"
          />
        )}
      </div>

      {data.atrasados.length > 0 && (
        <Card className="border-danger/40 bg-danger/5">
          <CardContent className="space-y-3 pt-4">
            <div className="flex items-start gap-2">
              <AlertTriangle className="mt-0.5 size-4 shrink-0 text-danger" />
              <div>
                <p className="text-sm font-medium text-danger">
                  Prazo de entrega estourado com dinheiro retido
                </p>
                <p className="text-xs text-muted-foreground">
                  A data prometida de entrega ja passou e o Mercado Pago ainda nao liberou o
                  dinheiro dessas vendas. Vale checar atraso no envio, extravio ou mediacao aberta.
                </p>
              </div>
            </div>
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>Pedido</TableHead>
                  <TableHead>Data da venda</TableHead>
                  <TableHead>Prazo prometido</TableHead>
                  <TableHead>Status do envio</TableHead>
                  <TableHead className="text-right">Dias desde a venda</TableHead>
                  <TableHead className="text-right">Valor retido</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {data.atrasados.map((r) => (
                  <TableRow key={r.order_id}>
                    <TableCell className="font-tabular">{r.order_id}</TableCell>
                    <TableCell className="font-tabular">{formatDate(r.date_created)}</TableCell>
                    <TableCell className="font-tabular">
                      {formatDate(r.estimated_delivery_date)}
                    </TableCell>
                    <TableCell>
                      {r.shipment_status_label} / {r.shipment_substatus_label}
                    </TableCell>
                    <TableCell className="text-right font-tabular">{r.dias_desde_venda}</TableCell>
                    <TableCell className="text-right font-tabular">
                      {formatCurrencyBRL(r.net_received_amount)}
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </CardContent>
        </Card>
      )}

      <section className="space-y-2">
        <h2 className="text-sm font-semibold">A receber</h2>
        <p className="text-xs text-muted-foreground">
          Dinheiro ja calculado mas o Mercado Pago ainda nao liberou pra sua conta.
        </p>
        <Card>
          <CardContent className="p-0">
            {data.pendentes.length === 0 ? (
              <p className="p-6 text-center text-sm text-muted-foreground">
                Nenhum pedido com repasse pendente no momento.
              </p>
            ) : (
              <Table>
                <TableHeader>
                  <TableRow>
                    <TableHead>Pedido</TableHead>
                    <TableHead>Data da venda</TableHead>
                    <TableHead className="text-right">Dias desde a venda</TableHead>
                    <TableHead className="text-right">Valor liquido previsto</TableHead>
                    <TableHead>Previsao de liberacao</TableHead>
                    <TableHead>Prazo de entrega</TableHead>
                    <TableHead className="text-right">Taxas MP extra</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {data.pendentes.map((r) => (
                    <PendenteRow key={r.order_id} row={r} />
                  ))}
                </TableBody>
              </Table>
            )}
          </CardContent>
        </Card>
      </section>

      <section className="space-y-2">
        <h2 className="text-sm font-semibold">Ja recebido</h2>
        <Card>
          <CardContent className="p-0">
            {data.recebidos.length === 0 ? (
              <p className="p-6 text-center text-sm text-muted-foreground">
                Nenhum pedido liberado ainda no historico salvo.
              </p>
            ) : (
              <Table>
                <TableHeader>
                  <TableRow>
                    <TableHead>Pedido</TableHead>
                    <TableHead>Data da venda</TableHead>
                    <TableHead>Data em que caiu</TableHead>
                    <TableHead className="text-right">Valor liquido recebido</TableHead>
                    <TableHead className="text-right">Taxas MP extra</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {data.recebidos.map((r) => (
                    <TableRow key={r.order_id}>
                      <TableCell className="font-tabular">{r.order_id}</TableCell>
                      <TableCell className="font-tabular">{formatDate(r.date_created)}</TableCell>
                      <TableCell className="font-tabular">
                        {formatDate(r.money_release_date)}
                      </TableCell>
                      <TableCell className="text-right font-tabular text-success">
                        {formatCurrencyBRL(r.net_received_amount)}
                      </TableCell>
                      <TableCell className="text-right font-tabular">
                        {formatCurrencyBRL(r.taxas_mp_extra)}
                      </TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            )}
          </CardContent>
        </Card>
      </section>

      {data.erros.length > 0 && (
        <section className="space-y-2">
          <h2 className="text-sm font-semibold text-danger">Sem conciliacao confirmada</h2>
          <p className="text-xs text-muted-foreground">
            Nao consegui buscar o pagamento desses pedidos na API do Mercado Pago. O lucro liquido
            deles NAO esta sendo mostrado ate isso ser resolvido.
          </p>
          <Card>
            <CardContent className="p-0">
              <Table>
                <TableHeader>
                  <TableRow>
                    <TableHead>Pedido</TableHead>
                    <TableHead>Data da venda</TableHead>
                    <TableHead>Erro</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {data.erros.map((r) => (
                    <TableRow key={r.order_id}>
                      <TableCell className="font-tabular">{r.order_id}</TableCell>
                      <TableCell className="font-tabular">{formatDate(r.date_created)}</TableCell>
                      <TableCell className="text-danger">{r.conciliacao_erro}</TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            </CardContent>
          </Card>
        </section>
      )}
    </div>
  );
}

function PendenteRow({ row }: { row: RepasseRow }) {
  const alerta = (row.dias_desde_venda ?? 0) > 30;
  return (
    <TableRow>
      <TableCell className="font-tabular">{row.order_id}</TableCell>
      <TableCell className="font-tabular">{formatDate(row.date_created)}</TableCell>
      <TableCell className="text-right font-tabular">
        <span className={alerta ? "font-semibold text-danger" : ""}>{row.dias_desde_venda}</span>
        {alerta && (
          <AlertTriangle className="ml-1 inline size-3.5 text-danger" aria-label="pendente ha mais tempo que o comum" />
        )}
      </TableCell>
      <TableCell className="text-right font-tabular">
        {formatCurrencyBRL(row.net_received_amount)}
      </TableCell>
      <TableCell className="font-tabular text-muted-foreground">
        {formatDate(row.money_release_date)} (previsao)
      </TableCell>
      <TableCell>
        {row.prazo_entrega_estourado ? (
          <span className="flex items-center gap-1 font-medium text-danger">
            <Clock className="size-3.5" /> Estourado
          </span>
        ) : row.estimated_delivery_date ? (
          <span className="text-xs text-muted-foreground">
            dentro do prazo ({formatDate(row.estimated_delivery_date)})
          </span>
        ) : (
          "—"
        )}
      </TableCell>
      <TableCell className="text-right font-tabular">{formatCurrencyBRL(row.taxas_mp_extra)}</TableCell>
    </TableRow>
  );
}

function RepasseLoading() {
  return (
    <div className="space-y-5">
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        {Array.from({ length: 4 }).map((_, i) => (
          <Skeleton key={i} className="h-24" />
        ))}
      </div>
      <Skeleton className="h-56" />
    </div>
  );
}
