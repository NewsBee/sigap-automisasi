"""Uji HTTP lokal dengan database MySQL sementara, tanpa akun dan berkas kerja."""
from http.cookiejar import CookieJar
import json
from pathlib import Path
import re
import secrets
from tempfile import TemporaryDirectory
from threading import Thread
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import build_opener, HTTPCookieProcessor, ProxyHandler

import app
from bii import validation
from UJI_MYSQL import test_database, rejected


def exercise(url):
    class Browser:
        def __init__(self,username,password,**extra):
            self.client=build_opener(ProxyHandler({}),HTTPCookieProcessor(CookieJar()))
            self.token=app.TOKEN
            self.post('/dashboard',401)
            self.post('/login',username=username,password=password,**extra)
            page=self.client.open(url+'/dashboard').read().decode()
            self.token=re.search(r"BII_TOKEN='([0-9a-f]+)'",page)[1]

        def post(self,path,status=200,**data):
            from urllib.request import Request
            request=Request(url+path,json.dumps(data).encode(),{'X-BII':self.token})
            try:response=self.client.open(request,timeout=15)
            except HTTPError as error:response=error
            with response:
                assert response.code==status,(path,status,response.code)
                return json.load(response)

    password=secrets.token_hex(16)
    root=Browser('pengelola',password,name='Admin Uji',setup=app.AUTH.setup)
    assert not app.AUTH.setup
    rows=root.post('/dashboard')['rows']
    assert len(rows)==2
    sid,other=[row['id'] for row in rows]
    def create(role,cv='BII',**extra):
        info=dict(username=role,name=role,password=password,role=role,cvs=[cv],enabled=True,**extra)
        uid=root.post('/akun/simpan',**info)['id']
        return Browser(role,password),dict(info,id=uid)
    designer,_=create('designer',assigned=[sid])
    assert [row['id'] for row in designer.post('/dashboard')['rows']]==[sid]
    designer.post('/pekerjaan/detail',403,project=other)
    designer.post('/pekerjaan/buka',403,project=sid,part='rab')
    designer.post('/upload/xlsx',403)
    designer.post('/akun/list',403)
    viewer,_=create('viewer')
    viewer.post('/pekerjaan/detail',project=sid)
    viewer.post('/pekerjaan/setujui',403,project=sid)
    viewer.post('/rab/save',403)
    viewer.post('/spk/import',403,cv='BII')
    admin,info=create('admin','AA')
    assert not admin.post('/dashboard')['rows']
    admin.post('/pekerjaan/detail',403,project=sid)
    admin.post('/rab/save',403,draft=dict(cv='BII'))
    admin.post('/rab/master',403)
    admin.post('/akun/list',403)
    preview=admin.post('/spk/preview',cv='AA',manual=dict(spk='123',tgl='2026-12-30',nama='Tes',lokasi='Jl. Uji'))
    admin.post('/spk/import',cv='AA',token=preview['token'])
    aa=admin.post('/dashboard')['rows'][0]['id']
    detail=admin.post('/pekerjaan/detail',project=aa)
    with patch.object(app,'save_package',return_value={}) as save,patch.object(app,'archive',return_value={}):
        admin.post('/paket/ready',project=aa,stamp=detail['stamp'],file='dummy.pdf')
        assert save.call_args.args[0]['cv']=='AA'
    viewer.post('/pekerjaan/detail',403,project=aa)
    root.post('/akun/simpan',**dict(info,enabled=False,password=''))
    admin.post('/dashboard',401)
    viewer.token=root.token
    viewer.post('/dashboard',403)
    root.post('/logout')
    root.post('/dashboard',401)
    print('OK login, isolasi CV dan sesi, penugasan, akses baca, pencabutan akun dan dashboard.')


def corrections():
    items=[dict(uraian='Pemotongan Pipa Ø50 MM',volume='2',harga='100',jumlah='200')]
    current=dict(raw_rows=items)
    report=validation.preflight(None,None,current,'Perbaikan Pipa Bocor PVC Ø 75 MM')
    assert any('diameter' in w for w in report['warnings'])
    preview=validation.confirm(report,{})
    assert validation.confirm(report,dict(confirmation=preview['signature'],reason='Sudah diperiksa')) is None
    assert validation.compare_address('Jl. Uji No. A1','Dokumentasi No. 1A','Foto')
    assert not validation.compare_address('Jl. Uji No. A1','Dokumentasi No. A1','Foto')
    items[0]['jumlah']='100'
    report=validation.preflight(None,None,current,'Flushing','Perbaikan Pipa Bocor')
    assert report['errors'] and report['warnings']
    rejected(lambda:validation.confirm(report,dict(reason='Konfirmasi')))
    print('OK diameter, jenis pekerjaan, alamat dan penolakan salah hitung.')


if __name__=='__main__':
    corrections()
    with TemporaryDirectory() as tmp,test_database() as engine:
        root=Path(tmp)
        seed=root/'awal.csv'
        seed.write_text('Nomor SPK;Tanggal SPK;Pekerjaan;Lokasi\n123;30-12-2026;Tes;Alamat\n234;30-12-2026;Tes;Alamat\n',encoding='utf8')
        with patch.multiple(app,ROOT=root/'hasil',JOIN_ROOT=root/'gabung',STORAGE=root/'arsip',SPK_BII=seed,
                            DB=None,STORE=None,AUTH=None),patch.multiple(app.master_harga,DATABASE=None,FILE=root/'harga.json'):
            app.start_database(engine)
            with app.ThreadingHTTPServer(('127.0.0.1',0),app.Handler) as server:
                thread=Thread(target=server.serve_forever)
                thread.start()
                try:exercise('http://127.0.0.1:'+str(server.server_port))
                finally:
                    server.shutdown()
                    thread.join()
