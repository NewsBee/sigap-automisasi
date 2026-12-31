"""FastAPI untuk desktop Windows dan satu proses server per direktori data."""
import asyncio
import json
import logging
import os
import re
import secrets
import shutil
import socket
import threading
from tempfile import TemporaryDirectory
import webbrowser
from contextlib import asynccontextmanager
from html import escape
from pathlib import Path
from urllib.parse import unquote, urlsplit

import uvicorn
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse, Response
from starlette.concurrency import run_in_threadpool

from . import access, files

PAGES = {'/':'index', '/login':'login', '/dashboard':'dashboard', '/akun':'akun',
         '/persiapan':'persiapan', '/riwayat':'riwayat', '/spk':'spk', '/pekerjaan':'pekerjaan'}
ASSETS = {f'/{name}.js' for name in ('ui','login','akun','persiapan','dashboard','riwayat','spk','pekerjaan')} | {'/ui.css'}
ACTIONS = {
    'sesi': ('login','logout','akun/list','akun/simpan','akun/sandi'),
    'monitoring': ('dashboard','riwayat','spk/bii','spk/list','spk/import','spk/preview'),
    'pekerjaan': tuple('pekerjaan/'+s for s in ('list','detail','buka','cad','desain','ambil','gabung','validasi','setujui','input')),
    'dokumen': ('read','review','make','revisi/buka','paket/preview','paket/save','paket/draft','paket/ready'),
    'harga': tuple('rab/'+s for s in ('template','catalog','master','new','measure','calculate','save','draft')),
    'register': ('status','check','save','script'),
    'folder': tuple(route[1:] for route in sorted(files.FOLDERS)),
}
EXTENSIONS = {'pdf','jpg','jpeg','png','dwg','dxf','xlsx','xlsm'}
log = logging.getLogger('bii.web')


def validate_origin(value):
    parsed = urlsplit(value)
    if (parsed.scheme not in ('http','https') or not parsed.hostname or parsed.username
            or not re.fullmatch(r'[a-zA-Z0-9.-]+(:\d+)?', parsed.netloc)
            or value != f'{parsed.scheme}://{parsed.netloc}'):
        raise ValueError('BII_ORIGIN harus berupa alamat lengkap tanpa jalur atau garis miring akhir.')
    if parsed.scheme == 'http' and parsed.hostname not in ('127.0.0.1','localhost'):
        raise ValueError('Gunakan HTTPS untuk domain server.')
    return parsed


def page(core, name, token, user=None, desktop=False, workbooks=None):
    html = (core.BASE / (name+'.html')).read_text(encoding='utf-8').replace('__TOKEN__', token)
    config = dict(user=user, setup=bool(core.AUTH and core.AUTH.setup), desktop=desktop)
    if name in ('index','persiapan'):
        config['workbooks'] = dict(workbooks or {})
    if name == 'index':
        sync = core.sinkron
        url = f'https://docs.google.com/spreadsheets/d/{sync.BOOK}/edit#gid={sync.GID}' if sync.BOOK else '#setup'
        html = html.replace('__REGISTER_URL__',url).replace('__JOIN_ROOT__',escape(str(core.JOIN_ROOT)) if desktop else 'Gabungan')
        config['directors'] = {cv:core.perusahaan(cv)['direktur'] for cv in ('BII','AA')}
    js = json.dumps(config,ensure_ascii=True).replace('<','\\u003c')
    return HTMLResponse(html.replace('<body','<script>window.BII_CONFIG='+js+'</script><body',1))


def session_for(core, request):
    if core.AUTH:
        return core.AUTH.resolve(request.headers.get('cookie'), touch=request.headers.get('x-bii-poll')!='1')


def require_session(core, request):
    session = session_for(core, request)
    if not session:
        raise HTTPException(401, 'Sesi berakhir. Silakan masuk kembali.')
    return session


async def chunks(request, limit):
    size = request.headers.get('content-length')
    if size is not None and (not size.isdigit() or int(size)>limit):
        raise HTTPException(413, 'Ukuran data melebihi batas.')
    total = 0
    async for block in request.stream():
        total += len(block)
        if total > limit:
            raise HTTPException(413, 'Ukuran data melebihi batas.')
        if block:
            yield block


def run_action(core, route, session, data, desktop):
    user = session['user']
    access.authorize(core.DB, user, route, data)
    account = access.current.set(user)
    space = access.namespace.set(session['token'])
    try:
        if route in files.FOLDERS:
            return files.folder(core,user,route,data,desktop)
        result = core.execute(route,data,user)
        if isinstance(result,bytes):
            return Response(result,media_type='application/pdf')
        if not desktop and isinstance(result,dict):
            if route == '/riwayat':
                for record in result['records']:
                    record['path'] = record['folder']
            if 'folder_path' in result:
                result['folder_path'] = result.get('folder','Riwayat berkas')
            if 'collection_file' in result:
                result['collection_file'] = Path(result['collection_file']).name
        return result
    finally:
        access.namespace.reset(space)
        access.current.reset(account)


