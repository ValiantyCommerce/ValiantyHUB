"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { AnimatePresence, motion } from "framer-motion";
import { ChevronDown } from "lucide-react";
import { moduleGroups, getModulesInGroup, getStandaloneModules } from "@/lib/modules-registry";
import { ModuleIcon } from "@/components/shell/module-icon";
import { cn } from "@/lib/utils";
import { EASE_OUT_EXPO } from "@/lib/motion";

function groupIsActive(groupSlug: string, pathname: string) {
  if (pathname === `/${groupSlug}`) return true;
  return getModulesInGroup(groupSlug).some((m) => pathname.startsWith(m.route));
}

function NavLink({
  href,
  icon,
  label,
  active,
  disabled,
  indent,
}: {
  href: string;
  icon: string;
  label: string;
  active: boolean;
  disabled?: boolean;
  indent?: boolean;
}) {
  return (
    <Link
      href={disabled ? "#" : href}
      aria-disabled={disabled}
      className={cn(
        "flex items-center gap-2.5 rounded-md px-3 py-2 text-sm transition-colors",
        indent && "ml-3 py-1.5 text-[13px]",
        disabled
          ? "cursor-not-allowed text-muted-foreground/50"
          : active
            ? "bg-accent text-accent-foreground"
            : "text-muted-foreground hover:bg-muted hover:text-foreground"
      )}
    >
      <ModuleIcon name={icon} className={indent ? "size-3.5" : "size-4"} />
      <span className="flex-1">{label}</span>
    </Link>
  );
}

/**
 * Cabecalho de grupo (ex.: "Financeiro") na sidebar. Botao, nao link: clicar
 * so abre/fecha (accordion) a lista de modulos do grupo embaixo - a pagina
 * de overview do grupo (`/[group]`, com a animacao cascata) continua
 * acessivel pelo card correspondente no lobby. Pedido do usuario (20/07/2026):
 * "quando eu clico no financeiro ele desça as opções ou suba e feche".
 */
function GroupHeader({
  icon,
  label,
  active,
  open,
  onToggle,
}: {
  icon: string;
  label: string;
  active: boolean;
  open: boolean;
  onToggle: () => void;
}) {
  return (
    <button
      type="button"
      onClick={onToggle}
      aria-expanded={open}
      className={cn(
        "flex w-full items-center gap-2.5 rounded-md px-3 py-2 text-left text-sm transition-colors",
        active
          ? "bg-accent text-accent-foreground"
          : "text-muted-foreground hover:bg-muted hover:text-foreground"
      )}
    >
      <ModuleIcon name={icon} className="size-4" />
      <span className="flex-1">{label}</span>
      <ChevronDown
        className={cn("size-3.5 shrink-0 transition-transform duration-300", open && "rotate-180")}
      />
    </button>
  );
}

export function Sidebar() {
  const pathname = usePathname();
  const standalone = getStandaloneModules();
  const [openGroups, setOpenGroups] = useState<Record<string, boolean>>({});

  useEffect(() => {
    // Abre automaticamente o grupo da pagina atual (ex.: entrar direto em
    // /dre por um link direto ja mostra o Financeiro expandido, sem
    // precisar clicar). Nao mexe em grupos que a pessoa ja abriu/fechou
    // manualmente noutro momento da sessao.
    // eslint-disable-next-line react-hooks/set-state-in-effect
    setOpenGroups((prev) => {
      const next = { ...prev };
      for (const g of moduleGroups) {
        if (groupIsActive(g.slug, pathname) && next[g.slug] === undefined) {
          next[g.slug] = true;
        }
      }
      return next;
    });
  }, [pathname]);

  return (
    <aside className="hidden w-60 shrink-0 flex-col border-r border-sidebar-border bg-sidebar md:flex">
      {/* Clicar na marca ja volta pro lobby - nao precisa de item "Lobby" separado. */}
      <Link
        href="/"
        className="flex items-center gap-2 border-b border-sidebar-border px-4 py-4 transition-opacity hover:opacity-80"
      >
        <div className="flex size-7 items-center justify-center rounded-md bg-accent text-accent-foreground text-sm font-bold">
          V
        </div>
        <div className="leading-tight">
          <p className="text-sm font-semibold">Valianty HUB</p>
          <p className="text-[11px] text-muted-foreground">Gestao interna</p>
        </div>
      </Link>

      <nav className="flex-1 space-y-1 overflow-y-auto p-2">
        {moduleGroups.map((group) => {
          const items = getModulesInGroup(group.slug);
          const active = groupIsActive(group.slug, pathname);
          const open = openGroups[group.slug] ?? false;
          return (
            <div key={group.slug} className="pb-1">
              <GroupHeader
                icon={group.icon}
                label={group.name}
                active={active}
                open={open}
                onToggle={() =>
                  setOpenGroups((prev) => ({ ...prev, [group.slug]: !(prev[group.slug] ?? false) }))
                }
              />
              <AnimatePresence initial={false}>
                {open && (
                  <motion.div
                    key="content"
                    initial={{ height: 0, opacity: 0 }}
                    animate={{ height: "auto", opacity: 1 }}
                    exit={{ height: 0, opacity: 0 }}
                    transition={{ duration: 0.28, ease: EASE_OUT_EXPO }}
                    className="overflow-hidden"
                  >
                    <div className="mt-0.5 space-y-0.5 pt-0.5">
                      {items.map((mod) => (
                        <NavLink
                          key={mod.slug}
                          href={mod.route}
                          icon={mod.icon}
                          label={mod.name}
                          active={pathname.startsWith(mod.route)}
                          disabled={mod.status === "coming-soon"}
                          indent
                        />
                      ))}
                    </div>
                  </motion.div>
                )}
              </AnimatePresence>
            </div>
          );
        })}

        {/* Modulos sem grupo (ex.: Precificacao) aparecem direto abaixo dos
            grupos, sem rotulo "Outros modulos" separando (pedido do
            usuario, 22/07/2026) - visualmente ficam logo abaixo do
            Financeiro, mas sem entrar no accordion dele. */}
        {standalone.map((mod) => (
          <NavLink
            key={mod.slug}
            href={mod.route}
            icon={mod.icon}
            label={mod.name}
            active={pathname.startsWith(mod.route)}
            disabled={mod.status === "coming-soon"}
          />
        ))}
      </nav>
    </aside>
  );
}
