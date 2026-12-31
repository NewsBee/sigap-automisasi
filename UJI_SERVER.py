"""Uji server di Windows memakai direktori dan database MySQL acak khusus simulasi."""
from http.cookiejar import CookieJar
from io import BytesIO
import json
import os
from pathlib import Path
import re
import secrets
import subprocess
import sys
from tempfile import TemporaryDirectory
from urllib.error import HTTPError
from urllib.request import build_opener, HTTPCookieProcessor, ProxyHandler, Request
from zipfile import ZipFile


def exercise():
    import app
    from bii.web import purge_uploads
    from uji_http import running
    from cadangkan import backup
    from bii.settings import DATA
    assert DATA.name=='data' and (DATA.parent/'test').is_file()
    setup=DATA/'.setup'
    password=secrets.token_hex(24)
    client=build_opener(ProxyHandler({}), HTTPCookieProcessor(CookieJar()))
    token=''
    def call(path, body=None, status=200, **headers):
        if isinstance(body,dict):body=json.dumps(body).encode()
        request=Request(url+path,body,{'X-BII':token,**headers})
        try:response=client.open(request,timeout=15)
        except HTTPError as error:response=error
        with response:
            assert response.code==status,(path,status,response.code)
            return response.read()
    def login(first):
        nonlocal token
        token=re.search(r"BII_TOKEN='([0-9a-f]+)'",call('/login').decode())[1]
        assert setup.exists()==first
        call('/login',dict(username='simulasi',password=password,name='Admin Simulasi',
                           setup=setup.read_text().strip() if first else ''))
        assert not setup.exists()
        token=re.search(r"BII_TOKEN='([0-9a-f]+)'",call('/dashboard').decode())[1]
        assert len(json.loads(call('/dashboard',{}))['rows'])==1
        assert json.loads(call('/rab/catalog',{}))['entries']
        assert json.loads(call('/rab/new',{}))['groups'][0]['items']

    with running(app,initialize=True) as url:
        assert json.loads(call('/healthz'))['ok']
        call('/healthz',status=403,Host='asing.invalid')
        call('/login',{},403,Origin='https://asing.invalid')
        call('/gabungan/folder',{},401)
        login(True)
        call('/dashboard',{},403,**{'X-BII':'invalid'})
        call('/upload/exe',b'abc',400)
        uploaded=json.loads(call('/upload/pdf',b'%PDF-test'))['id']
        stale=app.TMP/secrets.token_hex(24)
        stale.mkdir()
        purge_uploads(app)
        assert not stale.exists() and (app.TMP/token/uploaded).is_file()
        sample=app.collection_folder()/'Uji #1 50%.pdf'
        sample.write_bytes(b'%PDF-test')
        entries=json.loads(call('/gabungan/folder',{}))['entries']
        link=entries[0]['url']
        assert call(link)==sample.read_bytes()
        call('/berkas/folder',dict(area='hasil',path='../secrets'),404)
        call('/hasil/file/%2e%2e/secrets/sheets.dat',status=404)
        cipher=app.sinkron._vault(b'contoh-rahasia',True)
        assert b'contoh-rahasia' not in cipher and app.sinkron._vault(cipher,False)==b'contoh-rahasia'
        call('/logout',{})
        call(link,status=401)
    with running(app,initialize=True) as url:
        login(False)
        assert call(link)==sample.read_bytes()
        try:backup(app.DB,app.STORAGE,DATA/'bad',dump=BytesIO(b'-- terpotong'))
        except ValueError:pass
        else:raise AssertionError('Dump terpotong diterima')
        original=backup(app.DB,app.STORAGE,DATA/'local')
        with ZipFile(original) as old,old.open('bii.sql') as sql:
            result=backup(app.DB,app.STORAGE,DATA/'server',dump=sql)
        with ZipFile(result) as archive:
            assert archive.read(sample.relative_to(DATA).as_posix())==sample.read_bytes()
            assert b'CREATE TABLE' in archive.read('bii.sql')
            assert not any('secrets' in name for name in archive.namelist())
    print('OK server simulasi, sesi, unggah, folder, unduh, restart, rahasia dan cadangan MySQL.')


if __name__=='__main__':
    from siapkan_server import prepare
    from UJI_MYSQL import test_database
    with TemporaryDirectory() as tmp,test_database() as engine:
        root=Path(tmp)
        prepare(root,True)
        (root/'test').touch()
        (root/'data').mkdir()
        env=dict(os.environ,BII_DATABASE_URL=engine.url.render_as_string(hide_password=False),
                 BII_DATA_DIR=str(root/'data'),BII_PRIVATE_DIR=str(root/'config'),
                 BII_VAULT_KEY_FILE=str(root/'secrets'/'vault'))
        subprocess.run([sys.executable,'-c','from UJI_SERVER import exercise;exercise()'],
                       cwd=Path(__file__).resolve().parent,env=env,check=True)
