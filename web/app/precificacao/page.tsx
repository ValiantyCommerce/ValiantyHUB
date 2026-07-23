"use client";

import { useEffect, useState } from "react";
import {
  Calculator,
  ExternalLink,
  Info,
  Save,
  Search,
  Tag,
  Trash2,
  TrendingUp,
} from "lucide-react";
import { apiGet, apiPost, apiDelete, ApiError } from "@/lib/api-client";
import { numToInput, inputToNum } from "@/lib/number-input";
import { formatCurrencyBRL, formatDateTime, formatPercent, classifyMargem } from "@/lib/format";
import type {
  PrecificacaoCalcularResponse,
  PrecificacaoHistoricoItem,
  PrecificacaoHistoricoResponse,
  PrecificacaoMlbInfo,
  PrecificacaoModalidadeResultado,
} from "@/lib/types";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Checkbox } from "@/components/ui/checkbox";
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

type ModoValor = "valor" | "percentual";

/** Segmented toggle R$/% - usado nos campos "Custo Operacional" e "Lucro
 * Desejado", que podem ser digitados em valor absoluto ou percentual. */
function ToggleRSPercent({
  value,
  onChange,
}: {
  value: ModoValor;
  onChange: (v: ModoValor) => void;
}) {
  return (
    <div className="inline-flex overflow-hidden rounded-md border border-border">
      <button
        type="button"
        onClick={() => onChange("valor")}
        className={`px-2.5 py-1 text-xs font-medium transition-colors ${
          value === "valor" ? "bg-accent text-accent-foreground" : "text-muted-foreground hover:bg-muted"
        }`}
      >
        R$
      </button>
      <button
        type="button"
        onClick={() => onChange("percentual")}
        className={`px-2.5 py-1 text-xs font-medium transition-colors ${
          value === "percentual" ? "bg-accent text-accent-foreground" : "text-muted-foreground hover:bg-muted"
        }`}
      >
        %
      </button>
    </div>
  );
}

function FieldLabel({ children, ajuda }: { children: React.ReactNode; ajuda?: string }) {
  return (
    <div className="space-y-1">
      <label className="text-sm font-medium">{children}</label>
      {ajuda && <p className="text-xs text-muted-foreground">{ajuda}</p>}
    </div>
  );
}

