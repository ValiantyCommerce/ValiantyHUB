"""
Alerta diario por e-mail quando ha pedido(s) com margem critica (item 5 do
modulo financeiro, ver CONTEXT.md, decisoes de 21/07/2026).

Decisoes do usuario (perguntadas antes de implementar):
1. Canal: SO E-MAIL - gratis (SMTP da propria conta Gmail, com App
   Password), sem depender de nenhuma API paga nem de servico terceiro
   (WhatsApp gratis de verdade so existe via API nao-oficial, tipo
   CallMeBot, que e so pra uso pessoal e instavel - pesquisado e descartado
   por enquanto).
2. Gatilho: RESUMO DIARIO (nao 1 alerta por pedido) - evita spam de
   notificacao. Roda 1x por dia, no horario configurado
   (`ALERTAS_HORARIO`, padrao 08:00 local), e so manda o e-mail se houver
   PELO MENOS 1 pedido com margem critica nas ultimas 24h (decisao
   default: nao manda e-mail "esta tudo bem" todo dia - documentado aqui,
   facil de mudar se o usuario preferir confirmacao diaria mesmo sem
   problema).

Desligado por padrao (`ALERTAS_EMAIL_ATIVO=0` no .env) - so liga depois
que o usuario configurar o e-mail de destino/remetente/senha de app.
"""
import asyncio
import smtplib
from datetime import datetime, timedelta
from email.mime.text import MIMEText

from . import storage
from .config import settings

CHECK_INTERVAL_SECONDS = 10 * 60  # confere a cada 10 min se ja passou do horario configurado


def _fmt_moeda(v) -> str:
    if v is None:
        return "-"
    return f"R$ {v:,.2f}".replace(",", "_").replace(".", ",").replace("_", ".")


def _hora_configurada_ja_passou(agora: datetime) -> bool:
    try:
        hh, mm = settings.ALERTAS_HORARIO.split(":")
        alvo = agora.replace(hour=int(hh), minute=int(mm), second=0, microsecond=0)
    except Exception:
        alvo = agora.replace(hour=8, minute=0, second=0, microsecond=0)
    return agora >= alvo


def _ja_enviado_hoje(hoje_str: str) -> bool:
    estado = storage.get_alerta_state()
    return bool(estado and estado.get("ultimo_resumo_enviado_em") == hoje_str)


def montar_resumo(agora: datetime = None) -> dict:
    """Pedidos pagos com margem critica nas ultimas 24h (a partir de
    orders_dre, que ja fica atualizado pela sincronizacao em background -
    esta funcao nao chama a API do ML)."""
    agora = agora or datetime.now()
    desde = (agora - timedelta(hours=24)).strftime("%Y-%m-%dT%H:%M:%S")
    pedidos = storage.list_orders_criticos_desde(desde)

    linhas = []
    lucro_total = 0.0
    for p in pedidos:
        lucro_total += p.get("lucro_liquido") or 0.0
        linhas.append(
            {
                "order_id": p.get("order_id"),
                "date_created": p.get("date_created"),
                "receita_bruta": p.get("receita_bruta"),
                "lucro_liquido": p.get("lucro_liquido"),
                "margem_liquida_pct": p.get("margem_liquida_pct"),
            }
        )
    return {"quantidade": len(linhas), "pedidos": linhas, "lucro_total": round(lucro_total, 2)}


def _montar_email(resumo: dict) -> MIMEText:
    linhas_txt = "\n".join(
        f"- Pedido {p['order_id']} ({p['date_created']}): receita {_fmt_moeda(p['receita_bruta'])}, "
        f"lucro {_fmt_moeda(p['lucro_liquido'])}, margem {p['margem_liquida_pct']:.1f}%"
        for p in resumo["pedidos"]
    )
    corpo = (
        f"Valianty HUB - Alerta de margem crítica\n\n"
        f"{resumo['quantidade']} pedido(s) pago(s) nas últimas 24h ficaram com margem líquida "
        f"crítica (abaixo de 8%, zero ou negativa).\n\n"
        f"{linhas_txt}\n\n"
        f"Lucro líquido somado desses pedidos: {_fmt_moeda(resumo['lucro_total'])}\n\n"
        f"Veja o detalhe completo em /orders (ou no módulo DRE do HUB)."
    )
    msg = MIMEText(corpo, _charset="utf-8")
    msg["Subject"] = f"[Valianty HUB] {resumo['quantidade']} pedido(s) com margem crítica hoje"
    msg["From"] = settings.ALERTAS_EMAIL_REMETENTE
    msg["To"] = settings.ALERTAS_EMAIL_DESTINO
    return msg


