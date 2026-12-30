"""Jalankan .venv\\Scripts\\python.exe UJI.py untuk tes lokal tanpa mengubah register."""
from tempfile import TemporaryDirectory
from pathlib import Path
from contoh import demo
from cetak import cetak
from dokumen import perusahaan,baca_baris,baca_pdf,terbilang,isi_surat
from gabung import gabung
from zipfile import ZipFile
from pypdf import PdfReader

def uji():
    with TemporaryDirectory() as folder:
        root=Path(folder)
        a=baca_baris(demo())
        b=baca_baris(demo(False))
        assert a['amount']==552553 and b['amount']==1005105 and b['asli']==1005000
        assert b['lokasi']=='WILAYAH PONTIANAK SELATAN'
        assert all(r[0]!='lokasi' for r in b['rows'])
        assert terbilang(552553)=='Lima Ratus Lima Puluh Dua Ribu Lima Ratus Lima Puluh Tiga Rupiah'
        assert terbilang(1001)=='Seribu Satu Rupiah'
        for n,d in enumerate([a,b]):
            f=root/f'{n}.pdf'
            cetak(d,f)
            assert baca_pdf(f)['amount']==d['amount']
        a.update(tgl='2026-11-18',undangan='2026-11-18',nomor='117/BII-SP/11/2026',spk='001/SPK-UJI/XI/2026')
        isi_surat(a,a['amount'],root/'1.docx')
        with ZipFile(root/'1.docx') as z:
            xml=z.read('word/document.xml').decode()
            assert '{{' not in xml and '552.553' in xml and a['spk'] in xml
            assert 'word/_rels/settings.xml.rels' not in z.namelist()
        a.update(tgl='2025-09-21',undangan='2026-12-20',nomor='118/BII-SP/09/2025')
        isi_surat(a,a['amount'],root/'cek.docx')
        with ZipFile(root/'cek.docx') as z:
            xml=z.read('word/document.xml').decode()
            assert '21 September 2025' in xml and '20 Desember 2026' in xml and a['nomor'] in xml
        try:isi_surat({**a,'nomor':'118/BII-SP/12/2026'},a['amount'],root/'salah.docx')
        except ValueError:pass
        else:raise AssertionError('Nomor dengan periode salah diterima.')
        assert gabung(root/'0.pdf',root/'1.pdf',root/'0.pdf',root/'g.pdf')==[1,1,1]
        assert 'WILAYAH PONTIANAK SELATAN' in PdfReader(str(root/'g.pdf')).pages[1].extract_text()
        assert '0000002' not in PdfReader(str(root/'g.pdf')).pages[1].extract_text()
        # Verify CV. ABHINAYA ABADI (AA) option on BOQ signature and letter template
        aa_boq=root/'aa.pdf'
        cetak({**a,'cv':'AA'},aa_boq)
        aa_text=' '.join(p.extract_text() or '' for p in PdfReader(str(aa_boq)).pages)
        assert 'CV. ABHINAYA ABADI' in aa_text and perusahaan('AA')['direktur'] in aa_text
        assert perusahaan('BII')['direktur'] not in aa_text
        aa_data={**a,'cv':'AA','tgl':'2026-11-18','undangan':'2026-11-18','nomor':'118/AA-SP/11/2026','spk':'001/SPK-UJI/XI/2026'}
        isi_surat(aa_data,aa_data['amount'],root/'aa.docx')
        with ZipFile(root/'aa.docx') as z:
            from lxml import etree as X
            xml=z.read('word/document.xml').decode()
            text=''.join(X.fromstring(xml.encode()).itertext())
            assert '{{' not in xml and '118/AA-SP/11/2026' in text and 'CV. ABHINAYA ABADI' in text and perusahaan('AA')['direktur'] in text
            assert 'word/_rels/settings.xml.rels' not in z.namelist()
        try:isi_surat({**aa_data,'nomor':'118/BII-SP/11/2026'},aa_data['amount'],root/'aa_salah.docx')
        except ValueError:pass
        else:raise AssertionError('Nomor BII-SP diterima untuk CV AA.')
        print('OK. Dua BOQ, terbilang, Word (BII & AA) dan penggabungan telah diperiksa.')
