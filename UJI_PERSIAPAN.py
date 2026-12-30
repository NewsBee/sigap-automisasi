"""Tes editor dan paket pekerjaan dalam folder sementara; tanpa jaringan eksternal."""
import json
from copy import deepcopy
from decimal import Decimal
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from openpyxl import Workbook, load_workbook
from PIL import Image
from pypdf import PdfReader
from reportlab.pdfgen.canvas import Canvas

import app
import persiapan
from contoh import demo
from dokumen import baca_excel, AUTOINPUT_NAME


def fails(fn):
    try:fn()
    except (ValueError,KeyError,TypeError):return
    raise AssertionError('Data tidak valid diterima.')


def fixture(path):
    wb=Workbook();ws=wb.active;ws.title='Template Uji'
    for row in demo():ws.append(row)
    wb.save(path);wb.close()


def test_all():
    with TemporaryDirectory(prefix='bii-test-persiapan-') as temporary:
        root=Path(temporary);uploads=root/'uploads';uploads.mkdir()
        template=uploads/('a'*32+'.xlsx');fixture(template)
        original=template.read_bytes()
        draft=persiapan.template(template,'Template Uji')
        assert draft['lokasi']=='' and draft['ppn']=='11'
        assert [g['key'] for g in draft['groups']]==['A','B1','B2','B3']
        draft.update(nama='Perbaikan Aliran Pipa PVC Ø50 MM',lokasi='Jl. Uji',cv='AA',spk='001/SPK-UJI/XI/2026')
        draft['groups'][0]['items'][0]['volume']='1.23456789'
        data=persiapan.calculate(draft,True)
        expected_sub=Decimal('1.23456789')*250000+150000+2200+Decimal('95595.50')
        expected_total=expected_sub*Decimal('1.11')
        assert Decimal(data['subtotal'])==expected_sub
        assert Decimal(data['total_raw'])==expected_total
        assert data['amount']==int(expected_total)
        with patch.object(app,'ROOT',root/'Hasil'),patch.object(app,'TMP',uploads):
            saved=app.save_rab({'draft':draft})
            out=Path(saved['folder_path'])
            assert set(saved['files'])=={'BOQ.pdf','RAB.xlsx','Draf RAB.json'}
            assert json.loads((out/'Draf RAB.json').read_text(encoding='utf8'))==draft
            reread=baca_excel(out/'RAB.xlsx','RAB')
            assert reread['amount']==data['amount'] and reread['total_raw']==data['total_raw']
            assert [(r['volume'],r['harga'],r['jumlah']) for r in reread['raw_rows'] if r]==[(r['volume'],r['harga'],r['jumlah']) for r in data['raw_rows'] if r]
            pdf=PdfReader(out/'BOQ.pdf')
            assert 'CV. ABHINAYA ABADI' in '\n'.join(p.extract_text() for p in pdf.pages)
            embedded=json.loads(pdf.attachments[AUTOINPUT_NAME][0])
            assert embedded['items'][0]['volume']=='1.23456789'
            assert embedded['meta']['spk']==draft['spk']
            formulas=load_workbook(out/'RAB.xlsx',data_only=False)
            assert any(c.data_type=='f' and '*J' in c.value for row in formulas.active for c in row)
            formulas.close()
            again=persiapan.template(out/'RAB.xlsx','RAB');again['lokasi']='Jl. Uji'
            assert persiapan.calculate(again,True)['amount']==data['amount']
            pending=deepcopy(draft);pending['lokasi']=''
            assert app.save_rab({'draft':pending},True)['files']==['Draf RAB.json']
            before=set((root/'Hasil').iterdir())
            fails(lambda:app.save_rab({'draft':pending}))
            assert set((root/'Hasil').iterdir())==before
            with patch.object(app,'cetak',side_effect=ValueError('Simulasi gagal PDF')):
                fails(lambda:app.save_rab({'draft':draft}))
            assert set((root/'Hasil').iterdir())==before
            entries=[]
            design=uploads/('b'*32+'.pdf')
            c=Canvas(str(design),pagesize=(500,350))
            for n in (1,2):c.drawString(20,300,'DESAIN '+str(n));c.showPage()
            c.save();design_bytes=design.read_bytes()
            entries.append(dict(file=design.name,name='desain.pdf',category='desain',rotation=90,caption=''))
            for n in range(6):
                path=uploads/(f'{n+1:032x}'+'.jpg')
                Image.new('RGB',(180,320),(20*n,80,150)).save(path)
                entries.append(dict(file=path.name,name=f'foto {n}.jpg',category='dokumentasi' if n<5 else 'bon',rotation=90 if n==0 else 0,caption='Keterangan '+str(n)))
            entries[1].update(subtitle='Pipa PVC Ø 50 mm',caption_size=14,subtitle_size=8)
            data=dict(nama=draft['nama'],lokasi=draft['lokasi'],cv='AA',entries=entries)
            preview=PdfReader(BytesIO(app.preview_documentation(data)))
            assert len(preview.pages)==2 and set((root/'Hasil').iterdir())==before
            for page,rectangles in zip(preview.pages,(6,3)):
                assert (page.mediabox.width,page.mediabox.height)==(612,1008)
                assert sum(op==b're' for _,op in page.get_contents().operations)==rectangles
            styles={}
            def record(text,cm,tm,font,size):
                if text.strip():styles[text.strip()]=(font['/BaseFont'],size)
            preview.pages[0].extract_text(visitor_text=record)
            assert styles['Keterangan 0']==('/Helvetica-Bold',14)
            assert styles['Pipa PVC Ø 50 mm']==('/Helvetica',8)
            assert styles['Keterangan 1']==('/Helvetica-Bold',12)
            result=app.save_package(data)
            manifest=json.loads((Path(result['folder_path'])/'Susunan berkas.json').read_text(encoding='utf8'))
            assert manifest['entries'][1]=={k:v for k,v in entries[1].items() if k!='file'}
            package=PdfReader(Path(result['folder_path'])/'Pekerjaan.pdf')
            assert result['counts']=={'desain':2,'dokumentasi':2,'bon':1}
            assert len(package.pages)==5 and package.pages[0].rotation==90
            assert package.pages[0].mediabox.width==500
            assert 'DESAIN 2' in package.pages[1].extract_text()
            assert 'Keterangan 0' in package.pages[2].extract_text()
            assert package.pages[2].extract_text()==preview.pages[0].extract_text()
            assert 'Keterangan 4' in package.pages[3].extract_text()
            assert 'Keterangan 5' in package.pages[4].extract_text()
            assert len(package.outline)==3 and design.read_bytes()==design_bytes
            assert app.source(result['job']).read_bytes()==(Path(result['folder_path'])/'Pekerjaan.pdf').read_bytes()
            before=set((root/'Hasil').iterdir())
            bad=deepcopy(entries);bad[1]['rotation']=45
            fails(lambda:app.save_package(dict(nama='Uji',lokasi='Uji',cv='BII',entries=bad)))
            bad=deepcopy(data);bad['entries'][1]['subtitle_size']=99
            fails(lambda:app.save_package(bad))
            assert set((root/'Hasil').iterdir())==before
        assert template.read_bytes()==original
        for value in ('NaN','Infinity','-1','1,000','0.123456789','1000000000000'):
            bad=deepcopy(draft);bad['groups'][0]['items'][0]['price']=value
            fails(lambda:persiapan.calculate(bad))
        bad=deepcopy(draft);bad['groups'].append(deepcopy(bad['groups'][0]));fails(lambda:persiapan.calculate(bad))
    print('OK: perhitungan presisi, ekspor/impor Excel berumus, JSON PDF, CV, draf, urutan/rotasi foto dan PDF, sumber utuh, serta kegagalan tanpa paket parsial.')


