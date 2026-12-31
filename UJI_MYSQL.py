"""Uji integrasi pada database acak khusus uji di instans MySQL privat BII."""
from contextlib import contextmanager
import json
import os
from pathlib import Path
import secrets
from tempfile import TemporaryDirectory
from unittest.mock import patch
from PIL import Image
from sqlalchemy import create_engine
from reportlab.pdfgen.canvas import Canvas
import app
from bii.mysql_local import local_engine
from bii.storage import digest
from sinkron import _vault
from UJI_PERSIAPAN import fixture


@contextmanager
def test_database():
    base=Path(os.environ['LOCALAPPDATA'])/'BII-Dokumen'/'mysql-bii'
    local=local_engine()
    pw=json.loads(_vault((base/'koneksi.dat').read_bytes(),False))['root']
    name='bii_uji_'+secrets.token_hex(10)
    admin=create_engine(local.url.set(username='root',password=pw),hide_parameters=True)
    engine=create_engine(admin.url.set(database=name),hide_parameters=True)
    with admin.connect() as con:
        assert Path(con.exec_driver_sql('SELECT @@datadir').scalar_one()).resolve()==(base/'data').resolve()
        con.exec_driver_sql('CREATE DATABASE '+name+' CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_as_cs')
        try:yield engine
        finally:
            engine.dispose()
            con.exec_driver_sql('DROP DATABASE '+name)
    admin.dispose()
    local.dispose()


def rejected(fn):
    try:fn()
    except ValueError:return
    raise AssertionError('Data bermasalah diterima')


