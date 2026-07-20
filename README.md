# ML DRE - Etapa 1: Autenticacao

## O que essa etapa faz
Sobe um servidor FastAPI local com:
- `GET /` - pagina inicial, mostra se ja esta conectado ao Mercado Livre
- `GET /login` - gera o link de autorizacao do ML (OAuth2 + PKCE)
- `GET /finish` + `POST /finish` - formulario manual: voce cola a URL de
  retorno do ML e o sistema troca o `code` por `access_token`/`refresh_token`
- `GET /callback` - alternativa automatica, pronta pra quando voce tiver
  um dominio HTTPS proprio como redirect_uri

Os tokens ficam salvos em SQLite local (`data/dre.db`) e sao renovados
sozinhos pela funcao `get_valid_access_token()` em `app/auth.py`, que as
proximas etapas vao usar pra chamar a API de pedidos.

## Por que o fluxo de login e manual (colar URL)?

O Mercado Livre exige uma Redirect URI HTTPS valida e cadastrada no
DevCenter. Como voce ainda nao tem um dominio HTTPS proprio disponivel
(o hrbombas.com.br nao pode ser usado agora), a Redirect URI aponta pra
um placeholder publico e neutro: `https://httpbin.org/get`. Essa pagina
so devolve os parametros da URL na tela - nao precisa ser sua, nao
precisa de servidor rodando, so precisa ser HTTPS.

Fluxo:
1. Voce acessa `/login` e clica no link de autorizacao.
2. Autoriza sua conta ML.
3. O ML te redireciona pra `https://httpbin.org/get?code=...&state=...`.
4. Voce copia a URL inteira da barra de enderecos.
5. Cola em `/finish` e clica em "Concluir login".
6. O sistema troca o `code` por tokens e salva no banco.

Quando voce tiver um dominio HTTPS proprio, basta trocar `ML_REDIRECT_URI`
no `.env` pra `https://seudominio.com.br/callback`, cadastrar a mesma URL
no DevCenter, e o login passa a ser automatico via `/callback` (o codigo
ja esta pronto pra isso).

## Pre-requisitos
1. Aplicacao ja criada no DevCenter do Mercado Livre (voce ja tem).
2. No DevCenter, va em "Configuracoes e permissoes" e configure o campo
   **Callback URL** exatamente como: `https://httpbin.org/get`
3. Confirme que "Use PKCE" esta habilitado (o codigo ja usa PKCE).

## Setup
```bash
cd ml-dre
python3 -m venv venv
source venv/bin/activate   # Windows: venv\Scripts\activate
pip install -r requirements.txt
```

O arquivo `.env` ja vem preenchido com seu App ID e Client Secret. Se
precisar recriar, copie de `.env.example`.

## Rodar
```bash
uvicorn app.main:app --reload
```

Abra http://localhost:8000, clique em "Conectar com Mercado Livre" e
siga o fluxo de 2 passos (login -> colar URL em /finish).

## O que ja foi testado
- Servidor sobe sem erros (`/` responde 200)
- `/login` gera a URL de autorizacao correta com client_id, redirect_uri
  e parametros PKCE
- `/finish` trata corretamente: state invalido/expirado, URL sem code/state,
  e state valido (sem derrubar o servidor)
- A troca de code por token realmente chama `https://api.mercadolibre.com/oauth/token`
  (validado ate a chamada de rede; a troca completa com code real depende
  de voce fazer o login de verdade, que so pode ser testado com sua conta)

## Proximas etapas
2. Consumir a API de pedidos (orders) do ML
3. Ler custo do produto de um CSV exportado do ERP
4. Calcular o DRE por pedido e salvar no banco
5. Dashboard web em tempo real