def uji_register():
    # Tanpa jaringan. Simulasi nomor tersalip dan balasan hilang.
    from sinkron import buat,metadata
    data=dict(nama='Uji',lokasi='Uji',tgl='2026-09-07',undangan='2026-12-10',
              spk='123/UJI/2026',pemohon='',amount=13500)
    mb=metadata(data)
    ma=metadata({**data,'cv':'AA'})
    assert mb['cv']=='BII' and ma['cv']=='AA' and mb['sid']==ma['sid'] and mb['fid']!=ma['fid']
    writes=[]
    attempt=[]
    def hub(op,x,nomor=None):
        prefix='AA-SP' if x.get('cv')=='AA' else 'BII-SP'
        if op=='plan':return {'nomor':('119' if attempt else '118')+f'/{prefix}/09/2026'}
        if not attempt:
            attempt.append(nomor)
            return {'retry':True}
        if not writes:
            writes.append(nomor)
            raise ConnectionError('Simulasi timeout')
        return {'existing':True,'row':120,'nomor':writes[0]}
    def cetak_uji(d,folder):
        name='uji_'+d.get('cv','BII').lower()
        t=folder/name
        t.mkdir()
        (t/'1.pdf').write_text(d['nomor'])
        return {'files':['1.pdf'],'folder':name}
    with TemporaryDirectory() as f:
        root=Path(f)
        x=buat(data,root,cetak_uji,hub)
        assert writes==['119/BII-SP/09/2026']
        assert x['register']['nomor']==(root/'uji_bii'/'1.pdf').read_text()==writes[0]
        writes.clear();attempt.clear()
        y=buat({**data,'cv':'AA'},root,cetak_uji,hub)
        assert writes==['119/AA-SP/09/2026']
        assert y['register']['nomor']==(root/'uji_aa'/'1.pdf').read_text()==writes[0]
    print('OK. Simulasi pencatatan tanpa akses ke Google Sheets.')
def uji_folder_gabungan():
    import app
    import threading
    from unittest.mock import patch
    from urllib.request import urlopen
    from urllib.error import HTTPError
    from urllib.parse import quote
    from reportlab.pdfgen.canvas import Canvas
    with TemporaryDirectory() as temporary:
        root=Path(temporary)
        uploads=root/'uploads';uploads.mkdir()
        target=root/'Siap Print'/'Penawaran Awal Abhinaya'
        old=root/'Hasil';old.mkdir()
        d=dict(mode='gabung',action='join',lokasi='Jl. Contoh Satu (SA. 0000001)')
        combined=d['lokasi']+'.pdf'
        expected=[]
        for count,key in enumerate(('job','letter','file'),1):
            d[key]=f'{count:032x}.pdf'
            canvas=Canvas(str(uploads/d[key]))
            for page in range(count):
                text=f'{key} halaman {page+1}'
                expected.append(text);canvas.drawString(50,700,text);canvas.showPage()
            canvas.save()
        with patch.object(app,'TMP',uploads),patch.object(app,'JOIN_ROOT',target),patch.object(app,'ROOT',old):
            result=app.make(d);out=Path(result['folder_path'])
            collection=old/'PDF Gabungan'
            copy=Path(result['collection_file'])
            assert copy==collection/combined and copy.read_bytes()==(out/combined).read_bytes()
            assert not copy.samefile(out/combined)
            assert out.parent==target and result['counts']==[1,2,3]
            assert set(p.name for p in out.iterdir())=={'Pekerjaan.pdf','1.pdf','BOQ.pdf',combined}
            for key,name in [('job','Pekerjaan.pdf'),('letter','1.pdf'),('file','BOQ.pdf')]:
                assert (out/name).read_bytes()==(uploads/d[key]).read_bytes()
            assert [p.extract_text().strip() for p in PdfReader(out/combined).pages]==expected
            again=app.make(d)
            assert Path(again['collection_file'])==collection/(Path(combined).stem+' (2).pdf')
            assert copy.read_bytes()==(out/combined).read_bytes()
            assert len(app.riwayat.scan(app.output_roots())['records'])==2
            assert again['folder']!=result['folder'] and out.is_dir()
            collision=app.make({**d,'lokasi':'BOQ'})
            assert len(collision['files'])==4 and 'BOQ - Gabungan.pdf' in collision['files']
            assert (Path(collision['folder_path'])/'BOQ.pdf').read_bytes()==(uploads/d['file']).read_bytes()
            before=set(target.iterdir())
            with patch.object(app,'gabung',side_effect=OSError('Simulasi gagal menulis PDF')):
                try:app.make(d)
                except OSError:pass
                else:raise AssertionError('Kegagalan penggabungan tidak diteruskan.')
            assert set(target.iterdir())==before
            assert len(list(collection.iterdir()))==3
            with patch.object(app,'collection_folder',side_effect=PermissionError('Uji folder terkunci')):
                partial=app.make(d)
                assert 'collection_file' not in partial and 'Salinan' in partial['notice'][-1]
                assert (Path(partial['folder_path'])/combined).is_file()
            # Both destinations must remain readable through the application.
            (old/'lama.pdf').write_bytes((out/'BOQ.pdf').read_bytes())
            (root/'outside.pdf').write_bytes(b'outside')
            class DownloadTestHandler(app.Handler):
                def session(self):return dict(user=dict(role='super'),token=app.TOKEN)
            server=app.ThreadingHTTPServer(('127.0.0.1',0),DownloadTestHandler)
            thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
            base=f'http://127.0.0.1:{server.server_port}'
            try:
                for name in result['files']:
                    with urlopen(f"{base}/{result['download_prefix']}/{app.TOKEN}/{result['folder']}/{quote(name)}") as response:
                        assert response.read()==(out/name).read_bytes()
                with urlopen(f'{base}/hasil/{app.TOKEN}/lama.pdf') as response:
                    assert response.read()==(old/'lama.pdf').read_bytes()
                for path in [f'/siap-print/{app.TOKEN}/%2e%2e/%2e%2e/outside.pdf','/siap-print/salah/'+result['folder']+'/BOQ.pdf']:
                    try:urlopen(base+path)
                    except HTTPError as error:assert error.code==404
                    else:raise AssertionError('Tautan tidak sah dapat dibuka.')
            finally:server.shutdown();server.server_close();thread.join()
    print('OK. Folder gabungan berisi 4 PDF, salinan utuh, urutan halaman, folder unik, kegagalan bersih, dan tautan hasil.')

