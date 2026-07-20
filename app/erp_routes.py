"""
Rotas para enviar/atualizar a planilha de custos do ERP.
"""
from fastapi import APIRouter, File, UploadFile
from fastapi.responses import HTMLResponse

from . import erp

router = APIRouter()


@router.get("/erp", response_class=HTMLResponse)
def erp_page():
    info = erp.erp_file_info()
    if info["exists"]:
        origem_txt = f" (origem: {info['origem']})" if info.get("origem") else ""
        caminho_txt = f"<p style='color:#666;font-size:0.85em'>{info['caminho']}</p>" if info.get("caminho") else ""
        status = (
            f"<p style='color:green'>Custos carregados em {info['updated_at']} "
            f"- {info['sku_count']} SKUs{origem_txt}.</p>"
            f"{caminho_txt}"
        )
    elif info.get("origem") == "arquivo local":
        status = (
            f"<p style='color:red'>Nao encontrei o arquivo configurado em ERP_SOURCE_PATH: "
            f"<code>{info['caminho']}</code></p>"
            f"<p style='color:#a60'>{info.get('erro', '')} Confira o caminho no .env.</p>"
        )
    else:
        status = "<p style='color:red'>Nenhum arquivo de custos carregado ainda.</p>"

    return HTMLResponse(
        "<h1>Custo do Produto (ERP)</h1>"
        f"{status}"
        "<p style='color:#666'>Se voce configurou ERP_SOURCE_PATH no .env, o sistema le "
        "esse arquivo direto do seu computador toda vez que a pagina carrega - basta "
        "salvar a planilha atualizada nesse caminho. O upload abaixo so e usado como "
        "alternativa/fallback.</p>"
        "<form method='post' action='/erp/upload' enctype='multipart/form-data'>"
        "<p>Enviar planilha manualmente (.xls, .xlsx ou .csv):</p>"
        "<input type='file' name='file' accept='.xls,.xlsx,.csv' required />"
        "<button type='submit'>Enviar</button>"
        "</form>"
        "<p style='margin-top:12px'><a href='/custo-fixo'>Custo Fixo e Ponto de Equilibrio</a> | "
        "<a href='/'>Voltar</a></p>"
    )


@router.post("/erp/upload", response_class=HTMLResponse)
async def erp_upload(file: UploadFile = File(...)):
    content = await file.read()
    try:
        count = erp.save_erp_file(content, file.filename)
    except Exception as exc:
        return HTMLResponse(
            f"<h1>Erro ao processar o arquivo</h1><pre>{exc}</pre>"
            "<p><a href='/erp'>Voltar e tentar de novo</a></p>",
            status_code=400,
        )
    return HTMLResponse(
        f"<h1>Custos atualizados!</h1><p>{count} SKUs carregados.</p>"
        "<p><a href='/orders'>Ver pedidos com custo do produto</a> | <a href='/erp'>Voltar</a></p>"
    )