def exercise(engine,root):
    app.start_database(engine)
    def sql(query):
        with engine.connect() as con:return con.exec_driver_sql(query).scalar_one()
    def preview(**d):return app.manage_spk('/spk/preview',dict(cv='AA',**d))
    def commit(p):return app.manage_spk('/spk/import',dict(cv='AA',token=p['token']))
    header='Nomor SPK;Tanggal SPK;Pekerjaan;Lokasi;ID\n'
    first='123;30-12-2026;Galian;Jl. Uji;456\n'
    second='234;30-12-2026;Galian;Jl. Lain;789\n'
    rejected(lambda:preview(content=header,complete=True))
    rejected(lambda:preview(content=header+first+first.replace('Uji','Belum')))
    pending=preview(content=header+first+second+first)
    assert pending['counts']['duplikat']==1
    assert sql("SELECT COUNT(*) FROM spk WHERE cv='AA'")==0
    outdated=preview(content=header+second,complete=True)
    assert commit(pending)['counts']['baru']==2
    rejected(lambda:commit(pending))
    rejected(lambda:commit(outdated))
    rejected(lambda:preview(content=header+first.replace('456','789')))
    assert not preview(content=(header+first+second).replace(';','\t'))['changes']
    assert commit(preview(content=header+second,complete=True))['counts']['arsip']==1
    identity=dict(spk='123',tgl='2026-12-30',nama='Galian',lokasi='Jl. Uji')
    assert commit(preview(manual=identity))['counts']['ubah']==1
    assert sql("SELECT external_id FROM spk WHERE cv='AA' AND number='123'")=='456'
    assert sql("SELECT COUNT(*) FROM spk WHERE cv='BII' AND listed=1")==2
    master=app.master_harga
    book=master.catalog()
    action=dict(id=book['entries'][0]['id'],price='1267.45',version=book['version'])
    assert master.save(action)['entries'][0]['price']=='1267.45'
    rejected(lambda:master.save(action))
    assert sql('SELECT COUNT(*) FROM price_versions')==len(book['entries'])+1
    identity.update(cv='AA')
    fixture(root/'RAB.xlsx')
    draft=app.persiapan.template(root/'RAB.xlsx','Template Uji')
    draft.update(identity)
    data=dict(draft=draft)
    for i in (1,2):
        draft['groups'][0]['items'][0]['volume']=str(i)
        saved=app.archive(app.save_rab(data),data)
        assert not saved.get('notice'),saved
        assert sql('SELECT active_rab FROM projects WHERE active_rab IS NOT NULL')==i
    app.archive(app.save_rab(data,True),data)
    assert sql('SELECT active_rab FROM projects WHERE active_rab IS NOT NULL')==2
    entries=[]
    for i,category in enumerate(('desain','dokumentasi','bon')):
        path=app.TMP/(f'{i:032x}'+('.pdf' if not i else '.jpg'))
        if not i:
            c=Canvas(str(path));c.drawString(50,200,'Uji');c.save()
        else:Image.new('RGB',(320,240),(30,60,90)).save(path)
        entries.append(dict(category=category,file=path.name,name=category+path.suffix,rotation=0,caption='Uji'))
    pack=dict(identity,entries=entries)
    result=app.archive(app.save_package(pack),pack)
    assert not result.get('notice'),result
    assert sql('SELECT COUNT(*) FROM documents')==12
    assert sql('SELECT COUNT(*) FROM batches WHERE project_id IS NULL')==0
    assert len(list(app.STORAGE.rglob('sumber-*')))==3
    def export(doc):
        pdf=doc.with_suffix('.pdf')
        c=Canvas(str(pdf));c.drawString(50,200,'CV. ABHINAYA ABADI');c.save()
        return pdf
    req=dict(identity,mode='excel',action='create',cara='ulang',file=saved['file'],tab='RAB',
             amount=saved['amount'],job=result['job'],nomor='123/AA-SP/12/2026',undangan='2026-12-29')
    with patch.object(app,'ekspor',export),patch.object(app.sinkron,'request',side_effect=AssertionError):
        combined=app.archive(app.make(req),req)
    assert Path(combined['collection_file']).exists()
    assert sql('SELECT COUNT(*) FROM batches WHERE project_id IS NULL')==0,combined
    assert sql('SELECT COUNT(*) FROM documents')==18,combined
    assert sql('SELECT active_rab FROM projects WHERE active_rab IS NOT NULL')==4
    app.start_database(engine)
    assert not app.STORE.warnings,app.STORE.warnings
    assert sql('SELECT COUNT(*) FROM documents')==18
    assert len(app.STORE.history()['records'])==5
    test_project_flow(engine,identity,entries)
    def check_sync():
        active={(cv,r['internal_id']) for cv in ('AA','BII')
                for r in app.manage_spk('/spk/list',dict(cv=cv))['rows']}
        work=app.project_request('/pekerjaan/list',{})['rows']
        dashboard=app.dashboard(dict(role='super',id=0,cvs=['BII','AA']))
        for rows in (work,dashboard['rows']):
            assert {(r['cv'],r['id']) for r in rows}==active
        return {(r['cv'],r['spk']):r for r in work}
    original=check_sync()[('AA','123')]
    sid=original['id']
    count=sql('SELECT COUNT(*) FROM documents')
    assert original['total']>0
    commit(preview(content=header+second,complete=True))
    active=check_sync()
    assert ('AA','123') not in active and ('BII','123') in active
    assert app.project_request('/pekerjaan/detail',dict(project=sid))==dict(archived=True)
    assert sql('SELECT COUNT(*) FROM documents')==count
    commit(preview(content=header+first))
    active=check_sync()
    assert active[('AA','123')]==original and ('AA','234') in active
    assert len(app.project_request('/pekerjaan/detail',dict(project=sid))['batches'])==original['total']
    print('OK sinkronisasi SPK, Pekerjaan dan Dashboard, arsip per CV dan pemulihan progres.')
    commit(preview(manual=dict(identity,lokasi='Jl. Baru')))
    assert sql('SELECT COUNT(*) FROM projects WHERE active_rab IS NOT NULL')==0
    assert all(r['reason'] for r in app.STORE.history()['records'])
    history=app.STORE.history()['records']
    issues=app.dashboard(dict(role='super',id=0,cvs=['BII','AA']))['issues']
    assert issues and all(sum(r.get('batch')==i['batch'] for r in history)==1 for i in issues)
    assert master.catalog()['entries'][0]['price']=='1267.45'
    with engine.connect() as con:
        for rel,sha in con.exec_driver_sql('SELECT path,sha256 FROM documents'):
            assert digest(app.STORAGE/rel)==sha
    print('OK MySQL, isolasi CV, impor ulang, versi, konflik, draf, RAB, paket dan hash arsip.')


