import { AlertTriangle, WifiOff } from "lucide-react";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import type { ApiError } from "@/lib/api-client";

export function ApiErrorAlert({ error, onRetry }: { error: ApiError; onRetry: () => void }) {
  return (
    <Alert variant="danger">
      {error.offline ? <WifiOff className="mt-0.5 size-4 shrink-0" /> : <AlertTriangle className="mt-0.5 size-4 shrink-0" />}
      <div className="flex-1">
        <AlertTitle>{error.offline ? "Backend indisponivel" : "Erro ao consultar dados"}</AlertTitle>
        <AlertDescription className="mt-1">{error.message}</AlertDescription>
        <Button variant="outline" size="sm" className="mt-3" onClick={onRetry}>
          Tentar novamente
        </Button>
      </div>
    </Alert>
  );
}
