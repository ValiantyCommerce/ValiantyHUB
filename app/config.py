"""
Configuracoes da aplicacao, lidas do arquivo .env.
"""
import os
from pathlib import Path
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")


class Settings:
    ML_CLIENT_ID: str = os.getenv("ML_CLIENT_ID", "")
    ML_CLIENT_SECRET: str = os.getenv("ML_CLIENT_SECRET", "")
    ML_REDIRECT_URI: str = os.getenv("ML_REDIRECT_URI", "https://httpbin.org/get")
    ML_AUTH_DOMAIN: str = os.getenv("ML_AUTH_DOMAIN", "https://auth.mercadolivre.com.br")
    ML_API_BASE: str = "https://api.mercadolibre.com"
    # API do Mercado Pago (dominio separado do ML). Usada pra conciliacao de
    # repasses: GET /v1/payments/{id} traz money_release_date/status, que nao
    # existe na API do ML. Ainda nao confirmado se o access_token do OAuth do
    # ML tem permissao pra chamar esse dominio - ver /debug/payment/{order_id}.
    MP_API_BASE: str = "https://api.mercadopago.com"

    TAX_RATE: float = float(os.getenv("TAX_RATE", "0.04"))

    # Valor fixo estimado que o ML credita por pedido enviado via Mercado
    # Envios Flex (nao vem exposto pela API de custo de frete, so no extrato).
    FLEX_COMPENSATION: float = float(os.getenv("FLEX_COMPENSATION", "11.0"))

    DATABASE_PATH: str = os.getenv("DATABASE_PATH", "./data/dre.db")

    # Caminho local (no seu PC) da planilha de custos do ERP. Se definido,
    # o sistema le direto desse arquivo toda vez que a pagina carrega -
    # nao precisa mais fazer upload manual em /erp. Deixe em branco pra
    # usar so o upload manual.
    ERP_SOURCE_PATH: str = os.getenv("ERP_SOURCE_PATH", "")

    # Alerta diario de margem critica (item 5 do modulo financeiro,
    # 21/07/2026) - decisao do usuario: so e-mail (gratis, via SMTP da
    # propria conta Gmail), sem custo nenhum, resumo 1x por dia. Ver
    # app/alerts_service.py e CONTEXT.md.
    ALERTAS_EMAIL_ATIVO: bool = os.getenv("ALERTAS_EMAIL_ATIVO", "0") == "1"
    ALERTAS_EMAIL_DESTINO: str = os.getenv("ALERTAS_EMAIL_DESTINO", "")
    ALERTAS_EMAIL_REMETENTE: str = os.getenv("ALERTAS_EMAIL_REMETENTE", "")
    ALERTAS_EMAIL_APP_PASSWORD: str = os.getenv("ALERTAS_EMAIL_APP_PASSWORD", "")
    ALERTAS_EMAIL_SMTP_HOST: str = os.getenv("ALERTAS_EMAIL_SMTP_HOST", "smtp.gmail.com")
    ALERTAS_EMAIL_SMTP_PORT: int = int(os.getenv("ALERTAS_EMAIL_SMTP_PORT", "465"))
    # Horario local (HH:MM) em que o resumo diario e enviado, se houver
    # pedido(s) com margem critica nas ultimas 24h.
    ALERTAS_HORARIO: str = os.getenv("ALERTAS_HORARIO", "08:00")


settings = Settings()


def validate_settings() -> list:
    """Retorna uma lista de problemas de configuracao, se houver."""
    problems = []
    if not settings.ML_CLIENT_ID:
        problems.append("ML_CLIENT_ID nao definido no .env")
    if not settings.ML_CLIENT_SECRET:
        problems.append("ML_CLIENT_SECRET nao definido no .env")
    if not settings.ML_REDIRECT_URI:
        problems.append("ML_REDIRECT_URI nao definido no .env")
    return problems
