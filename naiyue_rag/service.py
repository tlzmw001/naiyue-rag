"""Authenticated loopback HTTP adapter; RAG work stays in the existing runtime."""
from contextlib import asynccontextmanager
import asyncio
import hmac
import logging
from urllib.parse import urlsplit
import uuid
from fastapi import FastAPI,Request
from starlette.concurrency import run_in_threadpool
from starlette.responses import JSONResponse
from .serving import RetrievalService
from .service_protocol import PROTOCOL_VERSION,configuration_identity,parse_request,error_response

LOGGER=logging.getLogger(__name__)


class LocalBoundary:
    def __init__(self,app,settings):self.app=app;self.settings=settings

    async def __call__(self,scope,receive,send):
        if scope['type']!='http':return await self.app(scope,receive,send)
        headers={}
        for key,value in scope['headers']:headers.setdefault(key.lower(),[]).append(value)
        async def reject(status,code):
            LOGGER.warning('service_request_rejected code=%s',code)
            await JSONResponse({'error':{'code':code}},status_code=status)(scope,receive,send)
        auth=headers.get(b'authorization',[])
        expected=('Bearer '+self.settings.service.access_token).encode('ascii')
        if len(auth)!=1 or not hmac.compare_digest(auth[0],expected):return await reject(401,'service_unauthorized')
        try:
            hosts=headers.get(b'host',[])
            host=urlsplit('http://'+hosts[0].decode('ascii')) if len(hosts)==1 else None
            local=host is not None and host.hostname in ('127.0.0.1','localhost') and not host.username and not host.password \
                and not host.path and not host.query and not host.fragment
        except Exception:local=False
        if not local or b'origin' in headers:return await reject(403,'service_local_access_required')
        parts=[];size=0
        try:
            async with asyncio.timeout(self.settings.service.request_timeout_seconds):
                while True:
                    message=await receive()
                    if message['type']=='http.disconnect':return
                    chunk=message.get('body',b'');size+=len(chunk)
                    if size>self.settings.service.max_request_bytes:return await reject(413,'service_request_limit')
                    parts.append(chunk)
                    if not message.get('more_body',False):break
        except TimeoutError:
            return await reject(408,'service_request_timeout')
        delivered=False
        async def buffered():
            nonlocal delivered
            if not delivered:
                delivered=True;return {'type':'http.request','body':b''.join(parts),'more_body':False}
            return await receive()
        started=False
        async def tracked(message):
            nonlocal started
            if message['type']=='http.response.start':started=True
            await send(message)
        try:await self.app(scope,buffered,tracked)
        except Exception as error:
            status,result=error_response(error)
            LOGGER.error('service_request_failed code=%s',result['error']['code'])
            retry = result['error'].get('retry_after_seconds')
            headers = {'Retry-After': str(retry)} if retry is not None else None
            if not started:await JSONResponse(result,status_code=status,headers=headers)(scope,buffered,send)


def create_service(settings,*,runtime_factory=RetrievalService,instance_id=None,start_git_sync=True,start_warmup=False):
    instance_id=instance_id or uuid.uuid4().hex
    @asynccontextmanager
    async def lifespan(app):
        with runtime_factory(settings) as runtime:
            app.state.runtime=runtime
            app.state.identity=configuration_identity(settings,runtime.registry)
            if start_warmup:
                runtime.start_warmup("http")
            if start_git_sync and settings.git_sync is not None:
                async with runtime.open_git_sync():
                    yield
            else:
                yield
    app=FastAPI(lifespan=lifespan,docs_url=None,redoc_url=None,openapi_url=None)
    app.add_middleware(LocalBoundary,settings=settings)

    @app.get('/v1/health')
    async def health():
        return dict(protocol=PROTOCOL_VERSION,instance_id=instance_id,config_identity=app.state.identity)

    @app.get('/v1/status')
    async def status(request: Request):
        runtime = app.state.runtime
        result = runtime.status()
        if request.query_params.get("include") == "warmup" and hasattr(runtime, "warmup_status"):
            result = result | {"warmup": runtime.warmup_status()}
        return result

    async def wait_query(request,handle):
        async def disconnected():
            while True:
                message=await request.receive()
                if message['type']=='http.disconnect':return
        result=asyncio.create_task(handle.async_result())
        watcher=asyncio.create_task(disconnected())
        try:
            done,_=await asyncio.wait((result,watcher),return_when=asyncio.FIRST_COMPLETED)
            if watcher in done:
                watcher.result();handle.cancel()
                LOGGER.info('service_query_disconnected request_id=%s',handle.request_id)
                return JSONResponse({'error':{'code':'retrieval_cancelled'}},status_code=409)
            return result.result()
        except BaseException:
            handle.cancel()
            raise
        finally:
            for task in (result,watcher):
                if not task.done():task.cancel()
            await asyncio.gather(result,watcher,return_exceptions=True)

    async def execute(request,operation):
        if request.headers.get('content-type','').split(';')[0].strip().lower()!='application/json':
            return JSONResponse({'error':{'code':'service_json_required'}},status_code=415)
        data=parse_request(await request.body(),operation)
        if operation=='query' and hasattr(request.app.state.runtime,'submit'):
            runtime = request.app.state.runtime
            handle = await runtime._submit_online(**data) if start_warmup else runtime.submit(**data)
            return await wait_query(request, handle)
        return await run_in_threadpool(getattr(request.app.state.runtime,operation),**data)

    @app.post('/v1/documents')
    async def documents(request:Request):return await execute(request,'documents')

    @app.post('/v1/ingest')
    async def ingest(request:Request):return await execute(request,'ingest')

    @app.post('/v1/query')
    async def query(request:Request):return await execute(request,'query')

    @app.post('/v1/document')
    async def document(request:Request):return await execute(request,'document')

    @app.post('/v1/remove')
    async def remove(request:Request):return await execute(request,'remove')
    return app


def run_service(settings,*,parent_watch=False,instance_id=None):
    import re
    import signal
    import sys
    import threading
    import uvicorn
    from .local_client import LocalServiceError
    if instance_id is not None and (not parent_watch or re.fullmatch('[0-9a-f]{32}',instance_id) is None):
        raise LocalServiceError('service_invalid_request')
    config=uvicorn.Config(create_service(settings,instance_id=instance_id,start_git_sync=not parent_watch,
                                    start_warmup=not parent_watch),
        host=settings.service.host,port=settings.service.port,
        loop='asyncio',http='h11',workers=1,reload=False,proxy_headers=False,
        access_log=False,log_level='warning',timeout_graceful_shutdown=settings.service.shutdown_timeout_seconds)
    server=uvicorn.Server(config)
    if parent_watch:
        def watch():
            try:sys.stdin.buffer.read()
            except Exception:LOGGER.error('service_parent_failed code=service_parent_pipe_failed')
            finally:server.should_exit=True
        threading.Thread(target=watch,daemon=True,name='nyr-parent-watch').start()
    previous=None
    handles_break=hasattr(signal,'SIGBREAK') and threading.current_thread() is threading.main_thread()
    if handles_break:
        def stop(signum,frame):server.should_exit=True
        previous=signal.signal(signal.SIGBREAK,stop)
    try:server.run()
    finally:
        if handles_break:signal.signal(signal.SIGBREAK,previous)
