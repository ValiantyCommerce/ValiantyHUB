"use client";

import { useEffect, useState } from "react";
import { ChevronLeft, ChevronRight, Info, Save, Target } from "lucide-react";
import { apiGet, apiPost, ApiError } from "@/lib/api-client";
import { numToInput, inputToNum } from "@/lib/number-input";
import type { DreMensalComparacao, DreMensalResponse } from "@/lib/types";
import { formatCurrencyBRL, formatPercent, classifyMargem } from "@/lib/format";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Skeleton } from "@/components/ui/skeleton";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { ApiErrorAlert } from "@/components/shared/api-error-alert";
import { MargemBadge } from "@/components/shared/margem-badge";
import { VariacaoBadge } from "@/components/shared/variacao-badge";
import { ExportButton } from "@/components/shared/export-button";

const MESES_LABEL = ["Jan", "Fev", "Mar", "Abr", "Mai", "Jun", "Jul", "Ago", "Set", "Out", "Nov", "Dez"];

function mesAtual(): string {
  const d = new Date();
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}`;
}

function labelMes(mes: string): string {
  const [ano, m] = mes.split("-").map(Number);
  return `${MESES_LABEL[(m ?? 1) - 1] ?? mes}/${ano}`;
}

/**
 * DRE consolidado mensal (item 2 do modulo financeiro, ver CONTEXT.md,
 * decisoes de 21/07/2026): formato contabil Receita Bruta -> Deducoes ->
 * Lucro Liquido, no mes de competencia selecionado. Inclui o Custo Fixo
 * do mes (decisao do usuario) chegando num "Lucro Liquido Final", alem do
 * "Lucro Operacional" (soma dos lucro_liquido por pedido, sem custo
 * fixo) - a ponte entre a visao operacional (por pedido, modulo DRE) e a
 * gerencial (dono do negocio).
 *
 * Item 3 (21/07/2026): comparacao MoM/YoY + meta do mes, calculadas no
 * backend (app/dre_mensal_routes.py) e so exibidas aqui.
 */
export default function DreMensalPage() {
  const [mes, setMes] = useState(mesAtual());
  const [data, setData] = useState<DreMensalResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<ApiError | null>(null);

  useEffect(() => {
    let cancelled = false;
    // eslint-disable-next-line react-hooks/set-state-in-effect
    setLoading(true);
    setError(null);
    apiGet<DreMensalResponse>(`/api/dre-mensal?mes=${mes}`)
      .then((res) => {
        if (cancelled) return;
        setData(res);
      })
      .catch((err: unknown) => {
        if (cancelled) return;
        setError(err instanceof ApiError ? err : new ApiError("Erro ao carregar o DRE mensal."));
      })
      .finally(() => {
        if (cancelled) return;
        setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [mes]);

  if (loading && !data) return <DreMensalLoading />;
  if (error && !data) return <ApiErrorAlert error={error} onRetry={() => setMes((m) => m)} />;
  if (!data) return null;

  const { dre } = data;

  return (
    <div className="mx-auto max-w-3xl space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <MonthSelector mes={mes} onChange={setMes} />
        <ExportButton basePath="/api/dre-mensal/export" params={{ mes }} />
      </div>

      {!data.tem_vendas_no_mes && (
        <Alert>
          <Info className="mt-0.5 size-4 shrink-0" />
          <div>
            <AlertTitle>Sem vendas pagas registradas em {data.mes_label}</AlertTitle>
            <AlertDescription>
              O DRE deste mes esta zerado - diferente do modulo Custo Fixo, aqui NAO usamos o
              historico de outro mes como aproximacao (um relatorio fechado do mes precisa ser
              so daquele mes).
            </AlertDescription>
          </div>
        </Alert>
      )}

      {data.custo_fixo_indisponivel && (
        <Alert variant="warning">
          <AlertTitle>Nenhum custo fixo cadastrado ainda</AlertTitle>
          <AlertDescription>
            O &quot;Lucro Liquido Final&quot; abaixo esta igual ao Lucro Operacional (custo fixo
            R$ 0,00) ate voce cadastrar em /custo-fixo.
          </AlertDescription>
        </Alert>
      )}
      {!data.custo_fixo_indisponivel && data.custo_fixo_e_fallback && (
        <Alert>
          <Info className="mt-0.5 size-4 shrink-0" />
          <div>
            <AlertTitle>Custo fixo de {data.mes_label} ainda nao cadastrado</AlertTitle>
            <AlertDescription>
              Usando o ultimo mes cadastrado ({labelMes(data.custo_fixo_mes_usado ?? "")}) como
              aproximacao. Cadastre o de {data.mes_label} em /custo-fixo pra um numero exato.
            </AlertDescription>
          </div>
        </Alert>
      )}

      <Card>
        <CardHeader>
          <CardTitle className="text-foreground">DRE de {data.mes_label}</CardTitle>
          <p className="text-xs text-muted-foreground">
            {data.pedidos_no_mes} pedido(s) pago(s) considerado(s)
          </p>
        </CardHeader>
        <CardContent className="space-y-0.5">
          <DreLine label="Receita Bruta" value={dre.receita_bruta} strong />
          <DreLine label="(-) Comissao ML" value={-dre.comissao_ml} />
          <DreLine label="(-) Frete liquido" value={-dre.frete_liquido} />
          <DreLine label="(-) Taxas extra do Mercado Pago" value={-dre.taxas_mp_extra} />
          <DreLine label="(-) Reembolsos a compradores" value={-dre.reembolsos} />
          <DreLine label="(-) Custo do Produto" value={-dre.custo_produto} />
          <DreLine label="(-) Imposto" value={-dre.imposto} />
          <div className="my-2 border-t border-border" />
          <DreLine
            label="(=) Lucro Operacional"
            value={dre.lucro_operacional}
            strong
            badge={<MargemBadge status={classifyMargem(dre.margem_operacional_pct)} value={dre.margem_operacional_pct} />}
          />
          <DreLine label="(-) Custo Fixo do mes" value={-dre.custo_fixo_total} />
          <div className="my-2 border-t border-border" />
          <DreLine
            label="(=) Lucro Liquido Final"
            value={dre.lucro_liquido_final}
            strong
            big
            badge={<MargemBadge status={classifyMargem(dre.margem_final_pct)} value={dre.margem_final_pct} />}
          />
        </CardContent>
      </Card>

      <ComparacaoCard mom={data.comparacao_mom} yoy={data.comparacao_yoy} />

      <MetaCard mes={mes} data={data} onSaved={setData} />

      <p className="text-xs text-muted-foreground">
        Formula por pedido (mesma do modulo DRE): Receita Bruta − Comissao ML − Frete − Custo do
        Produto + Compensacao Flex − Taxas extra do Mercado Pago − Reembolsos − Imposto = Lucro
        Operacional do pedido. Este relatorio soma todos os pedidos pagos do mes e desconta o
        Custo Fixo total do periodo (cadastrado em /custo-fixo) pra chegar no Lucro Liquido Final.
      </p>
    </div>
  );
}

function ComparacaoCard({ mom, yoy }: { mom: DreMensalComparacao; yoy: DreMensalComparacao }) {
  function Linha({ comp, tituloVs }: { comp: DreMensalComparacao; tituloVs: string }) {
    return (
      <div className="flex flex-wrap items-center justify-between gap-2 py-2">
        <div>
          <p className="text-sm font-medium">{tituloVs}</p>
          <p className="text-xs text-muted-foreground">{comp.mes_label}</p>
        </div>
        {comp.tem_dados ? (
          <div className="flex items-center gap-5">
            <div className="text-right">
              <p className="text-xs text-muted-foreground">Receita</p>
              <VariacaoBadge pct={comp.variacao_receita_pct} />
            </div>
            <div className="text-right">
              <p className="text-xs text-muted-foreground">Lucro Liquido Final</p>
              <VariacaoBadge pct={comp.variacao_lucro_pct} />
            </div>
          </div>
        ) : (
          <span className="text-sm text-muted-foreground">Sem vendas registradas nesse mes</span>
        )}
      </div>
    );
  }

  return (
    <Card>
      <CardHeader className="pb-1">
        <CardTitle className="text-foreground">Comparacao com outros periodos</CardTitle>
      </CardHeader>
      <CardContent className="divide-y divide-border">
        <Linha comp={mom} tituloVs="Vs. mes anterior (MoM)" />
        <Linha comp={yoy} tituloVs="Vs. mesmo mes do ano passado (YoY)" />
      </CardContent>
    </Card>
  );
}

function MetaCard({
  mes,
  data,
  onSaved,
}: {
  mes: string;
  data: DreMensalResponse;
  onSaved: (d: DreMensalResponse) => void;
}) {
  const [metaReceitaInput, setMetaReceitaInput] = useState(numToInput(data.meta.receita_bruta));
  const [metaMargemInput, setMetaMargemInput] = useState(numToInput(data.meta.margem_liquida_pct));
  const [saving, setSaving] = useState(false);
  const [saveError, setSaveError] = useState<ApiError | null>(null);
  const [savedFlash, setSavedFlash] = useState(false);

  useEffect(() => {
    setMetaReceitaInput(numToInput(data.meta.receita_bruta));
    setMetaMargemInput(numToInput(data.meta.margem_liquida_pct));
  }, [data.mes, data.meta.receita_bruta, data.meta.margem_liquida_pct]);

  async function handleSave() {
    setSaving(true);
    setSaveError(null);
    try {
      const res = await apiPost<DreMensalResponse>("/api/dre-mensal/meta", {
        mes_referencia: mes,
        meta_receita_bruta: inputToNum(metaReceitaInput),
        meta_margem_liquida_pct: inputToNum(metaMargemInput),
      });
      onSaved(res);
      setSavedFlash(true);
      setTimeout(() => setSavedFlash(false), 2500);
    } catch (err) {
      setSaveError(err instanceof ApiError ? err : new ApiError("Erro ao salvar a meta."));
    } finally {
      setSaving(false);
    }
  }

  const { realizado_vs_meta } = data;

  return (
    <Card>
      <CardHeader className="pb-1">
        <div className="flex items-center gap-2">
          <Target className="size-4 text-muted-foreground" />
          <CardTitle className="text-foreground">Meta de {data.mes_label}</CardTitle>
        </div>
        {data.meta.origem === "fallback" && (
          <p className="text-xs text-muted-foreground">
            Sem meta cadastrada pra {data.mes_label} ainda - mostrando a meta de{" "}
            {labelMes(data.meta.mes_fallback_usado ?? "")} como ponto de partida. Ajuste e salve.
          </p>
        )}
      </CardHeader>
      <CardContent className="space-y-4">
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
          <div className="space-y-1">
            <label className="text-sm font-medium">Meta de Receita Bruta</label>
            <div className="flex items-center gap-2">
              <span className="text-sm text-muted-foreground">R$</span>
              <Input
                type="number"
                step="0.01"
                min="0"
                placeholder="0,00"
                className="font-tabular"
                value={metaReceitaInput}
                onChange={(e) => setMetaReceitaInput(e.target.value)}
              />
            </div>
            {realizado_vs_meta.receita_pct !== null && (
              <p className="text-xs">
                Realizado: <span className="font-tabular">{formatCurrencyBRL(data.dre.receita_bruta)}</span>{" "}
                <span className={realizado_vs_meta.receita_atingida ? "text-success" : "text-warning"}>
                  ({formatPercent(realizado_vs_meta.receita_pct)} da meta)
                </span>
              </p>
            )}
          </div>
          <div className="space-y-1">
            <label className="text-sm font-medium">Meta de Margem Liquida Final (%)</label>
            <div className="flex items-center gap-2">
              <Input
                type="number"
                step="0.1"
                placeholder="0,0"
                className="font-tabular"
                value={metaMargemInput}
                onChange={(e) => setMetaMargemInput(e.target.value)}
              />
              <span className="text-sm text-muted-foreground">%</span>
            </div>
            {realizado_vs_meta.margem_diferenca_pp !== null && (
              <p className="text-xs">
                Realizado: <span className="font-tabular">{formatPercent(data.dre.margem_final_pct)}</span>{" "}
                <span className={realizado_vs_meta.margem_atingida ? "text-success" : "text-warning"}>
                  ({realizado_vs_meta.margem_diferenca_pp >= 0 ? "+" : ""}
                  {formatPercent(realizado_vs_meta.margem_diferenca_pp, 2)} p.p. vs a meta)
                </span>
              </p>
            )}
          </div>
        </div>

        {saveError && (
          <Alert variant="danger">
            <AlertTitle>Erro ao salvar</AlertTitle>
            <AlertDescription>{saveError.message}</AlertDescription>
          </Alert>
        )}

        <div className="flex items-center gap-3">
          <Button onClick={handleSave} disabled={saving}>
            <Save className="size-4" />
            {saving ? "Salvando..." : "Salvar meta"}
          </Button>
          {savedFlash && <span className="text-xs text-success">Salvo com sucesso.</span>}
        </div>
      </CardContent>
    </Card>
  );
}

function DreLine({
  label,
  value,
  strong,
  big,
  badge,
}: {
  label: string;
  value: number;
  strong?: boolean;
  big?: boolean;
  badge?: React.ReactNode;
}) {
  const negativo = value < 0;
  return (
    <div className={`flex items-center justify-between py-1.5 ${strong ? "font-semibold" : ""}`}>
      <span className={strong ? "text-foreground" : "text-muted-foreground"}>{label}</span>
      <span className="flex items-center gap-2">
        <span
          className={`font-tabular ${big ? "text-lg" : ""} ${
            strong ? (negativo ? "text-danger" : "text-success") : "text-foreground"
          }`}
        >
          {formatCurrencyBRL(value)}
        </span>
        {badge}
      </span>
    </div>
  );
}

function MonthSelector({ mes, onChange }: { mes: string; onChange: (m: string) => void }) {
  const hoje = mesAtual();
  function somarMes(m: string, delta: number): string {
    const [ano, mm] = m.split("-").map(Number);
    const idx = ano * 12 + (mm - 1) + delta;
    return `${Math.floor(idx / 12)}-${String((idx % 12) + 1).padStart(2, "0")}`;
  }
  return (
    <div className="flex items-center gap-3 text-sm">
      <Button variant="outline" size="icon" onClick={() => onChange(somarMes(mes, -1))}>
        <ChevronLeft className="size-4" />
      </Button>
      <span className="min-w-24 text-center font-medium">{labelMes(mes)}</span>
      <Button variant="outline" size="icon" onClick={() => onChange(somarMes(mes, 1))}>
        <ChevronRight className="size-4" />
      </Button>
      {mes !== hoje && (
        <Button variant="ghost" size="sm" onClick={() => onChange(hoje)}>
          Voltar pro mes atual
        </Button>
      )}
    </div>
  );
}

function DreMensalLoading() {
  return (
    <div className="mx-auto max-w-3xl space-y-5">
      <Skeleton className="h-9 w-64" />
      <Skeleton className="h-96" />
    </div>
  );
}
