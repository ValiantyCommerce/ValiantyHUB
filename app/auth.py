"""
Fluxo de autenticacao OAuth2 (Authorization Code + PKCE) com o Mercado Livre.

Como o Mercado Livre exige uma Redirect URI HTTPS valida e cadastrada, e
nem sempre voce tem um dominio proprio pra receber esse retorno, este
fluxo usa um placeholder publico (https://httpbin.org/get, configuravel
via ML_REDIRECT_URI) que apenas ecoa os parametros da URL. Depois do
login, voce copia a URL que apareceu no navegador e cola em /finish.

Rotas:
  GET  /login    -> gera a URL de autorizacao do ML e mostra o link
  GET  /finish   -> formulario pra colar a URL de retorno
  POST /finish   -> extrai code/state da URL colada e troca por tokens
  GET  /callback -> alternativa automatica, para quando voce tiver um
                     dominio HTTPS proprio configurado como redirect_uri

Funcoes utilitarias:
  get_valid_access_token() -> usada pelo restante do sistema para pegar um
                               access_token sempre valido (renova sozinho).
"""
import base64
import hashlib
import os
import secrets
import time
from urllib.parse import parse_qs, urlencode, urlparse

import httpx
from fastapi import APIRouter, Form, Request
from fastapi.responses import HTMLResponse, RedirectResponse

from . import storage
from .config import settings

router = APIRouter()


def _generate_pkce_pair():
    verifier = base64.urlsafe_b64encode(os.urandom(40)).rstrip(b"=").decode("ascii")
    challenge = (
        base64.urlsafe_b64encode(hashlib.sha256(verifier.encode("ascii")).digest())
        .rstrip(b"=")
        .decode("ascii")
    )
    return verifier, challenge


def _build_authorize_url() -> str:
    state = secrets.token_urlsafe(16)
    verifier, challenge = _generate_pkce_pair()
    storage.save_oauth_state(state, verifier)

    params = {
        "response_type": "code",
        "client_id": settings.ML_CLIENT_ID,
        "redirect_uri": settings.ML_REDIRECT_URI,
        "state": state,
        "code_challenge": challenge,
        "code_challenge_method": "S256",
    }
    return f"{settings.ML_AUTH_DOMAIN}/authorization?{urlencode(params)}"


@router.get("/login", response_class=HTMLResponse)
def login():
    url = _build_authorize_url()
    return HTMLResponse(
        "<h1>Passo 1 de 2</h1>"
        f"<p><a href='{url}' target='_blank'>Clique aqui para autorizar no Mercado Livre</a></p>"
        "<p>Depois de autorizar, você cai numa página (httpbin.org) mostrando os "
        "parâmetros da URL. Copie a URL completa da barra de endereços e cole em "
        "<a href='/finish'>/finish</a>.</p>"
    )


def _extract_code_state(raw: str):
    raw = raw.strip()
    query = raw.split("?", 1)[1] if "?" in raw else raw
    qs = parse_qs(query)
    code = qs.get("code", [None])[0]
    state = qs.get("state", [None])[0]
    return code, state


def _exchange_code_for_token(code: str, state: str) -> HTMLResponse:
    verifier = storage.pop_oauth_state(state)
    if not verifier:
        return HTMLResponse(
            "<h1>State inválido ou expirado</h1>"
            "<p>Tente fazer login novamente em <a href='/login'>/login</a>.</p>",
            status_code=400,
        )

    token_url = f"{settings.ML_API_BASE}/oauth/token"
    payload = {
        "grant_type": "authorization_code",
        "client_id": settings.ML_CLIENT_ID,
        "client_secret": settings.ML_CLIENT_SECRET,
        "code": code,
        "redirect_uri": settings.ML_REDIRECT_URI,
        "code_verifier": verifier,
    }
    resp = httpx.post(token_url, data=payload, headers={"accept": "application/json"})
    if resp.status_code != 200:
        return HTMLResponse(
            f"<h1>Falha ao trocar code por token</h1><pre>{resp.status_code}\n{resp.text}</pre>"
            "<p><a href='/login'>Tentar de novo</a></p>",
            status_code=400,
        )

    data = resp.json()
    storage.save_tokens(
        access_token=data["access_token"],
        refresh_token=data["refresh_token"],
        user_id=data.get("user_id"),
        expires_in=data.get("expires_in", 21600),
    )
    return HTMLResponse(
        "<h1>Autenticado com sucesso!</h1>"
        "<p>Tokens salvos no banco local. Pode fechar esta aba.</p>"
        f"<p>User ID: {data.get('user_id')}</p>"
        "<p><a href='/'>Voltar para a página inicial</a></p>"
    )


@router.get("/finish", response_class=HTMLResponse)
def finish_form():
    return (
        "<h1>Passo 2 de 2</h1>"
        "<form method='post' action='/finish'>"
        "<p>Cole aqui a URL completa para onde você foi redirecionado "
        "(com ?code=...&amp;state=...):</p>"
        "<input type='text' name='raw_url' style='width:500px' autofocus />"
        "<button type='submit'>Concluir login</button>"
        "</form>"
    )


@router.post("/finish", response_class=HTMLResponse)
def finish_submit(raw_url: str = Form(...)):
    code, state = _extract_code_state(raw_url)
    if not code or not state:
        return HTMLResponse(
            "<h1>Não encontrei code/state nessa URL</h1>"
            "<p>Confira se colou a URL inteira (com http/https e a query string) "
            "e tente de novo.</p><p><a href='/finish'>Voltar</a></p>",
            status_code=400,
        )
    return _exchange_code_for_token(code, state)


@router.get("/callback", response_class=HTMLResponse)
def callback(request: Request, code: str = None, state: str = None, error: str = None):
    """Usada automaticamente somente se ML_REDIRECT_URI apontar para este servidor
    (ex: quando voce tiver um dominio HTTPS proprio)."""
    if error:
        return HTMLResponse(f"<h1>Erro na autorização</h1><p>{error}</p>", status_code=400)
    if not code or not state:
        return HTMLResponse(
            "<h1>Callback inválido</h1><p>Faltando code ou state na URL.</p>",
            status_code=400,
        )
    return _exchange_code_for_token(code, state)


def refresh_access_token() -> dict:
    """Renova o access_token usando o refresh_token salvo."""
    tokens = storage.get_tokens()
    if not tokens:
        raise RuntimeError("Nenhum token salvo. Faça login em /login primeiro.")

    token_url = f"{settings.ML_API_BASE}/oauth/token"
    payload = {
        "grant_type": "refresh_token",
        "client_id": settings.ML_CLIENT_ID,
        "client_secret": settings.ML_CLIENT_SECRET,
        "refresh_token": tokens["refresh_token"],
    }
    resp = httpx.post(token_url, data=payload, headers={"accept": "application/json"})
    resp.raise_for_status()
    data = resp.json()
    storage.save_tokens(
        access_token=data["access_token"],
        refresh_token=data["refresh_token"],
        user_id=data.get("user_id") or tokens.get("user_id"),
        expires_in=data.get("expires_in", 21600),
    )
    return storage.get_tokens()


def get_valid_access_token() -> str:
    """Retorna um access_token valido, renovando automaticamente se necessario."""
    tokens = storage.get_tokens()
    if not tokens:
        raise RuntimeError("Nenhum token salvo. Faça login em /login primeiro.")

    if int(time.time()) >= tokens["expires_at"] - 60:
        tokens = refresh_access_token()

    return tokens["access_token"]
