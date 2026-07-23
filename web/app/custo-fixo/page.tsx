"use client";

import { useEffect, useState } from "react";
import { ChevronLeft, ChevronRight, Info, Save, Scale } from "lucide-react";
import { apiGet, apiPost, ApiError } from "@/lib/api-client";
import { numToInput, inputToNum } from "@/lib/number-input";
import type { CustoFixoExtraLine, CustoFixoResponse, PontoEquilibrio } from "@/lib/types";
import { formatCurrencyBRL, formatPercent } from "@/lib/format";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Button } from "@/components/ui/button";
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
import { MargemBadge } from "@/components/shared/margem-badge";
import { classifyMargem } from "@/lib/format";

const N_EXTRAS = 5;
const MESES_LABEL = ["Jan", "Fev", "Mar", "Abr", "Mai", "Jun", "Jul", "Ago", "Set", "Out", "Nov", "Dez"];

function mesAtual(): string {
  const d = new Date();
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}`;
}

function somarMes(mes: string, delta: number): string {
  const [ano, m] = mes.split("-").map(Number);
  const idx = ano * 12 + (m - 1) + delta;
  return `${Math.floor(idx / 12)}-${String((idx % 12) + 1).padStart(2, "0")}`;
}

function labelMes(mes: string): string {
  const [ano, m] = mes.split("-").map(Number);
  return `${MESES_LABEL[(m ?? 1) - 1] ?? mes}/${ano}`;
}

/** Linha de gasto extra com o valor como string solta (ver
 * web/lib/number-input.ts) - o mesmo campo "0 preso" reportado pelo
 * usuario na tela de Metas (21/07/2026) existia aqui tambem. */
interface ExtraLineInput {
  nome: string;
  valorInput: string;
}

function padExtrasInput(extras: CustoFixoExtraLine[]): ExtraLineInput[] {
  const out: ExtraLineInput[] = extras.map((e) => ({ nome: e.nome ?? "", valorInput: numToInput(e.valor) }));
  while (out.length < N_EXTRAS) out.push({ nome: "", valorInput: "" });
  return out.slice(0, N_EXTRAS);
}

export default function CustoFixoPage() {
  const [mes, setMes] = useState(mesAtual());
  const [data, setData] = useState<CustoFixoResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState<ApiError | null>(null);

  // Estado dos campos = string solta, digitada livremente (nunca "0"
  // fixo) - so vira numero no momento de montar o payload em handleSave.
  const [categoriasInput, setCategoriasInput] = useState<Record<string, string>>({});
  const [extrasInput, setExtrasInput] = useState<ExtraLineInput[]>(padExtrasInput([]));
  // Aliquota efetiva de imposto (item 6, 21/07/2026, ver CONTEXT.md) -
  // mesmo padrao string-solta dos outros campos numericos.
  const [aliquotaInput, setAliquotaInput] = useState("");
  const [saving, setSaving] = useState(false);
  const [saveError, setSaveError] = useState<ApiError | null>(null);
  const [savedFlash, setSavedFlash] = useState(false);

  useEffect(() => {
    let cancelled = false;
    // Padrao de fetch-in-effect (mesmo caso de lib/use-api.ts): liga o
    // indicador de carregamento antes da chamada assincrona.
    // eslint-disable-next-line react-hooks/set-state-in-effect
    setLoading(true);
    setLoadError(null);
    apiGet<CustoFixoResponse>(`/api/custo-fixo?mes=${mes}`)
      .then((res) => {
        if (cancelled) return;
        setData(res);
        setCategoriasInput(
          Object.fromEntries(Object.entries(res.categorias).map(([id, v]) => [id, numToInput(v)]))
        );
        setExtrasInput(padExtrasInput(res.extras));
        setAliquotaInput(numToInput(res.aliquota_imposto_pct));
      })
      .catch((err: unknown) => {
        if (cancelled) return;
        setLoadError(err instanceof ApiError ? err : new ApiError("Erro ao carregar custo fixo."));
      })
      .finally(() => {
        if (cancelled) return;
        setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [mes]);

  async function handleSave() {
    setSaving(true);
    setSaveError(null);
    try {
      const categorias = Object.fromEntries(
        Object.entries(categoriasInput).map(([id, v]) => [id, inputToNum(v) ?? 0])
      );
      const extras = extrasInput
        .map((e) => ({ nome: e.nome, valor: inputToNum(e.valorInput) ?? 0 }))
        .filter((e) => e.nome.trim() || e.valor);
      const payload = {
        mes_referencia: mes,
        categorias,
        extras,
        aliquota_imposto_pct: inputToNum(aliquotaInput),
      };
      const res = await apiPost<CustoFixoResponse>("/api/custo-fixo", payload);
      setData(res);
      setCategoriasInput(
        Object.fromEntries(Object.entries(res.categorias).map(([id, v]) => [id, numToInput(v)]))
      );
      setExtrasInput(padExtrasInput(res.extras));
      setAliquotaInput(numToInput(res.aliquota_imposto_pct));
      setSavedFlash(true);
      setTimeout(() => setSavedFlash(false), 2500);
    } catch (err) {
      setSaveError(err instanceof ApiError ? err : new ApiError("Erro ao salvar custo fixo."));
    } finally {
      setSaving(false);
    }
  }

  if (loading && !data) return <CustoFixoLoading />;
  if (loadError && !data) {
    return <ApiErrorAlert error={loadError} onRetry={() => setMes((m) => m)} />;
  }
  if (!data) return null;

  return (
    <div className="mx-auto max-w-5xl space-y-5">
      <MonthSelector mes={mes} onChange={setMes} />

      {data.origem === "fallback" && (
        <Alert>
          <Info className="mt-0.5 size-4 shrink-0" />
          <div>
            <AlertTitle>Ainda não há cálculo salvo pra {data.mes_label}</AlertTitle>
            <AlertDescription>
              Campos pré-preenchidos com os valores de {labelMes(data.mes_fallback_usado ?? "")}.
              Ajuste o que mudou e clique em salvar.
            </AlertDescription>
          </div>
        </Alert>
      )}
      {data.origem === "vazio" && (
        <Alert>
          <Info className="mt-0.5 size-4 shrink-0" />
          <div>
            <AlertTitle>Primeira vez usando a calculadora</AlertTitle>
            <AlertDescription>Preencha os campos abaixo e clique em salvar.</AlertDescription>
          </div>
        </Alert>
      )}

      <Card>
        <CardHeader>
          <CardTitle className="text-foreground">Custos fixos de {data.mes_label}</CardTitle>
        </CardHeader>
        <CardContent className="space-y-6">
          <div className="grid grid-cols-1 gap-x-8 gap-y-4 sm:grid-cols-2">
            {data.categorias_definicoes.map((cat) => (
              <div key={cat.id} className="space-y-1">
                <label className="text-sm font-medium">{cat.label}</label>
                <p className="text-xs text-muted-foreground">{cat.ajuda}</p>
                <div className="flex items-center gap-2">
                  <span className="text-sm text-muted-foreground">R$</span>
                  <Input
                    type="number"
                    step="0.01"
                    min="0"
                    placeholder="0,00"
                    className="font-tabular"
                    value={categoriasInput[cat.id] ?? ""}
                    onChange={(e) =>
                      setCategoriasInput((prev) => ({ ...prev, [cat.id]: e.target.value }))
                    }
                  />
                </div>
              </div>
            ))}
          </div>

          <div className="max-w-md space-y-1 rounded-md border border-border p-3">
            <label className="text-sm font-medium">Alíquota efetiva de imposto (%)</label>
            <p className="text-xs text-muted-foreground">
              Alíquota REAL que você paga (Simples Nacional/MEI) - não é mais fixa em 4%: depende
              da sua receita acumulada dos últimos 12 meses (RBT12). Confirme com seu contador ou
              no DAS mais recente. Deixe em branco pra continuar usando a que já está valendo.
            </p>
            <div className="flex items-center gap-2">
              <Input
                type="number"
                step="0.01"
                min="0"
                max="100"
                placeholder="ex: 4.92"
                className="w-32 font-tabular"
                value={aliquotaInput}
                onChange={(e) => setAliquotaInput(e.target.value)}
              />
              <span className="text-sm text-muted-foreground">%</span>
            </div>
            <p className="text-xs text-muted-foreground">
              Em uso agora pra este mês: <span className="font-tabular font-medium">
                {data.aliquota_imposto_efetiva_pct.toFixed(2)}%
              </span>{" "}
              (
              {data.aliquota_imposto_origem === "salvo"
                ? "cadastrada pra este mês"
                : data.aliquota_imposto_origem === "fallback"
                  ? `herdada de ${labelMes(data.aliquota_imposto_mes_fallback_usado ?? "")}`
                  : "padrão fixo do sistema - nenhuma alíquota cadastrada ainda"}
              )
            </p>
          </div>

          <div>
            <h3 className="mb-2 text-sm font-semibold">Outros gastos fixos (opcional)</h3>
            <div className="space-y-2">
              {extrasInput.map((extra, i) => (
                <div key={i} className="flex gap-2">
                  <Input
                    placeholder="Nome do gasto"
                    value={extra.nome}
                    onChange={(e) =>
                      setExtrasInput((prev) =>
                        prev.map((x, idx) => (idx === i ? { ...x, nome: e.target.value } : x))
                      )
                    }
                  />
                  <div className="flex w-40 shrink-0 items-center gap-2">
                    <span className="text-sm text-muted-foreground">R$</span>
                    <Input
                      type="number"
                      step="0.01"
                      min="0"
                      placeholder="0,00"
                      className="font-tabular"
                      value={extra.valorInput}
                      onChange={(e) =>
                        setExtrasInput((prev) =>
                          prev.map((x, idx) =>
                            idx === i ? { ...x, valorInput: e.target.value } : x
                          )
                        )
                      }
                    />
                  </div>
                </div>
              ))}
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
              {saving ? "Salvando..." : "Salvar e calcular"}
            </Button>
            {savedFlash && <span className="text-xs text-success">Salvo com sucesso.</span>}
          </div>
        </CardContent>
      </Card>

      {data.resultado ? (
        <ResultadoPanel resultado={data.resultado} />
      ) : (
        <p className="text-sm text-muted-foreground">
          Preencha os campos e clique em &quot;Salvar e calcular&quot; pra ver o custo fixo total,
          o ponto de equilíbrio e o rateio por produto.
        </p>
      )}
    </div>
  );
}

function MonthSelector({ mes, onChange }: { mes: string; onChange: (m: string) => void }) {
  const hoje = mesAtual();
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
          Voltar pro mês atual
        </Button>
      )}
    </div>
  );
}

function PontoEquilibrioCard({ titulo, ajuda, pe }: { titulo: string; ajuda: string; pe: PontoEquilibrio }) {
  return (
    <Card className="flex-1">
      <CardHeader className="pb-1">
        <CardTitle className="text-foreground">{titulo}</CardTitle>
        <p className="text-xs text-muted-foreground">{ajuda}</p>
      </CardHeader>
      <CardContent>
        {pe.aviso ? (
          <p className="text-sm text-warning">{pe.aviso}</p>
        ) : (
          <>
            <p className="font-tabular text-2xl font-semibold">
              {formatCurrencyBRL(pe.pe_reais)}{" "}
              <span className="text-sm font-normal text-muted-foreground">
                ({pe.pe_pedidos} pedido(s)/mês, no ritmo atual)
              </span>
            </p>
            <p className="mt-1 text-xs text-muted-foreground">
              Margem de contribuição: {formatPercent(pe.margem_contribuicao_pct)} · Ticket médio:{" "}
              {formatCurrencyBRL(pe.ticket_medio)}
            </p>
          </>
        )}
      </CardContent>
    </Card>
  );
}

function ResultadoPanel({ resultado }: { resultado: NonNullable<CustoFixoResponse["resultado"]> }) {
  return (
    <div className="space-y-5">
      <Card>
        <CardContent className="flex flex-wrap gap-6 pt-4">
          <div>
            <p className="text-xs text-muted-foreground">Custo fixo total (contábil)</p>
            <p className="font-tabular text-lg font-semibold">
              {formatCurrencyBRL(resultado.totais.total_contabil)}
            </p>
          </div>
          <div>
            <p className="text-xs text-muted-foreground">Custo fixo total (financeiro)</p>
            <p className="font-tabular text-lg font-semibold">
              {formatCurrencyBRL(resultado.totais.total_financeiro)}
            </p>
          </div>
          <div>
            <p className="text-xs text-muted-foreground">Depreciação</p>
            <p className="font-tabular text-lg text-muted-foreground">
              {formatCurrencyBRL(resultado.totais.depreciacao)}
            </p>
          </div>
        </CardContent>
      </Card>

      {resultado.usou_fallback_historico && (
        <Alert>
          <Info className="mt-0.5 size-4 shrink-0" />
          <div>
            <AlertTitle>Sem vendas registradas nesse mês ainda</AlertTitle>
            <AlertDescription>
              Usando o histórico completo ({resultado.total_pedidos_historico} pedido(s)) como
              referência pra margem de contribuição e o rateio por produto.
            </AlertDescription>
          </div>
        </Alert>
      )}

      <div className="flex items-center gap-2">
        <Scale className="size-4 text-muted-foreground" />
        <h2 className="text-sm font-semibold">Ponto de equilíbrio</h2>
      </div>
      <div className="flex flex-col gap-4 sm:flex-row">
        <PontoEquilibrioCard
          titulo="Contábil"
          ajuda="Considera todos os custos fixos, inclusive depreciação."
          pe={resultado.ponto_equilibrio_contabil}
        />
        <PontoEquilibrioCard
          titulo="Financeiro"
          ajuda="Exclui depreciação (não gera saída real de caixa)."
          pe={resultado.ponto_equilibrio_financeiro}
        />
      </div>

      <div>
        <h2 className="mb-2 text-sm font-semibold">
          Custo fixo rateado por produto{" "}
          <span className="text-xs font-normal text-muted-foreground">
            (proporcional à participação de cada produto na receita — rateio contábil)
          </span>
        </h2>
        <Card>
          <CardContent className="p-0">
            {resultado.rateio_por_produto.length === 0 ? (
              <p className="p-6 text-center text-sm text-muted-foreground">
                Sem produtos vendidos no período de referência pra ratear.
              </p>
            ) : (
              <Table>
                <TableHeader>
                  <TableRow>
                    <TableHead>SKU</TableHead>
                    <TableHead>Produto</TableHead>
                    <TableHead className="text-right">Receita</TableHead>
                    <TableHead className="text-right">% da receita</TableHead>
                    <TableHead className="text-right">Lucro (sem custo fixo)</TableHead>
                    <TableHead className="text-right">Custo fixo rateado</TableHead>
                    <TableHead className="text-right">Lucro com custo fixo</TableHead>
                    <TableHead>Margem final</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {resultado.rateio_por_produto.slice(0, 30).map((r) => (
                    <TableRow key={r.sku}>
                      <TableCell className="font-tabular">{r.sku}</TableCell>
                      <TableCell>{r.title ?? "—"}</TableCell>
                      <TableCell className="text-right font-tabular">
                        {formatCurrencyBRL(r.receita)}
                      </TableCell>
                      <TableCell className="text-right font-tabular">
                        {formatPercent(r.participacao_pct)}
                      </TableCell>
                      <TableCell className="text-right font-tabular">
                        {formatCurrencyBRL(r.lucro)}
                      </TableCell>
                      <TableCell className="text-right font-tabular">
                        {formatCurrencyBRL(r.custo_fixo_rateado)}
                      </TableCell>
                      <TableCell className="text-right font-tabular">
                        {formatCurrencyBRL(r.lucro_com_custo_fixo)}
                      </TableCell>
                      <TableCell>
                        <MargemBadge
                          status={classifyMargem(r.margem_com_custo_fixo_pct)}
                          value={r.margem_com_custo_fixo_pct}
                        />
                      </TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            )}
          </CardContent>
        </Card>
      </div>
    </div>
  );
}

function CustoFixoLoading() {
  return (
    <div className="mx-auto max-w-5xl space-y-5">
      <Skeleton className="h-9 w-64" />
      <Skeleton className="h-96" />
    </div>
  );
}
