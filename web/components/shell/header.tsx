"use client";

import { usePathname } from "next/navigation";
import { modulesRegistry, moduleGroups } from "@/lib/modules-registry";
import { ThemeToggle } from "@/components/shell/theme-toggle";

export function Header() {
  const pathname = usePathname();
  const currentModule = modulesRegistry.find((m) => pathname.startsWith(m.route));
  const currentGroup = moduleGroups.find((g) => pathname === `/${g.slug}`);

  let title = "Valianty HUB";
  let description: string | undefined;
  if (pathname === "/") {
    title = "Valianty HUB";
  } else if (currentGroup) {
    title = currentGroup.name;
    description = currentGroup.description;
  } else if (currentModule) {
    title = currentModule.name;
    description = currentModule.description;
  }

  return (
    <header className="flex h-14 shrink-0 items-center justify-between border-b border-border px-6">
      <div>
        <p className="text-sm font-medium text-foreground">{title}</p>
        {description && (
          <p className="hidden text-xs text-muted-foreground sm:block">{description}</p>
        )}
      </div>
      <ThemeToggle />
    </header>
  );
}