def test_unique_master():
    import master_harga as master
    with TemporaryDirectory() as tmp, patch.object(master,'FILE',Path(tmp)/'harga.json'):
        book=master.catalog()
        rows=book['entries']
        assert len(rows)==len(set(master.item_key(e) for e in rows))==len({e['display'] for e in rows})
        def find(name):
            match,=[e for e in rows if e['display']==name]
            return match
        assert find('Pemotongan Pipa Ø50 PVC')['price']=='1100'
        assert find('Pemotongan Pipa Ø75 PVC')['price']=='3225'
        assert find('Galian Tanah Keras')['price']=='245850'
        assert find('Pengadaan Giboult Joint Ø50 CI/MJ')['price']=='0'
        assert find('Pemasangan Giboult Joint Ø50 CI/MJ')['price']=='95595.5'
        clamp=find('Pemasangan Clamp Saddle Ø90 x 3/4" HDPE')
        assert clamp['price']=='122248.5'
        fails(lambda:master.save(dict(version=book['version'],name='clamp saddle Ø90X3/4 HDPE',
            unit='meter',price='1',group=clamp['group'].upper())))
        item=find('Pengadaan Paking Karet')
        assert item['check_unit']
        fails(lambda:master.save(dict(id=item['id'],version=book['version'],price='0',unit='')))
        master.save(dict(id=item['id'],version=book['version'],price='0',unit='buah'))
        rows=master.catalog()['entries']
        saved=find('Pengadaan Paking Karet')
        assert saved['unit']=='buah' and not saved['check_unit']
        # Prior local overrides on the less common variant must still win.
        old=dict(version='old',prices={'harga-45':'2300'},extra=[])
        rows=master.catalog(old)['entries']
        assert find('Pemotongan Pipa Ø50 PVC')['price']=='2300'
    print('OK: satu item per pekerjaan, satuan, harga terpilih, koreksi lokal dan duplikat.')


