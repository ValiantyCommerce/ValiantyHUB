import Link from "next/link";
import { ArrowRight } from "lucide-react";
import { ModuleIcon } from "@/components/shell/module-icon";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { cn } from "@/lib/utils";
import type { ModuleStatus } from "@/lib/modules-registry";

export function ModuleCard({
  icon,
  name,
  description,
  href,
  status,
  variant = "default",
}: {
  icon: string;
  name: string;
  description: string;
  href: string;
  status?: ModuleStatus;
  variant?: "default" | "glass";
}) {
  const disabled = status === "coming-soon";
  const glass = variant === "glass";

  const card = (
    <Card
      className={cn(
        "group h-full transition-all duration-300",
        glass
          ? "glass-card glow-on-hover"
          : disabled
            ? "opacity-50"
            : "hover:border-accent/60 hover:bg-muted/30",
        !disabled && "hover:-translate-y-0.5"
      )}
    >
      <CardHeader className="flex-row items-start justify-between gap-3 space-y-0">
        <div
          className={cn(
            "flex size-10 items-center justify-center rounded-md text-accent transition-transform duration-300 group-hover:scale-110",
            glass ? "bg-accent/20" : "bg-accent/15"
          )}
        >
          <ModuleIcon name={icon} />
        </div>
        {status === "beta" && <Badge variant="warning">Beta</Badge>}
        {status === "coming-soon" && <Badge variant="secondary">Em breve</Badge>}
      </CardHeader>
      <CardContent className="space-y-1.5">
        <CardTitle className="text-base font-semibold text-foreground">{name}</CardTitle>
        <CardDescription className="line-clamp-3">{description}</CardDescription>
        {!disabled && (
          <div className="flex items-center gap-1 pt-2 text-xs font-medium text-accent opacity-0 transition-opacity group-hover:opacity-100">
            Abrir <ArrowRight className="size-3.5" />
          </div>
        )}
      </CardContent>
    </Card>
  );

  if (disabled) {
    return (
      <div aria-disabled className="cursor-not-allowed">
        {card}
      </div>
    );
  }

  return <Link href={href}>{card}</Link>;
}
