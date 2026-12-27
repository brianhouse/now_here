from pathlib import Path

import httpx2
import yaml
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware

config = yaml.safe_load(Path(__file__).with_name('config.yaml').read_text())
API = config['api'].rstrip('/')
AUTH = ({'authorization': f"Bearer {config['token']}"}
        if config.get('token') else {})

TO_API = {'accept', 'accept-encoding', 'content-type', 'content-length',
          'transfer-encoding', 'range', 'if-range', 'if-none-match',
          'if-modified-since'}
TO_BROWSER = {'content-type', 'content-length', 'content-encoding',
              'content-disposition', 'content-range', 'accept-ranges',
              'etag', 'last-modified', 'x-content-type-options'}

client = httpx2.AsyncClient(timeout=httpx2.Timeout(None, connect=5),
                            trust_env=False)
app = FastAPI(openapi_url=None)


def pick(headers, names):
    return {k: v for k, v in headers.items() if k.lower() in names}


def error(status, code, detail):
    return JSONResponse({'error': code, 'detail': detail}, status)


def from_this_app(request):
    site = request.headers.get('sec-fetch-site')
    origin = request.headers.get('origin')
    if site:
        return site in ('same-origin', 'none')
    return not origin or origin == f"http://{request.headers['host']}"


@app.middleware('http')
async def protect(request, call_next):
    if request.url.path.startswith('/api') and not from_this_app(request):
        return error(403, 'forbidden', 'request came from another site')
    response = await call_next(request)
    response.headers.update({
        'Cache-Control': 'no-cache',
        'Cross-Origin-Resource-Policy': 'same-origin',
        'Content-Security-Policy': "frame-ancestors 'self'"})
    return response


# Added last, so it runs first: DNS rebinding arrives with another Host
app.add_middleware(TrustedHostMiddleware,
                   allowed_hosts=['localhost', '127.0.0.1'])


@app.api_route('/api/{path:path}',
               methods=['GET', 'HEAD', 'POST', 'PUT', 'PATCH', 'DELETE'])
async def forward(path, request: Request):
    sent = pick(request.headers, TO_API)
    has_body = {'content-length', 'transfer-encoding'} & sent.keys()
    upstream = client.build_request(
        request.method, f'{API}/{path}', params=request.url.query,
        headers=sent | AUTH, content=request.stream() if has_body else None)
    try:
        reply = await client.send(upstream, stream=True)
    except httpx2.TransportError:
        return error(502, 'api_unreachable', f"can't reach the API at {API}")

    async def body():
        try:
            async for chunk in reply.aiter_raw():
                yield chunk
        finally:
            await reply.aclose()

    return StreamingResponse(body(), reply.status_code,
                             pick(reply.headers, TO_BROWSER))


app.mount('/', StaticFiles(directory=Path(__file__).with_name('static'),
                           html=True))