def test_new_rab():
    import master_harga as master
    with TemporaryDirectory() as tmp, patch.object(master,'FILE',Path(tmp)/'harga.json'):
        book=master.catalog()
        for e in book['entries']:persiapan.number(e['price'],'Harga')
        draft=master.new_rab()
        assert [g['key'] for g in draft['groups']]==['A']
        change=dict(version=book['version'],id='harga-1',price='265000.5')
        updated=master.save(change)
        fails(lambda:master.save(change))
        assert master.new_rab()['groups'][0]['items'][0]['price']=='265000.5'
        assert draft['groups'][0]['items'][0]['price']=='250000'
        master.save(dict(version=updated['version'],name='Barang uji',group='Pengadaan',price='0',unit='buah'))
        assert master.catalog()['entries'][-1]['name']=='Barang uji'
        draft.update(nama='Uji',lokasi='Lokasi uji')
        draft['sections']['B']='PEKERJAAN PIPA'
        points=[dict(nama='A',panjang='1.06',lebar='1.02',tebal='0.95'),
                dict(nama='B',panjang='1.2',lebar='0.8',tebal='0.9')]
        assert persiapan.measure('m³',points)==dict(volume='1.89114',results=['1.02714','0.864'])
        fails(lambda:persiapan.measure('ton',points))
        assert persiapan.measure('ton',[dict(points[1],faktor='2.3')])['volume']=='1.9872'
        assert persiapan.measure('liter',[dict(points[1],faktor='0.5')])['volume']=='0.48'
        item=dict(label='Galian Tanah',unit='m³',price='123024',volume='1.89114',points=points)
        draft['groups'] += [
            dict(key='B1',section='B',title='Pengadaan',items=[dict(label='Gratis',unit='buah',volume='2',price='0')]),
            dict(key='B2',section='B',title='Galian',items=[dict(volume='',label='Abaikan'),item]),
            dict(key='B3',section='B',title='Kosong',items=[])]
        data=persiapan.calculate(draft,True)
        assert data['skipped']==1 and 'B3' not in data['totals']
        assert data['amount']==int((Decimal('500000')+Decimal('1.89114')*123024)*Decimal('1.11'))
        path=Path(tmp)/'RAB.xlsx'
        persiapan.write_excel(data,draft,path)
        read=baca_excel(path,'RAB')
        assert read['amount']==data['amount']
        included=[r for r in read['raw_rows'] if r]
        assert included[-1]['volume']=='1.89114' and included[-2]['harga']=='0'
        assert not any(r[2] in ('Abaikan','Kosong') for r in read['rows'])
        wb=load_workbook(path)
        assert wb.active['S5'].value=='=ROUND(O5*P5*Q5,8)'
        assert wb.active['I'+str(included[-1]['row'])].value=='=ROUND(SUM(S5:S6),8)'
        wb.close()
        points[0]['panjang']='2'
        fails(lambda:persiapan.calculate(draft,True))
    print('OK: master lokal, harga draf, pengukuran, konversi, volume kosong, item gratis dan rumus Excel.')


