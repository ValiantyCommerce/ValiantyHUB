/**
 * Camada de brilho ambiente (blobs esmeralda/teal desfocados) que fica atras
 * de todo o conteudo. Renderizada no AppShell (nao mais so no lobby), cobrindo
 * a area de conteudo inteira a direita da sidebar — por isso `absolute inset-0`
 * dentro da coluna de conteudo (que e `relative`), sem nenhum recorte de
 * container centralizado. Pedido do usuario (21/07/2026): "coloca esse efeito
 * verde na tela toda" + "esta cortando".
 */
export function AmbientBackground() {
  return (
    <div
      aria-hidden
      className="pointer-events-none absolute inset-0 z-0 overflow-hidden"
    >
      <div className="blob blob-1 absolute -left-32 -top-40 size-[520px]" />
      <div className="blob blob-2 absolute -right-24 top-[-10%] size-[480px]" />
      <div className="blob blob-3 absolute bottom-[-20%] left-1/3 size-[600px]" />
      <div className="blob blob-4 absolute bottom-[10%] -left-40 size-[420px]" />
      {/* Vinheta suave: escurece as bordas pra o brilho nao encostar seco na
          quina da tela (o que dava aquela sensacao de "cortado"). */}
      <div
        className="absolute inset-0"
        style={{
          background:
            "radial-gradient(120% 80% at 50% 0%, transparent 40%, color-mix(in oklch, var(--background) 70%, transparent) 100%)",
        }}
      />
    </div>
  );
}