def test_project_flow(engine,identity,entries):
    request=app.project_request
    rows=request('/pekerjaan/list',{})['rows']
    sid=next(r['id'] for r in rows if r['spk']=='123' and r['cv']=='AA')
    other=next(r['id'] for r in rows if r['spk']=='123' and r['cv']=='BII')
    def details():return request('/pekerjaan/detail',dict(project=sid))
    def submit(route,**kwargs):
        return request(route,dict(project=sid,stamp=details()['stamp'],**kwargs))
    def open_part(part,**kwargs):
        return request('/pekerjaan/buka',dict(project=sid,part=part,**kwargs))
    initial=details()
    assert initial['step']=='siap' and not initial['recorded']
    first=initial['merged']
    key=app.AUTH.login(dict(setup=app.AUTH.setup,username='uji.super',name='Uji',password=secrets.token_urlsafe(20)))
    app.access.current.set(app.AUTH.resolve(app.AUTH.cookie+'='+key)['user'])
    stale=dict(project=sid,stamp=initial['stamp'],file=entries[0]['file'])
    restored=open_part('paket')['entries']
    assert [e['caption'] for e in restored]==['Uji']*3
    for src,item in zip(entries,restored):
        assert digest(app.source(src['file']))==digest(app.source(item['file']))
        rejected(lambda:app.projects.document(app.STORE,other,item['document']))
    old=next(b for b in initial['batches'] if any(d['kind']=='draft' for d in b['docs']))
    rejected(lambda:request('/pekerjaan/buka',dict(project=other,part='rab',version=old['id'])))
    rejected(lambda:submit('/paket/ready',file=entries[0]['file'],cv='BII'))
    rejected(lambda:submit('/pekerjaan/input',recorded=True,batch=first))
    report=submit('/pekerjaan/validasi')
    assert not report['errors'],report
    rejected(lambda:submit('/pekerjaan/setujui',approved=True,batch=first,checked=True))
    submit('/pekerjaan/setujui',approved=True,batch=first,checked=True,reason='Pemeriksaan uji')
    assert details()['step']=='siap'
    submit('/pekerjaan/input',recorded=True,batch=first)
    assert details()['step']=='selesai'
    rejected(lambda:request('/paket/ready',stale))
    rejected(lambda:submit('/pekerjaan/input',recorded=True,batch=first))
    submit('/pekerjaan/ambil',batch=first)
    assert details()['step']=='gabung' and not details()['recorded']
    job=open_part('surat')['job']
    assert len(app.PdfReader(app.source(job)).pages)==3
    submit('/pekerjaan/gabung')
    assert not details()['approved'] and details()['followup']
    assert details()['step']=='siap' and details()['merged']!=first
    latest=details()['merged']
    rejected(lambda:submit('/pekerjaan/input',recorded=True,batch=latest))
    with patch.object(app.validation,'review',return_value={'errors':['Nominal berbeda']}):
        rejected(lambda:submit('/pekerjaan/input',recorded=True,batch=latest,checked=True))
    submit('/pekerjaan/input',recorded=True,batch=latest,checked=True)
    assert details()['recorded'] and not details()['approved']
    submit('/pekerjaan/input',recorded=False,batch=latest)
    rejected(lambda:submit('/pekerjaan/input',recorded=True,batch=first))
    rejected(lambda:submit('/pekerjaan/gabung'))
    submit('/paket/draft',entries=restored)
    assert details()['unfinished'] and not details()['job']
    submit('/paket/save',entries=restored)
    draft=open_part('rab',version=old['id'])['draft']
    draft['groups'][0]['items'][0]['volume']='10'
    submit('/rab/draft',draft=draft)
    assert details()['pending'] and details()['step']=='rab'
    rejected(lambda:open_part('surat'))
    assert open_part('rab')['draft']['groups'][0]['items'][0]['volume']=='10'
    assert open_part('rab',version=old['id'])['draft']['groups'][0]['items'][0]['volume']=='2'
    preview=submit('/rab/save',draft=draft)
    assert preview['needsReview'] and preview['changes']
    submit('/rab/save',draft=draft,reason='Revisi pengujian',confirmation=preview['signature'])
    assert details()['step']=='surat' and not details()['signed']
    app.start_database(engine)
    assert details()['step']=='surat'
    assert open_part('surat')['job']
    app.access.current.set(None)
    print('OK pekerjaan per SPK, buka versi, tab lama, ambil PDF, unggahan, catatan manual, isolasi CV.')


if __name__=='__main__':
    with TemporaryDirectory() as tmp,test_database() as engine:
        root=Path(tmp)
        seed=root/'awal.csv'
        seed.write_text('Nomor SPK;Tanggal SPK;Pekerjaan;Lokasi\n123;30-12-2026;Tes;Alamat\n234;30-12-2026;Tes;Alamat\n',encoding='utf8')
        with patch.multiple(app,ROOT=root/'hasil',JOIN_ROOT=root/'gabung',STORAGE=root/'arsip',SPK_BII=seed,
                            DB=None,STORE=None),patch.multiple(app.master_harga,DATABASE=None,FILE=root/'harga.json'):
            exercise(engine,root)