def test_regressions():
    from dokumen import baca_baris,baca_pdf
    from cetak import cetak,print_rows
    import koreksi
    from UJI_KOREKSI import fixture as correction_fixture, TITLE
    with TemporaryDirectory() as tmp, patch.object(app,'TMP',Path(tmp)), patch.object(app,'ROOT',Path(tmp)/'hasil'):
        root=Path(tmp)
        source=root/'Sumber.xlsx'
        correction_fixture(source)
        d=persiapan.template(source,'Uji 50')
        d.update(lokasi='Jl. Uji',cv='AA')
        saved=app.save_rab({'draft':d})
        xlsx=app.source(saved['file'])
        changes=koreksi.inspect(xlsx,'RAB',TITLE)
        cut=next(x for x in changes['report']['issues'] if 'Pemotongan Pipa' in x['label'])
        assert any('Ø75' in x['label'] for x in cut['options'])
        pdf=Path(saved['folder_path'])/'BOQ.pdf'
        assert baca_pdf(pdf)['cv']=='AA'
        other=root/('a'*32+'.pdf')
        cetak(dict(baca_baris(demo()),cv='BII'),other)
        assert baca_pdf(other)['cv']=='BII'
        fails(lambda:app.periksa(other,other,pdf))
        with patch.object(app.sinkron,'buat') as register:
            fails(lambda:app.make(dict(mode='pdf',cv='AA',file=other.name,action='create',
                                      cara='auto',checked=True,amount=552553)))
            register.assert_not_called()
        # Repeated numbered groups separated by the old B2 address are distinct.
        grid=demo()
        pos=next(i for i,r in enumerate(grid) if r[2]=='TOTAL BIAYA - B1')+1
        grid[pos:pos]=[['','B2','Lokasi Alamat lama'],['','','1.','Pengadaan'],
                        ['','','','-','Pipa','Ø50','PVC','m',1,0,0]]
        parsed=baca_baris(grid)
        assert not any('Alamat lama' in str(row) for row in parsed['rows'])
        assert [r for r in parsed['raw_rows'] if r][-1]['bagian'].startswith('C.')
        # No row counts or amounts should be lost to cent rounding.
        d['groups']=d['groups'][:1]
        d['groups'][0]['items']=[dict(label='Uji',unit='ls',volume='1',price='100.004') for _ in range(5)]
        data=persiapan.calculate(d,True)
        rows=print_rows(data)
        assert [r[6] for r in rows if r[0]=='total'][-6:]==['500,00','0,02','500,02','55,00','555,02','555,00']
        assert data['amount']==555
        for row in data['rows']:
            if 'KESELURUHAN' in row[2]:row[6]='400,00'
        assert print_rows(data)==data['rows']
        d['groups'][0]['items'][0]['volume']='0'
        assert persiapan.calculate(d)['rows'][1][-1]=='0,00'
    print('OK: koreksi setelah ekspor, CV, blok B2, pembulatan dan biaya nol.')


if __name__=='__main__':
    test_unique_master()
    test_all()
    test_new_rab()
    test_regressions()
