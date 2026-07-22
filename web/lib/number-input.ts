/**
 * Helpers pra campos numericos controlados que aceitam digitacao livre
 * (inclusive apagar tudo), sem o "0 preso" que nao dava pra apagar -
 * bug reportado pelo usuario em 21/07/2026 na tela de Metas, e que
 * existia com o mesmo padrao em outros formularios (Custo Fixo).
 *
 * A causa: campo numerico controlado direto por um `number` que comeca
 * em 0 (`value={n}` com `Number(e.target.value)` a cada tecla) mostra
 * literalmente "0" no input; digitar sem apagar esse "0" antes concatena
 * em vez de substituir. A correcao e guardar o que a pessoa digitou como
 * STRING solta (livre, pode ficar vazia) e so converter pra numero no
 * momento de usar o valor (salvar/enviar), nunca a cada tecla.
 */
export function numToInput(n: number | null | undefined): string {
  return n === null || n === undefined || n === 0 ? "" : String(n);
}

/** Converte o texto digitado pra numero. Aceita virgula como separador
 * decimal (comum digitar em pt-BR mesmo em input numerico). Campo vazio
 * ou invalido -> null (o chamador decide o default, geralmente 0). */
export function inputToNum(s: string): number | null {
  const trimmed = s.trim().replace(",", ".");
  if (trimmed === "") return null;
  const n = Number(trimmed);
  return Number.isNaN(n) ? null : n;
}
