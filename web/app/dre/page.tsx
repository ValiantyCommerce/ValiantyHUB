"use client";

import { useEffect, useMemo, useState } from "react";
import { AlertTriangle, PackageX } from "lucide-react";
import { useApiQuery } from "@/lib/use-api";
import type { OrderDre, OrdersResponse } from "@/lib/types";
import { formatCurrencyBRL, formatDate, formatPercent } from "@/lib/format";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Checkbox } from "@/components/ui/checkbox";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { Skeleton } from "@/components/ui/skeleton";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { ApiErrorAlert } from "@/components/shared/api-error-alert";
import { PageToolbar } from "@/components/shared/page-toolbar";
import { StatCard } from "@/components/shared/stat-card";
import { MargemBadge, MargemLegend } from "@/components/shared/margem-badge";

const LIMIT = 30;

function buildPath(selection: string[] | null, sync: 0 | 1) {
  const params = new URLSearchParams({ limit: String(LIMIT), sync: String(sync) });
  if (selection !== null) {
    params.set("custom", "1");
    selection.forEach((c) => params.append("comp", c));
  }
  return `/api/orders?${params.toString()}`;
}

export default function DrePage() {
  const [selection, setSelection] = useState<string[] | null>(null);
  // Estrategia "stale-while-revalidate": a 1a busca usa sync=0 (le so o
  // banco local - instantaneo, mostra dado "velho" na hora, sem travar a
  // tela). Um efeito de montagem dispara UMA sincronizacao real (sync=1)
  // logo em seguida, em segundo plano (`refreshing`, nao `loading`) - a
  // tela atualiza sozinha quando ela terminar. Auto-refresh de 60s e trocas
  // no seletor de margem continuam usando sync=0. O botao "Atualizar agora"
  // forca sync=1 de novo. Ver ARCHITECTURE.md.
  const [syncFlag, setSyncFlag] = useState<0 | 1>(0);
  const [syncing, setSyncing] = useState(false);
  const path = useMemo(() => buildPath(selection, syncFlag), [selection, syncFlag]);
  const { data, error, loading, refreshing, fetchedAt, refetch } = useApiQuery<OrdersResponse>(
    path,
    {
      intervalMs: 60_000,
      onSuccess: () => {
        setSyncFlag((s) => (s === 1 ? 0 : s));
        setSyncing(false);
      },
    }
  );

  useEffect(() => {
    // Dispara a 1a sincronizacao real em segundo plano, uma vez, logo apos
    // mostrar o dado local. Ver comentario acima.
    // eslint-disable-next-line react-hooks/set-state-in-effect
    setSyncing(true);
    setSyncFlag(1);
  }, []);

  function handleManualRefresh() {
    setSyncing(true);
    setSyncFlag(1);
    refetch();
  }

  const ativos = selection ?? data?.componentes.selecionados ?? data?.componentes.default ?? [];

  function toggle(id: string) {
    const base = selection ?? data?.componentes.selecionados ?? data?.componentes.default ?? [];
    setSelection(base.includes(id) ? base.filter((c) => c !== id) : [...base, id]);
  }

  if (loading) return <DreLoading />;

  if (error && !data) {
    return <ApiErrorAlert error={error} onRetry={handleManualRefresh} />;
  }

  if (!data) return null;

  const { resumo } = data;

  return (
    <div className="space-y-5">
      <PageToolbar
        fetchedAt={fetchedAt}
        refreshing={refreshing}
        onRefresh={handleManualRefresh}
        autoRefreshLabel="atualiza sozinho a cada 60s (dado local) - use Atualizar agora pra sincronizar com o ML"
      />

      {syncing && (
        <div className="flex items-center gap-1.5 text-xs text-accent">
          <span className="size-1.5 animate-pulse rounded-full bg-accent" />
          Sincronizando com o Mercado Livre em segundo plano — os numeros abaixo ja sao os
          ultimos salvos, e atualizam sozinhos quando terminar.
        </div>
      )}

      {error && (
        <Alert variant="warning">
          <AlertTriangle className="mt-0.5 size-4 shrink-0" />
          <div>
            <AlertTitle>Falha ao atualizar</AlertTitle>
            <AlertDescription>
              {error.message} Mostrando o ultimo dado carregado com sucesso.
            </AlertDescription>
          </div>
        </Alert>
      )}

      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <StatCard label="Pedidos pagos considerados" value={resumo.pedidos_pagos_considerados} />
        <StatCard label="Receita bruta" value={formatCurrencyBRL(resumo.receita_bruta_total)} />
        <StatCard
          label="Lucro liquido"
          value={formatCurrencyBRL(resumo.lucro_liquido_total)}
          valueClassName={resumo.lucro_liquido_total >= 0 ? "text-success" : "text-danger"}
        />
        <StatCard
          label="Margem liquida geral"
          value={
            <MargemBadge status={resumo.margem_status_geral} value={resumo.margem_liquida_geral} />
          }
        />
      </div>

      {resumo.pedidos_incompletos > 0 && (
        <Alert variant="warning">
          <AlertTriangle className="mt-0.5 size-4 shrink-0" />
          <div>
            <AlertTitle>{resumo.pedidos_incompletos} pedido(s) pagos fora do resumo</AlertTitle>
            <AlertDescription>
              Falta custo de algum SKU, deu erro no frete, ou a conciliacao com o pagamento ainda
              nao foi confirmada. Veja a coluna &quot;Taxas MP extra&quot; de cada linha.
            </AlertDescription>
          </div>
        </Alert>
      )}

      {!data.erp.exists && (
        <Alert variant="warning">
          <AlertTriangle className="mt-0.5 size-4 shrink-0" />
          <div>
            <AlertTitle>Nenhuma planilha de custos do ERP carregada</AlertTitle>
            <AlertDescription>
              Configure <code className="font-tabular">ERP_SOURCE_PATH</code> no .env do backend
              ou envie a planilha em <code className="font-tabular">/erp</code>.
            </AlertDescription>
          </div>
        </Alert>
      )}

      <Card>
        <CardHeader className="pb-2">
          <CardTitle className="text-foreground">O que compoe a margem exibida na tabela?</CardTitle>
        </CardHeader>
        <CardContent className="flex flex-wrap gap-x-6 gap-y-2 pt-0">
          {data.componentes.disponiveis.map((c) => (
            <label key={c.id} className="flex items-center gap-2 text-sm">
              <Checkbox checked={ativos.includes(c.id)} onCheckedChange={() => toggle(c.id)} />
              {c.label}
            </label>
          ))}
        </CardContent>
      </Card>

      <MargemLegend />

      {resumo.custo_fixo_indisponivel_no_periodo && (
        <Alert>
          <AlertTriangle className="mt-0.5 size-4 shrink-0" />
          <div>
            <AlertTitle>Sem custo fixo cadastrado para o periodo</AlertTitle>
            <AlertDescription>
              A coluna &quot;Custo Fixo (rateado)&quot; fica em branco ate cadastrar em
              /custo-fixo no backend local.
            </AlertDescription>
          </div>
        </Alert>
      )}

      <Card>
        <CardContent className="p-0">
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>Pedido</TableHead>
                <TableHead>Data</TableHead>
                <TableHead>Status</TableHead>
                <TableHead className="min-w-48">Itens</TableHead>
                <TableHead className="text-right">Receita</TableHead>
                <TableHead className="text-right">Comissao ML</TableHead>
                <TableHead className="text-right">Frete</TableHead>
                <TableHead className="text-right">Compensacao Flex</TableHead>
                <TableHead className="text-right">Taxas MP extra</TableHead>
                <TableHead className="text-right">Custo Produto</TableHead>
                <TableHead className="text-right">Imposto</TableHead>
                <TableHead className="text-right">Custo Fixo</TableHead>
                <TableHead className="text-right">Lucro</TableHead>
                <TableHead>Margem</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {data.orders.map((order) => (
                <OrderRow key={order.order_id} order={order} />
              ))}
            </TableBody>
          </Table>
          {data.orders.length === 0 && (
            <div className="flex flex-col items-center gap-2 py-10 text-muted-foreground">
              <PackageX className="size-6" />
              <p className="text-sm">Nenhum pedido encontrado.</p>
            </div>
          )}
        </CardContent>
      </Card>
    </div>
  );
}