def enviar_email_resumo(resumo: dict):
    """Envia via SMTP SSL (Gmail por padrao). Levanta excecao se der
    errado - quem chama decide o que fazer (ver `verificar_e_enviar`)."""
    msg = _montar_email(resumo)
    with smtplib.SMTP_SSL(settings.ALERTAS_EMAIL_SMTP_HOST, settings.ALERTAS_EMAIL_SMTP_PORT) as server:
        server.login(settings.ALERTAS_EMAIL_REMETENTE, settings.ALERTAS_EMAIL_APP_PASSWORD)
        server.send_message(msg)


def verificar_e_enviar(agora: datetime = None) -> dict:
    """Chamada periodicamente pelo loop de background. So faz alguma coisa
    se: alerta ligado no .env, ja passou do horario configurado hoje, o
    resumo de hoje ainda nao foi enviado, e ha pelo menos 1 pedido critico
    nas ultimas 24h. Nunca derruba o servidor - qualquer erro (SMTP fora
    do ar, senha errada etc.) fica registrado em alertas_state."""
    agora = agora or datetime.now()
    hoje_str = agora.strftime("%Y-%m-%d")

    if not settings.ALERTAS_EMAIL_ATIVO:
        return {"enviado": False, "motivo": "alerta desligado (ALERTAS_EMAIL_ATIVO=0)"}
    if not (settings.ALERTAS_EMAIL_DESTINO and settings.ALERTAS_EMAIL_REMETENTE and settings.ALERTAS_EMAIL_APP_PASSWORD):
        return {"enviado": False, "motivo": "e-mail de destino/remetente/senha de app não configurados no .env"}
    if not _hora_configurada_ja_passou(agora):
        return {"enviado": False, "motivo": "ainda não chegou o horário configurado hoje"}
    if _ja_enviado_hoje(hoje_str):
        return {"enviado": False, "motivo": "resumo de hoje já foi enviado"}

    resumo = montar_resumo(agora)
    if resumo["quantidade"] == 0:
        # Decisão default (documentada acima): não manda e-mail "tudo bem"
        # todo dia - mas marca o dia como "conferido" pra não ficar
        # checando de novo a cada 10 min o dia inteiro.
        storage.save_alerta_state(ok=True, error=None, qtd_criticos=0, data_local=hoje_str)
        return {"enviado": False, "motivo": "nenhum pedido crítico nas últimas 24h"}

    try:
        enviar_email_resumo(resumo)
        storage.save_alerta_state(ok=True, error=None, qtd_criticos=resumo["quantidade"], data_local=hoje_str)
        return {"enviado": True, "quantidade": resumo["quantidade"]}
    except Exception as exc:
        storage.save_alerta_state(ok=False, error=str(exc), qtd_criticos=resumo["quantidade"], data_local=hoje_str)
        return {"enviado": False, "motivo": f"falha ao enviar: {exc}"}


async def background_alertas_loop():
    """Roda pra sempre em background (task asyncio criada no startup do
    FastAPI, mesmo padrao de sync_service.background_sync_loop) - confere
    a cada CHECK_INTERVAL_SECONDS se ja e hora de mandar o resumo diario.
    Nunca derruba o servidor por causa de erro aqui."""
    while True:
        try:
            await asyncio.to_thread(verificar_e_enviar)
        except Exception:
            pass
        await asyncio.sleep(CHECK_INTERVAL_SECONDS)