def uji_spk_dan_salinan():
    import app
    from unittest.mock import patch
    from reportlab.pdfgen.canvas import Canvas
    with TemporaryDirectory() as temporary:
        root=Path(temporary)
        spk=root/'bii.csv'
        spk.write_text('ID;Tanggal SPK;Nomor SPK;Pekerjaan;Lokasi;Pengawas Lapangan;Tanggal Verif;Status\n'
                       '1;02-12-2026;001/SPK;Pipa Ø75;"Jl. Uji; SA. 2010000";Tim;03-12-2026;Belum DED\n'
                       '2;01-12-2026;002/SPK;Beton;Jl. Lama;Tim;-;Sudah DED\n',encoding='utf-8-sig')
        with patch.object(app,'SPK_BII',spk):
            row,=app.spk_bii()
            assert row['tgl']=='2026-12-02' and row['spk']=='001/SPK' and row['lokasi']=='Jl. Uji; SA. 2010000'
            assert 'undangan' not in row
        def export(path):
            pdf=path.with_suffix('.pdf')
            c=Canvas(str(pdf));c.drawString(30,30,'Contoh surat');c.save()
            return pdf
        with patch.object(app,'TMP',root),patch.object(app,'ROOT',root/'Hasil'),patch.object(app,'ekspor',export):
            job='a'*32+'.pdf';boq='b'*32+'.pdf'
            export(root/job)
            cetak(baca_baris(demo()),root/boq)
            data=baca_pdf(root/boq)
            d=dict(mode='pdf',action='create',cv='BII',cara='ulang',file=boq,job=job,
                   spk='123/SPK',nomor='123/BII-SP/12/2026',tgl='2026-12-02',undangan='2026-12-03',
                   nama=data['nama'],lokasi=data['lokasi'],amount=data['amount'])
            result=app.make(d)
            original=Path(result['folder_path'])/result['combined']
            assert original.read_bytes()==Path(result['collection_file']).read_bytes()
            commits=[]
            def register(op,meta,nomor=None):
                if op=='plan':return dict(nomor=d['nomor'])
                commits.append(nomor)
                return dict(nomor=nomor,retry=len(commits)==1,row=5)
            with patch.object(app.sinkron,'request',register):
                confirmed=app.make({**d,'cara':'auto','checked':True})
            assert confirmed['register']['row']==5 and len(commits)==2
            assert len(list(app.collection_folder().iterdir()))==2
    print('OK. SPK lokal dan salinan PDF dari surat biasa maupun register setelah konfirmasi.')

if __name__=='__main__':
    uji_spk_dan_salinan()
    uji()
    uji_register()
    uji_folder_gabungan()