function OrderRow({ order }: { order: OrderDre }) {
  if (order.venda_nula) {
    return (
      <TableRow className="text-muted-foreground line-through opacity-60">
        <TableCell className="font-tabular">{order.order_id}</TableCell>
        <TableCell className="font-tabular">{formatDate(order.date_created)}</TableCell>
        <TableCell colSpan={11}>Venda nula (nao contabilizada)</TableCell>
      </TableRow>
    );
  }

  return (
    <TableRow>
      <TableCell className="font-tabular">{order.order_id}</TableCell>
      <TableCell className="font-tabular">{formatDate(order.date_created)}</TableCell>
      <TableCell>{order.status_label}</TableCell>
      <TableCell className="whitespace-normal">
        {order.items.map((item, idx) => (
          <div key={idx} className="text-xs">
            {item.quantity}x {item.title}{" "}
            <span className="text-muted-foreground">(SKU {item.sku ?? "—"})</span>
            {item.custo_unit === null && (
              <span className="text-warning"> · custo nao encontrado</span>
            )}
          </div>
        ))}
      </TableCell>
      <TableCell className="text-right font-tabular">
        {formatCurrencyBRL(order.receita_bruta)}
      </TableCell>
      <TableCell className="text-right font-tabular">{formatCurrencyBRL(order.comissao_ml)}</TableCell>
      <TableCell className="text-right font-tabular">
        {order.frete_erro ? (
          <span className="text-danger" title={order.frete_erro}>
            erro
          </span>
        ) : (
          formatCurrencyBRL(order.frete)
        )}
      </TableCell>
      <TableCell className="text-right font-tabular">
        {order.compensacao_flex ? formatCurrencyBRL(order.compensacao_flex) : "—"}
      </TableCell>
      <TableCell className="text-right font-tabular">
        {order.conciliacao_erro ? (
          <span className="text-warning" title={order.conciliacao_erro}>
            pendente
          </span>
        ) : (
          formatCurrencyBRL(order.taxas_mp_extra)
        )}
      </TableCell>
      <TableCell className="text-right font-tabular">
        {formatCurrencyBRL(order.custo_produto)}
        {order.skus_sem_custo.length > 0 && (
          <span className="ml-1 text-warning" title={order.skus_sem_custo.join(", ")}>
            !
          </span>
        )}
      </TableCell>
      <TableCell className="text-right font-tabular">{formatCurrencyBRL(order.imposto)}</TableCell>
      <TableCell className="text-right font-tabular">
        {order.custo_fixo_rateado === null ? (
          <span className="text-muted-foreground">sem cadastro</span>
        ) : (
          <>
            {formatCurrencyBRL(order.custo_fixo_rateado)}{" "}
            <span className="text-muted-foreground">
              ({formatPercent(order.custo_fixo_pct, 1)})
            </span>
          </>
        )}
      </TableCell>
      <TableCell
        className={`text-right font-tabular font-semibold ${
          (order.lucro_selecionado ?? 0) >= 0 ? "text-success" : "text-danger"
        }`}
      >
        {formatCurrencyBRL(order.lucro_selecionado)}
      </TableCell>
      <TableCell>
        <MargemBadge status={order.margem_status_selecionada} value={order.margem_selecionada} />
      </TableCell>
    </TableRow>
  );
}

function DreLoading() {
  return (
    <div className="space-y-5">
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        {Array.from({ length: 4 }).map((_, i) => (
          <Skeleton key={i} className="h-24" />
        ))}
      </div>
      <Skeleton className="h-64" />
    </div>
  );
}
