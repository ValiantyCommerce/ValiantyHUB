import { notFound } from "next/navigation";
import { getGroupBySlug, getModulesInGroup } from "@/lib/modules-registry";
import { ModuleIcon } from "@/components/shell/module-icon";
import { AnimatedModuleGrid } from "@/components/shared/animated-module-grid";

/**
 * Pagina generica de grupo (ex.: /financeiro). Rota dinamica de proposito:
 * um grupo novo (Estoque, Operacao...) precisa so de uma entrada nova em
 * `moduleGroups` (lib/modules-registry.ts) — nenhuma pasta nova aqui.
 */
export default async function GroupPage({ params }: { params: Promise<{ group: string }> }) {
  const { group: groupSlug } = await params;
  const group = getGroupBySlug(groupSlug);
  if (!group) notFound();

  const modules = getModulesInGroup(group.slug);

  return (
    <div className="mx-auto max-w-6xl space-y-6">
      <div className="flex items-center gap-3">
        <div className="flex size-11 items-center justify-center rounded-lg bg-accent/15 text-accent">
          <ModuleIcon name={group.icon} className="size-6" />
        </div>
        <div>
          <h1 className="text-xl font-semibold">{group.name}</h1>
          <p className="text-sm text-muted-foreground">{group.description}</p>
        </div>
      </div>

      {modules.length === 0 ? (
        <p className="text-sm text-muted-foreground">Nenhum modulo cadastrado neste grupo ainda.</p>
      ) : (
        <AnimatedModuleGrid modules={modules} />
      )}
    </div>
  );
}