export default function PrecificacaoPage() {
  // --- form: campos simples (string solta, ver web/lib/number-input.ts) ---
  const [nomeProduto, setNomeProduto] = useState("");
  const [precoVenda, setPrecoVenda] = useState("");
  const [custoProduto, setCustoProduto] = useState("");
  const [embalagem, setEmbalagem] = useState("");
  const [kitQtd, setKitQtd] = useState("1");
  const [impostoPct, setImpostoPct] = useState("");
  const [frete, setFrete] = useState("");
  const [antecipacaoPct, setAntecipacaoPct] = useState("");
  const [comissaoClassico, setComissaoClassico] = useState("");
  const [comissaoPremium, setComissaoPremium] = useState("");
  const [linkMlb, setLinkMlb] = useState("");
  const [fullSuper, setFullSuper] = useState(false);

  const [custoOperacionalValor, setCustoOperacionalValor] = useState("");
  const [custoOperacionalModo, setCustoOperacionalModo] = useState<ModoValor>("valor");
  const [lucroDesejadoValor, setLucroDesejadoValor] = useState("");
  const [lucroDesejadoModo, setLucroDesejadoModo] = useState<ModoValor>("percentual");

  // Preco de Venda e Lucro Desejado sao mutuamente exclusivos - preencher
  // um trava o outro (fica desabilitado), so libera de novo apagando o que
  // foi preenchido primeiro (pedido do usuario, 22/07/2026).
  const precoVendaPreenchido = precoVenda.trim() !== "";
  const lucroDesejadoPreenchido = lucroDesejadoValor.trim() !== "";

  // --- busca de comissao via MLB ---
  const [mlbLoading, setMlbLoading] = useState(false);
  const [mlbInfo, setMlbInfo] = useState<PrecificacaoMlbInfo | null>(null);
  const [mlbError, setMlbError] = useState<string | null>(null);

  // --- calculo + historico ---
  const [resultado, setResultado] = useState<PrecificacaoCalcularResponse["resultado"] | null>(null);
  const [historico, setHistorico] = useState<PrecificacaoHistoricoItem[]>([]);
  const [historicoLoading, setHistoricoLoading] = useState(true);
  const [historicoError, setHistoricoError] = useState<ApiError | null>(null);
  const [calculando, setCalculando] = useState(false);
  const [calcError, setCalcError] = useState<ApiError | null>(null);
  const [apagandoId, setApagandoId] = useState<number | null>(null);

  function loadHistorico(onDone?: () => void) {
    let cancelled = false;
    setHistoricoLoading(true);
    setHistoricoError(null);
    apiGet<PrecificacaoHistoricoResponse>("/api/precificacao?limit=50")
      .then((res) => {
        if (cancelled) return;
        setHistorico(res.historico);
      })
      .catch((err: unknown) => {
        if (cancelled) return;
        setHistoricoError(err instanceof ApiError ? err : new ApiError("Erro ao carregar historico."));
      })
      .finally(() => {
        if (cancelled) return;
        setHistoricoLoading(false);
        onDone?.();
      });
    return () => {
      cancelled = true;
    };
  }

  useEffect(() => {
    return loadHistorico();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  async function handleBuscarMlb() {
    if (!linkMlb.trim()) return;
    setMlbLoading(true);
    setMlbError(null);
    setMlbInfo(null);
    try {
      const precoAtual = inputToNum(precoVenda);
      const qs = new URLSearchParams({ mlb: linkMlb.trim() });
      if (precoAtual) qs.set("preco", String(precoAtual));
      const info = await apiGet<PrecificacaoMlbInfo>(`/api/precificacao/mlb-info?${qs.toString()}`);
      setMlbInfo(info);
      if (info.erro) {
        setMlbError(info.erro);
      } else {
        if (info.comissao_classico_pct !== null && info.comissao_classico_pct !== undefined) {
          setComissaoClassico(numToInput(info.comissao_classico_pct));
        }
        if (info.comissao_premium_pct !== null && info.comissao_premium_pct !== undefined) {
          setComissaoPremium(numToInput(info.comissao_premium_pct));
        }
      }
    } catch (err) {
      setMlbError(err instanceof ApiError ? err.message : "Erro ao buscar dados do anuncio.");
    } finally {
      setMlbLoading(false);
    }
  }

  async function handleCalcular() {
    setCalculando(true);
    setCalcError(null);
    try {
      const payload = {
        nome_produto: nomeProduto,
        preco_venda: inputToNum(precoVenda),
        custo_produto: inputToNum(custoProduto) ?? 0,
        embalagem: inputToNum(embalagem) ?? 0,
        kit_qtd: Math.max(1, Math.round(inputToNum(kitQtd) ?? 1)),
        imposto_pct: inputToNum(impostoPct) ?? 0,
        custo_operacional_valor: inputToNum(custoOperacionalValor) ?? 0,
        custo_operacional_modo: custoOperacionalModo,
        lucro_desejado_valor: inputToNum(lucroDesejadoValor),
        lucro_desejado_modo: lucroDesejadoModo,
        frete: inputToNum(frete) ?? 0,
        antecipacao_pct: inputToNum(antecipacaoPct),
        link_mlb: linkMlb || null,
        comissao_classico_pct: inputToNum(comissaoClassico) ?? 0,
        comissao_premium_pct: inputToNum(comissaoPremium) ?? 0,
        supermercado_full_super: fullSuper,
      };
      const res = await apiPost<PrecificacaoCalcularResponse>("/api/precificacao", payload);
      setResultado(res.resultado);
      setHistorico(res.historico);
    } catch (err) {
      setCalcError(err instanceof ApiError ? err : new ApiError("Erro ao calcular precificacao."));
    } finally {
      setCalculando(false);
    }
  }

  async function handleApagarHistorico(id: number) {
    setApagandoId(id);
    try {
      const res = await apiDelete<{ apagou: boolean; historico: PrecificacaoHistoricoItem[] }>(
        `/api/precificacao/${id}`
      );
      setHistorico(res.historico);
    } catch {
      // falha silenciosa nao esconde nada critico - o item so continua na lista,
      // a pessoa pode tentar de novo.
    } finally {
      setApagandoId(null);
    }
  }

  return (
    <div className="mx-auto max-w-6xl space-y-6">
      <div className="flex items-center gap-2">
        <Tag className="size-5 text-accent" />
        <h1 className="text-lg font-semibold">Calculadora de Precificacao</h1>
      </div>
      <p className="max-w-3xl text-sm text-muted-foreground">
        Simule o preco de venda de um produto (novo ou ja cadastrado) no Mercado Livre, comparando o
        resultado no anuncio Classico e no Premium lado a lado, antes de publicar ou reajustar.
        Preencha o <b>Preco de Venda</b> pra ver a margem resultante, ou o <b>Lucro Desejado</b> pra
        descobrir o preco minimo necessario - nunca preencha os dois como obrigatorios, o sistema
        decide sozinho qual conta fazer.
      </p>

      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2 text-foreground">
            <Calculator className="size-4" /> Dados do produto
          </CardTitle>
        </CardHeader>
        <CardContent className="space-y-6">
          <div className="space-y-1.5">
            <FieldLabel>Nome do Produto</FieldLabel>
            <Input
              placeholder="ex: Boia gigante 2m"
              value={nomeProduto}
              onChange={(e) => setNomeProduto(e.target.value)}
            />
          </div>

          <div className="space-y-2 rounded-md border border-border p-3">
            <FieldLabel ajuda="Cole o link do anuncio ou digite o MLB - pre-preenche as comissoes de Classico/Premium abaixo (voce continua podendo editar). Integracao ainda nao confirmada com um anuncio real, ver aviso apos a busca.">
              Link ou MLB do anuncio (opcional)
            </FieldLabel>
            <div className="flex gap-2">
              <Input
                placeholder="https://produto.mercadolivre.com.br/MLB-... ou MLB1234567890"
                value={linkMlb}
                onChange={(e) => setLinkMlb(e.target.value)}
              />
              <Button variant="outline" onClick={handleBuscarMlb} disabled={mlbLoading || !linkMlb.trim()}>
                <Search className="size-4" />
                {mlbLoading ? "Buscando..." : "Buscar comissao"}
              </Button>
            </div>
            {mlbError && (
              <Alert variant="warning">
                <Info className="mt-0.5 size-4 shrink-0" />
                <AlertDescription>{mlbError}</AlertDescription>
              </Alert>
            )}
            {mlbInfo && !mlbInfo.erro && (
              <p className="text-xs text-success">
                Encontrado: {mlbInfo.item_title ?? mlbInfo.mlb_id} (categoria {mlbInfo.category_id}) -
                comissoes pre-preenchidas abaixo.
              </p>
            )}
          </div>

          <div className="grid grid-cols-1 gap-x-8 gap-y-5 sm:grid-cols-2">
            <div className="space-y-1.5">
              <FieldLabel
                ajuda={
                  lucroDesejadoPreenchido
                    ? "Apague o Lucro Desejado ao lado pra poder preencher este campo."
                    : "Preencha ISSO OU o Lucro Desejado ao lado, nunca os dois."
                }
              >
                Preco de Venda (R$)
              </FieldLabel>
              <Input
                type="number"
                step="0.01"
                min="0"
                placeholder="0,00"
                className="font-tabular"
                value={precoVenda}
                disabled={lucroDesejadoPreenchido}
                onChange={(e) => setPrecoVenda(e.target.value)}
              />
            </div>

            <div className="space-y-1.5">
              <div className="flex items-center justify-between">
                <FieldLabel
                  ajuda={
                    precoVendaPreenchido
                      ? "Apague o Preco de Venda ao lado pra poder preencher este campo."
                      : "Preencha ISSO OU o Preco de Venda ao lado, nunca os dois."
                  }
                >
                  Lucro Desejado
                </FieldLabel>
                <ToggleRSPercent value={lucroDesejadoModo} onChange={setLucroDesejadoModo} />
              </div>
              <Input
                type="number"
                step="0.01"
                min="0"
                placeholder={lucroDesejadoModo === "percentual" ? "0,00 (% margem)" : "0,00"}
                className="font-tabular"
                value={lucroDesejadoValor}
                disabled={precoVendaPreenchido}
                onChange={(e) => setLucroDesejadoValor(e.target.value)}
              />
            </div>

            <div className="space-y-1.5">
              <FieldLabel ajuda="Custo UNITARIO - sera multiplicado pela quantidade do kit abaixo.">
                Custo do Produto (R$)
              </FieldLabel>
              <Input
                type="number"
                step="0.01"
                min="0"
                placeholder="0,00"
                className="font-tabular"
                value={custoProduto}
                onChange={(e) => setCustoProduto(e.target.value)}
              />
            </div>

            <div className="space-y-1.5">
              <FieldLabel>Embalagem (R$, opcional)</FieldLabel>
              <Input
                type="number"
                step="0.01"
                min="0"
                placeholder="0,00"
                className="font-tabular"
                value={embalagem}
                onChange={(e) => setEmbalagem(e.target.value)}
              />
            </div>

            <div className="space-y-1.5">
              <FieldLabel ajuda="Quantas unidades do produto compoem o kit vendido.">Kit (Qtd)</FieldLabel>
              <Input
                type="number"
                step="1"
                min="1"
                className="font-tabular"
                value={kitQtd}
                onChange={(e) => setKitQtd(e.target.value)}
              />
            </div>

            <div className="space-y-1.5">
              <FieldLabel>Custo de Frete (R$)</FieldLabel>
              <Input
                type="number"
                step="0.01"
                min="0"
                placeholder="0,00"
                className="font-tabular"
                value={frete}
                onChange={(e) => setFrete(e.target.value)}
              />
            </div>

            <div className="space-y-1.5">
              <FieldLabel ajuda="Sobre a receita bruta.">Imposto (%)</FieldLabel>
              <Input
                type="number"
                step="0.01"
                min="0"
                placeholder="0,00"
                className="font-tabular"
                value={impostoPct}
                onChange={(e) => setImpostoPct(e.target.value)}
              />
            </div>

            <div className="space-y-1.5">
              <div className="flex items-center justify-between">
                <FieldLabel>Custo Operacional</FieldLabel>
                <ToggleRSPercent value={custoOperacionalModo} onChange={setCustoOperacionalModo} />
              </div>
              <Input
                type="number"
                step="0.01"
                min="0"
                placeholder={custoOperacionalModo === "percentual" ? "0,00 (% do preco)" : "0,00"}
                className="font-tabular"
                value={custoOperacionalValor}
                onChange={(e) => setCustoOperacionalValor(e.target.value)}
              />
            </div>

            <div className="space-y-1.5">
              <FieldLabel ajuda="So informativo - nao entra em nenhuma conta de lucro/margem.">
                Antecipacao (%)
              </FieldLabel>
              <Input
                type="number"
                step="0.01"
                min="0"
                placeholder="0,00"
                className="font-tabular"
                value={antecipacaoPct}
                onChange={(e) => setAntecipacaoPct(e.target.value)}
              />
            </div>

            <div className="space-y-1.5">
              <FieldLabel>% Comissao Classico</FieldLabel>
              <Input
                type="number"
                step="0.01"
                min="0"
                placeholder="0,00"
                className="font-tabular"
                value={comissaoClassico}
                onChange={(e) => setComissaoClassico(e.target.value)}
              />
            </div>

            <div className="space-y-1.5">
              <FieldLabel>% Comissao Premium</FieldLabel>
              <Input
                type="number"
                step="0.01"
                min="0"
                placeholder="0,00"
                className="font-tabular"
                value={comissaoPremium}
                onChange={(e) => setComissaoPremium(e.target.value)}
              />
            </div>
          </div>

          <div className="space-y-2">
            <label className="flex items-center gap-2 text-sm font-medium">
              <Checkbox checked={fullSuper} onCheckedChange={(v) => setFullSuper(v === true)} />
              Supermercado (Full Super)
            </label>
            {fullSuper && (
              <Alert>
                <Info className="mt-0.5 size-4 shrink-0" />
                <div>
                  <AlertTitle>Regra de taxas do Full Super ainda nao confirmada</AlertTitle>
                  <AlertDescription>
                    Este toggle e so informativo por enquanto - nenhum calculo acima muda com ele
                    ligado (nao ha dado confirmado de como as taxas do programa Full Super funcionam
                    nesta conta). Consulte a{" "}
                    <a
                      href="https://vendedores.mercadolivre.com.br"
                      target="_blank"
                      rel="noreferrer"
                      className="inline-flex items-center gap-1 text-accent underline underline-offset-2"
                    >
                      Central de Vendedores do Mercado Livre <ExternalLink className="size-3" />
                    </a>{" "}
                    pras regras atualizadas.
                  </AlertDescription>
                </div>
              </Alert>
            )}
          </div>

          {calcError && (
            <Alert variant="danger">
              <AlertTitle>Erro ao calcular</AlertTitle>
              <AlertDescription>{calcError.message}</AlertDescription>
            </Alert>
          )}

          <Button onClick={handleCalcular} disabled={calculando}>
            <Save className="size-4" />
            {calculando ? "Calculando..." : "Calcular e salvar"}
          </Button>
        </CardContent>
      </Card>

      {resultado && (
        <div className="space-y-3">
          <div className="flex items-center gap-2">
            <TrendingUp className="size-4 text-muted-foreground" />
            <h2 className="text-sm font-semibold">
              Resultado {resultado.nome_produto ? `- ${resultado.nome_produto}` : ""}
            </h2>
          </div>
          <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
            <ModalidadeCard titulo="Classico" resultado={resultado.classico} />
            <ModalidadeCard titulo="Premium" resultado={resultado.premium} />
          </div>
        </div>
      )}

      <div className="space-y-3">
        <h2 className="text-sm font-semibold">Historico de simulacoes</h2>
        {historicoLoading ? (
          <Skeleton className="h-40" />
        ) : historicoError ? (
          <ApiErrorAlert error={historicoError} onRetry={() => loadHistorico()} />
        ) : historico.length === 0 ? (
          <p className="text-sm text-muted-foreground">
            Nenhuma simulacao calculada ainda - preencha o formulario acima e clique em &quot;Calcular
            e salvar&quot;.
          </p>
        ) : (
          <Card>
            <CardContent className="p-0">
              <Table>
                <TableHeader>
                  <TableRow>
                    <TableHead>Produto</TableHead>
                    <TableHead>Data</TableHead>
                    <TableHead>Modo</TableHead>
                    <TableHead className="text-right">Preco Classico</TableHead>
                    <TableHead>Margem Classico</TableHead>
                    <TableHead className="text-right">Preco Premium</TableHead>
                    <TableHead>Margem Premium</TableHead>
                    <TableHead className="w-9" />
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {historico.map((h) => (
                    <TableRow key={h.id}>
                      <TableCell>{h.nome_produto || "—"}</TableCell>
                      <TableCell className="text-xs text-muted-foreground">
                        {formatDateTime(new Date(h.created_at * 1000).toISOString())}
                      </TableCell>
                      <TableCell className="text-xs text-muted-foreground">
                        {h.modo_usado === "A" ? "Preco → Margem" : "Margem → Preco"}
                      </TableCell>
                      <TableCell className="text-right font-tabular">
                        {formatCurrencyBRL(h.classico?.preco_venda)}
                      </TableCell>
                      <TableCell>
                        <MargemBadge
                          status={classifyMargem(h.classico?.margem_pct)}
                          value={h.classico?.margem_pct ?? null}
                        />
                      </TableCell>
                      <TableCell className="text-right font-tabular">
                        {formatCurrencyBRL(h.premium?.preco_venda)}
                      </TableCell>
                      <TableCell>
                        <MargemBadge
                          status={classifyMargem(h.premium?.margem_pct)}
                          value={h.premium?.margem_pct ?? null}
                        />
                      </TableCell>
                      <TableCell>
                        <Button
                          variant="ghost"
                          size="icon"
                          className="size-7 text-muted-foreground hover:text-danger"
                          disabled={apagandoId === h.id}
                          onClick={() => handleApagarHistorico(h.id)}
                          aria-label="Apagar simulacao"
                        >
                          <Trash2 className="size-3.5" />
                        </Button>
                      </TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            </CardContent>
          </Card>
        )}
      </div>
    </div>
  );
}

function ModalidadeCard({
  titulo,
  resultado,
}: {
  titulo: string;
  resultado: PrecificacaoModalidadeResultado;
}) {
  return (
    <Card>
      <CardHeader className="flex flex-row items-center justify-between pb-2">
        <CardTitle className="text-foreground">{titulo}</CardTitle>
        {!resultado.inviavel && (
          <MargemBadge status={resultado.margem_status} value={resultado.margem_pct} />
        )}
      </CardHeader>
      <CardContent className="space-y-4">
        {resultado.inviavel ? (
          <Alert variant="warning">
            <Info className="mt-0.5 size-4 shrink-0" />
            <AlertDescription>{resultado.aviso}</AlertDescription>
          </Alert>
        ) : (
          <>
            <div className="flex items-baseline justify-between">
              <span className="text-xs text-muted-foreground">Preco de venda</span>
              <span className="font-tabular text-xl font-semibold">
                {formatCurrencyBRL(resultado.preco_venda)}
              </span>
            </div>
            <p className="text-xs text-muted-foreground">
              Comissao usada: <span className="font-tabular">{formatPercent(resultado.comissao_pct)}</span>
            </p>

            {resultado.meta_referencia && (
              <Alert variant={resultado.meta_referencia.bateu ? "default" : "warning"}>
                <Info className="mt-0.5 size-4 shrink-0" />
                <AlertDescription>
                  {resultado.meta_referencia.tipo === "percentual"
                    ? `Meta de margem: ${formatPercent(resultado.meta_referencia.meta)} - `
                    : `Meta de lucro: ${formatCurrencyBRL(resultado.meta_referencia.meta)} - `}
                  {resultado.meta_referencia.bateu ? "bateu a meta" : "ficou abaixo da meta"}
                  {resultado.meta_referencia.diferenca !== null && (
                    <>
                      {" "}
                      (
                      {resultado.meta_referencia.tipo === "percentual"
                        ? `${resultado.meta_referencia.diferenca >= 0 ? "+" : ""}${resultado.meta_referencia.diferenca.toFixed(2)} p.p.`
                        : formatCurrencyBRL(resultado.meta_referencia.diferenca)}
                      )
                    </>
                  )}
                </AlertDescription>
              </Alert>
            )}

            <div className="space-y-1 border-t border-border pt-3">
              {resultado.deducoes.map((d) => (
                <div key={d.label} className="flex items-center justify-between text-sm">
                  <span className="text-muted-foreground">{d.label}</span>
                  <span className="font-tabular text-danger">- {formatCurrencyBRL(d.valor)}</span>
                </div>
              ))}
            </div>

            <div className="space-y-1 border-t border-border pt-3">
              <div className="flex items-center justify-between">
                <span className="text-sm font-medium">Margem Final</span>
                <div className="text-right">
                  <div className="font-tabular font-semibold text-success">
                    {formatCurrencyBRL(resultado.lucro)}
                  </div>
                  <div className="font-tabular text-xs text-success">
                    {formatPercent(resultado.margem_pct)}
                  </div>
                </div>
              </div>
              <div className="flex items-center justify-between text-xs text-muted-foreground">
                <span>Markup (sobre o custo)</span>
                <span className="font-tabular">{formatPercent(resultado.markup_pct)}</span>
              </div>
            </div>

            <div className="flex items-center justify-between border-t border-border pt-3">
              <span className="text-sm font-medium">ROI-Lucro</span>
              <span
                className={`font-tabular text-lg font-semibold ${
                  (resultado.roi_pct ?? 0) >= 0 ? "text-success" : "text-danger"
                }`}
              >
                {resultado.roi_pct !== null ? `${resultado.roi_pct >= 0 ? "+" : ""}${formatPercent(resultado.roi_pct)}` : "—"}
              </span>
            </div>
          </>
        )}
      </CardContent>
    </Card>
  );
}
