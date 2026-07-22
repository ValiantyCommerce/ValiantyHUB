/**
 * Helpers de formatacao compartilhados por todos os modulos.
 * Numeros financeiros sempre em pt-BR, sempre com fallback "—" pra
 * null/undefined/NaN (nunca mostrar "R$ NaN" ou "undefined" na tela).
 */

export function formatCurrencyBRL(value: number | null | undefined): string {
  if (value === null || value === undefined || Number.isNaN(value)) return "—";
  return value.toLocaleString("pt-BR", { style: "currency", currency: "BRL" });
}

export function formatPercent(value: number | null | undefined, digits = 1): string {
  if (value === null || value === undefined || Number.isNaN(value)) return "—";
  return `${value.toLocaleString("pt-BR", {
    minimumFractionDigits: digits,
    maximumFractionDigits: digits,
  })}%`;
}

export function formatNumber(value: number | null | undefined, digits = 0): string {
  if (value === null || value === undefined || Number.isNaN(value)) return "—";
  return value.toLocaleString("pt-BR", {
    minimumFractionDigits: digits,
    maximumFractionDigits: digits,
  });
}

export function formatDate(value: string | null | undefined): string {
  if (!value) return "—";
  const d = new Date(value);
  if (Number.isNaN(d.getTime())) return value;
  return d.toLocaleDateString("pt-BR");
}

export function formatDateTime(value: string | null | undefined): string {
  if (!value) return "—";
  const d = new Date(value);
  if (Number.isNaN(d.getTime())) return value;
  return d.toLocaleString("pt-BR");
}

/** Classifica margem liquida seguindo a regra de negocio do DRE:
 *  >=12,01% saudavel | 8%-12% atencao | <8% (inclusive negativa) critica */
export type MargemStatus = "saudavel" | "atencao" | "critica";

export function classifyMargem(margemPercent: number | null | undefined): MargemStatus | null {
  if (margemPercent === null || margemPercent === undefined || Number.isNaN(margemPercent)) {
    return null;
  }
  if (margemPercent >= 12.01) return "saudavel";
  if (margemPercent >= 8) return "atencao";
  return "critica";
}