def purge_uploads(core):
    folders=[p for p in core.TMP.iterdir() if re.fullmatch('[a-f0-9]{48}',p.name)]
    active=core.AUTH.active_tokens()
    for folder in folders:
        if folder.name not in active:
            shutil.rmtree(folder,ignore_errors=True)


async def collect_uploads(core):
    while True:
        await asyncio.sleep(300)
        await run_in_threadpool(purge_uploads,core)


def create_api(core, origin, *, local=False, initialize=True):
    address = validate_origin(origin)
    secure = address.scheme == 'https'
    desktop_mode = local and os.name == 'nt'

    @asynccontextmanager
    async def lifespan(api):
        if initialize:
            if not local and (not all(os.getenv(k) for k in ('BII_PRIVATE_DIR','BII_DATA_DIR','BII_VAULT_KEY_FILE'))
                              or not (os.getenv('BII_DATABASE_URL') or os.getenv('BII_DB_PASSWORD_FILE'))):
                raise RuntimeError('Konfigurasi server belum lengkap. Ikuti SERVER.md atau jalankan JALANKAN.bat untuk desktop.')
            core.start_database()
            if not local:
                # Akses hanya melalui shell operator. Kode tidak ditulis ke log.
                from .settings import DATA
                # Pakai disk untuk unggahan besar. Hanya satu proses per volume.
                staging=DATA/'.sementara'
                staging.mkdir(exist_ok=True,mode=0o700)
                for old in staging.glob('unggah-*'):
                    if old.is_dir() and not old.is_symlink():
                        shutil.rmtree(old)
                core.WORK.cleanup()
                core.WORK=TemporaryDirectory(prefix='unggah-',dir=staging)
                core.TMP=Path(core.WORK.name)
                setup = DATA / '.setup'
                setup.unlink(missing_ok=True)
                if core.AUTH.setup:
                    with os.fdopen(os.open(setup, os.O_WRONLY|os.O_CREAT|os.O_EXCL, 0o600),'w') as f:
                        f.write(core.AUTH.setup+'\n')
        collector=asyncio.create_task(collect_uploads(core))
        try:
            yield
        finally:
            collector.cancel()
            await asyncio.gather(collector,return_exceptions=True)
            if initialize:
                core.DB.dispose()
                core.WORK.cleanup()

    api = FastAPI(title='BII Dokumen',docs_url=None,redoc_url=None,openapi_url=None,
                  lifespan=lifespan,redirect_slashes=False)

    @api.middleware('http')
    async def boundary(request: Request, call_next):
        if request.headers.get('host') != address.netloc or (
            request.method=='POST' and request.headers.get('origin') not in (None, origin)
        ):
            return JSONResponse({'error':'Alamat aplikasi tidak sesuai.'},403)
        response = await call_next(request)
        response.headers.update({'Cache-Control':'no-store','X-Content-Type-Options':'nosniff',
            'Referrer-Policy':'no-referrer','X-Frame-Options':'SAMEORIGIN'
            if response.headers.get('content-type')=='application/pdf' else 'DENY'})
        return response

    @api.exception_handler(HTTPException)
    async def http_error(request, exc):
        return JSONResponse({'error':exc.detail},exc.status_code)

    @api.exception_handler(PermissionError)
    async def forbidden(request, exc):
        return JSONResponse({'error':'Akses ditolak untuk akun ini.'},403)

    @api.exception_handler(ValueError)
    @api.exception_handler(ConnectionError)
    async def invalid(request, exc):
        return JSONResponse({'error':str(exc) or 'Periksa berkas dan data.'},400)

    @api.exception_handler(Exception)
    async def failed(request, exc):
        log.error('Operasi gagal (%s)', type(exc).__name__)
        return JSONResponse({'error':'Proses gagal. Periksa berkas dan koneksi.'},500)

    @api.get('/healthz')
    def health():
        with core.DB.connect() as con:
            con.exec_driver_sql('SELECT 1')
        return {'ok':True}

    def asset(request: Request):
        name = request.scope['path'][1:]
        return Response((core.BASE/name).read_bytes(),media_type='text/css' if name.endswith('.css') else 'text/javascript')

    def screen(request: Request):
        session = session_for(core, request)
        if not session:
            return page(core,'login',core.TOKEN,desktop=desktop_mode)
        user = session['user']
        name = PAGES[request.scope['path']]
        if (name=='login' or user['role'] in ('viewer','designer') and name in ('index','persiapan')
                or user['role']=='designer' and name in ('spk','riwayat')):
            name='dashboard'
        return page(core,name,session['token'],user,desktop_mode,session.get('workbooks'))

    for route in sorted(ASSETS):
        api.add_api_route(route,asset,methods=['GET'],include_in_schema=False)
    for route in PAGES:
        api.add_api_route(route,screen,methods=['GET'],include_in_schema=False)

    @api.get('/dokumen/file/{sid:int}/{did:int}/{name:path}')
    def document(request: Request, sid: int, did: int, name: str):
        return files.document(core,require_session(core,request)['user'],sid,did)

    @api.get('/{area}/file/{relative:path}')
    def output(request: Request, area: str, relative: str):
        return files.output(core,require_session(core,request)['user'],area,relative)

    async def authorize_request(request):
        login = request.scope['path']=='/login'
        session = await run_in_threadpool(session_for, core, request)
        if not session and not login:
            raise HTTPException(401,'Sesi berakhir. Silakan masuk kembali.')
        if request.headers.get('x-bii') != (core.TOKEN if login else session['token']):
            raise HTTPException(403,'Sesi berubah. Muat ulang halaman.')
        return session

    @api.post('/upload/{ext}')
    async def upload(request: Request, ext: str):
        session = await authorize_request(request)
        if ext not in EXTENSIONS:
            raise HTTPException(400,'Format berkas tidak didukung.')
        access.authorize(core.DB, session['user'], '/upload/'+ext, {})
        name = secrets.token_hex(16)+'.'+ext
        space = access.namespace.set(session['token'])
        try:
            path = core.cad_source(name) if ext in ('dwg','dxf') else core.source(name)
            try:
                with path.open('xb') as f:
                    async for block in chunks(request,150*1024**2):
                        await run_in_threadpool(f.write,block)
                tabs = await run_in_threadpool(core.baca_excel,path) if ext in ('xlsx','xlsm') else []
                cv = request.headers.get('x-bii-cv')
                if tabs and cv in session['user']['cvs'] and 'workbooks' in session:
                    filename = unquote(request.headers.get('x-bii-workbook',''))[:240]
                    session['workbooks'][cv] = dict(id=name,tabs=tabs,name=filename or 'RAB.'+ext)
                return dict(id=name,tabs=tabs)
            except BaseException:
                path.unlink(missing_ok=True)
                raise
        finally:
            access.namespace.reset(space)

    async def action(request: Request):
        route = request.scope['path']
        session = await authorize_request(request)
        payload = bytearray()
        async for block in chunks(request,8192 if route=='/login' else 16*1024**2):
            payload.extend(block)
        try:
            data = json.loads(payload)
        except (UnicodeError,ValueError):
            raise HTTPException(400,'Data JSON tidak valid.') from None
        if not isinstance(data,dict):
            raise HTTPException(400,'Format data tidak sesuai.')
        if route in ('/login','/logout'):
            response = JSONResponse({'ok':True})
            cookie = dict(httponly=True,secure=secure,samesite='strict',path='/')
            if route=='/login':
                key = await run_in_threadpool(core.AUTH.login,data)
                response.set_cookie(core.AUTH.cookie,key,**cookie)
                if initialize and not local:
                    from .settings import DATA
                    (DATA/'.setup').unlink(missing_ok=True)
            else:
                response.delete_cookie(core.AUTH.cookie,**cookie)
            if session:
                core.AUTH.logout(session)
                await run_in_threadpool(shutil.rmtree,core.TMP/session['token'],True)
            return response
        return await run_in_threadpool(run_action,core,route,session,data,desktop_mode)

    for group, routes in ACTIONS.items():
        for name in routes:
            api.add_api_route('/'+name,action,name=name.replace('/','_'),methods=['POST'],tags=[group])
    return api


def listener():
    sock = socket.socket()
    sock.bind(('127.0.0.1',0))
    return sock, 'http://127.0.0.1:'+str(sock.getsockname()[1])


def server_for(api):
    return uvicorn.Server(uvicorn.Config(api,access_log=False,proxy_headers=False,ws='none',log_level='warning'))


def desktop(core,open_browser=True):
    print('Menyiapkan MySQL BII…',flush=True)
    core.start_database()
    sock, origin = listener()
    url = origin+'/dashboard'
    print('Buka '+url+'  |  Tutup jendela terminal setelah selesai.',flush=True)
    if core.AUTH.setup:
        print('Kode penyiapan Super Admin (jangan dibagikan) '+core.AUTH.setup,flush=True)
        url += '#setup='+core.AUTH.setup
    if open_browser:
        threading.Timer(.8,webbrowser.open,args=[url]).start()
    try:
        with sock:
            server_for(create_api(core,origin,local=True,initialize=False)).run(sockets=[sock])
    except KeyboardInterrupt:
        pass
    finally:
        core.DB.dispose()
        core.WORK.cleanup()
