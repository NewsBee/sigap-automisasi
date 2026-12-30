"""Tes koreksi dengan workbook sintetis, tanpa mengubah RAB atau Google Sheets."""
import json
import unittest
from copy import deepcopy
from decimal import Decimal
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from zipfile import ZipFile, ZIP_DEFLATED
from xml.etree import ElementTree as ET

from openpyxl import Workbook
import app
import koreksi
from dokumen import baca_excel, baca_pdf, baca_baris
from contoh import demo
from pypdf import PdfReader

TITLE='Perbaikan Pipa Bocor PVC Ø 75 MM'

def fixture(path,subtotal='=SUM(K12:K13)'):
    rows=[[None]*11 for _ in range(22)]
    def row(number,**cells):
        for column,value in cells.items():rows[number-1][ord(column)-65]=value
    row(1,A='PEKERJAAN',C=':',D='Perbaikan Pipa Bocor PVC Ø 50 MM')
    row(2,A='LOKASI',C=':',D='Lokasi uji')
    row(3,A='NO.',B='URAIAN PEKERJAAN',H='SATUAN',I='VOLUME',J='HARGA SATUAN',K='JUMLAH BIAYA')
    row(4,A='A.',B='PEKERJAAN PERSIAPAN')
    row(5,B='1.',C='Mobilisasi Alat Dan Bahan',H='ls',I=1,J=250000,K='=I5*J5')
    row(6,C='TOTAL BIAYA - A',K='=SUM(K5)')
    row(7,A='B.',B='PEKERJAAN PENGADAAN & PEMASANGAN PIPA DAN ACCESSORIES PIPA')
    row(8,C='1.',D='Pengadaan Pipa Dan Accessories')
    row(9,D='-',E='Giboult Joint',F='Ø50',G='CI/MJ',H='buah',I=1,J=0,K='=I9*J9')
    row(10,J='sub total B. 1',K=0)
    row(11,C='2.',D='Pekerjaan Galian & Pemasangan Pipa')
    row(12,D='-',E='Pemotongan Pipa',F='Ø50',G='PVC',H='titik',I=2,J=1100,K='=I12*J12')
    row(13,D='-',E='Penempatan Pipa',F='Ø50',G='PVC',H="m'",I=.253,J=3140.5,K='=I13*J13')
    row(14,J='sub total B. 2',K=subtotal)
    row(15,C='3.',D='Pekerjaan Pemasangan Accesories Pipa')
    row(16,D='-',E='Giboult Joint',F='Ø50',G='CI/MJ',H='buah',I=1,J=95595.5,K='=I16*J16')
    row(17,J='sub total B. 3',K='=SUM(K16)')
    row(18,C='TOTAL BIAYA - B1',K='=SUM(K10,K14,K17)')
    row(19,C='TOTAL BIAYA -KESELURUHAN A+B',K='=K6+K18')
    row(20,C='PPN 11%',K='=K19*11%')
    row(21,C='TOTAL',K='=K19+K20')
    row(22,C='DIBULATKAN',K='=ROUNDDOWN(K21,-3)')
    calc=koreksi.FinancialFormulas(rows,rows)
    values=deepcopy(rows)
    for number,r in enumerate(rows,1):
        if isinstance(r[10],str) and r[10].startswith('='):values[number-1][10]=calc.cell('K'+str(number))
    wb=Workbook();wb.active.title='Uji 50'
    for r in rows:wb.active.append(r)
    wb.save(path)
    # openpyxl does not write formula caches; add known calculated test values.
    with ZipFile(path) as src:content={name:src.read(name) for name in src.namelist()}
    ns={'s':'http://schemas.openxmlformats.org/spreadsheetml/2006/main'}
    xml=ET.fromstring(content['xl/worksheets/sheet1.xml'])
    for cell in xml.findall('.//s:c',ns):
        if cell.find('s:f',ns) is not None:
            number=int(cell.attrib['r'][1:]);cell.find('s:v',ns).text=str(values[number-1][10])
    content['xl/worksheets/sheet1.xml']=ET.tostring(xml,encoding='utf-8')
    with ZipFile(path,'w',ZIP_DEFLATED) as dst:
        for name,raw in content.items():dst.writestr(name,raw)
    return values,rows

class CorrectionTests(unittest.TestCase):
    def setUp(self):
        self.temp=TemporaryDirectory();self.root=Path(self.temp.name)
        self.name='a'*32+'.xlsx';self.path=self.root/self.name
        self.values,self.formulas=fixture(self.path)
        self.original_bytes=self.path.read_bytes()
        self.initial=koreksi.inspect(self.path,'Uji 50',TITLE)

    def tearDown(self):self.temp.cleanup()

    def choices(self):
        choices={}
        for issue in self.initial['report']['issues']:
            if issue['row']==12:choices['12']=next(o['id'] for o in issue['options'] if o['price']=='3.225,00')
            if issue['row']==13:choices['13']=next(o['id'] for o in issue['options'] if o['price']=='3.232,17')
        return choices

    def test_variants_context_and_zero(self):
        issues={i['row']:i for i in self.initial['report']['issues']}
        self.assertEqual({o['price'] for o in issues[12]['options']},{'3.225,00','3.232,17'})
        self.assertEqual({o['price'] for o in issues[9]['options']},{'0,00'})
        self.assertEqual({o['price'] for o in issues[16]['options']},{'95.595,50'})
        self.assertEqual(self.initial['proposal']['amount'],self.initial['original']['amount'])
        self.assertTrue(all(o['sources'] for i in issues.values() for o in i['options']))

    def test_precision_totals_and_source_unchanged(self):
        result=koreksi.inspect(self.path,'Uji 50',TITLE,self.choices(),True)
        expected=int((Decimal(250000)+Decimal(2)*3225+Decimal('.253')*Decimal('3232.1666666666665')+Decimal('95595.5'))*Decimal('1.11'))
        self.assertEqual(result['proposal']['amount'],expected)
        self.assertEqual(result['proposal']['nama'],TITLE)
        self.assertEqual(result['proposal']['asli'],self.initial['original']['asli'])
        self.assertEqual(self.path.read_bytes(),self.original_bytes)
        cut=next(r for r,n in zip(result['proposal']['rows'],result['proposal']['source_rows']) if n==12)
        self.assertEqual(cut[-1],'6.450,00')
        self.assertIn('Ø75',cut[2])

    def test_missing_reference_and_ambiguous_size(self):
        missing=koreksi.inspect(self.path,'Uji 50','Perbaikan Pipa Bocor PVC Ø 999 MM')
        self.assertTrue(all(not i['options'] for i in missing['report']['issues']))
        for text in ('PVC Ø50 dan Ø75','Ø90x3/4','Ø2"','Ø25 X 25'):
            self.assertIsNone(koreksi.diameter(text))
        self.assertEqual(koreksi.diameter('pvc ø 75 mm'),'75')
        partial=koreksi.inspect(self.path,'Uji 50','Pipa Ø75')
        self.assertTrue(all(not i['options'] for i in partial['report']['issues']))

    def test_short_sum_requires_confirmation_and_follows_price_changes(self):
        expected=self.initial['original']
        fixture(self.path,'=SUM(K13:K13)')
        source=self.path.read_bytes()
        with patch.object(app,'TMP',self.root),patch.object(app,'ROOT',self.root/'out'):
            req=dict(mode='excel',file=self.name,tab='Uji 50',spk_nama=TITLE,spk='001/UJI',
                     nama=TITLE,lokasi='Jl. Uji',action='boq',cv='BII')
            preview=app.read(req)
            self.assertEqual(preview['rows'],expected['rows'])
            self.assertEqual(preview['total_raw'],expected['total_raw'])
            fix,=preview['subtotal_repairs']
            self.assertEqual(fix['after'],'=SUM(K12:K13)')
            self.assertIn('K12 Pemotongan Pipa',fix['items'][0])
            req['amount']=preview['amount']
            with self.assertRaisesRegex(ValueError,'konfirmasi item'):app.make(req)
            self.assertFalse((self.root/'out').exists() and any((self.root/'out').iterdir()))
            req['accepted_subtotals']=[fix]
            result=app.make(req)
            self.assertEqual(baca_pdf(Path(result['folder_path'])/'BOQ.pdf')['amount'],expected['amount'])
            response=app.review(dict(req,correction_choices=self.choices()))
            self.assertEqual(response['original']['amount'],expected['amount'])
            proposal=response['proposal']
            self.assertEqual(proposal['subtotal_repairs'],[fix])
            self.assertGreater(proposal['amount'],preview['amount'])
            req.update(review_token=response['review_token'],review_decision='apply',amount=proposal['amount'])
            self.assertEqual(app.reviewed(req)['amount'],proposal['amount'])
            self.assertEqual(self.path.read_bytes(),source)

    def test_ambiguous_subtotal_cannot_publish_or_record(self):
        fixture(self.path,'=K13')
        data=baca_excel(self.path,'Uji 50')
        self.assertFalse(data['subtotal_repairs'])
        self.assertTrue(data['sum_errors'])
        with patch.object(app,'TMP',self.root),patch.object(app.sinkron,'buat') as register:
            with self.assertRaisesRegex(ValueError,'K14'):
                app.make(dict(mode='excel',file=self.name,tab='Uji 50',amount=data['amount'],
                              action='create',cara='auto',checked=True,review_decision='keep'))
            register.assert_not_called()

    def test_old_pdf_wrong_pre_tax_total(self):
        from dokumen import validate_embedded_totals
        from types import SimpleNamespace
        reader=SimpleNamespace(attachments={'autoinput.json':[json.dumps(dict(schema_version=1,
                    items=[{'jumlah':'14244.557184'},{'jumlah':'1412585.8728266'}]))]})
        with self.assertRaisesRegex(ValueError,'BOQ lama'):
            validate_embedded_totals(reader,'TOTAL BIAYA -KESELURUHAN A+B\n1.412.585,87')
        validate_embedded_totals(reader,'TOTAL BIAYA -KESELURUHAN A+B (jumlah baris tercetak)\n1.426.830,41\n'
             'Selisih pembulatan rincian\n0,02\nJumlah sebelum pajak (dari nilai asli)\n1.426.830,43')

    def test_invalid_selection_and_formula(self):
        with self.assertRaises(ValueError):koreksi.inspect(self.path,'Uji 50',TITLE,{'12':'harga-tidak-ada'})
        with self.assertRaises(ValueError):koreksi.inspect(self.path,'Uji 50',TITLE,{'999':next(iter(self.choices().values()))})
        entry=next(e for e in koreksi.catalog()['entries'] if e['id']==self.choices()['12'])
        for formula in ('=INDIRECT("K19")','=SUM([luar.xlsx]Sheet1!K1)','=K21'):
            raw=deepcopy(self.formulas);raw[20][10]=formula
            with self.assertRaises(ValueError):koreksi.recalculate(self.values,raw,{12:entry})
        raw=deepcopy(self.formulas);values=deepcopy(self.values)
        raw[13][10]='=K13';values[13][10]=self.values[12][10]
        # A total chain which excludes the cutting row must not accept its change.
        calc=koreksi.FinancialFormulas(values,raw)
        for n in (14,18,19,20,21,22):values[n-1][10]=calc.cell('K'+str(n))
        with self.assertRaisesRegex(ValueError,'tidak terhubung'):koreksi.recalculate(values,raw,{12:entry})

    def test_material_change_and_free_material(self):
        result=koreksi.inspect(self.path,'Uji 50','Perbaikan Pipa Bocor HDPE Ø90 MM')
        cut=next(i for i in result['report']['issues'] if i['row']==12)
        self.assertEqual({o['price'] for o in cut['options']},{'16.040,00'})
        self.assertTrue(all('HDPE' in o['label'] for o in cut['options']))
        free=next(i for i in self.initial['report']['issues'] if i['row']==9)['options'][0]['id']
        result=koreksi.inspect(self.path,'Uji 50',TITLE,{'9':free})
        self.assertEqual(result['proposal']['amount'],self.initial['original']['amount'])

    def test_unavailable_calculation_can_keep_original(self):
        raw=deepcopy(self.formulas);raw[20][10]='=INDIRECT("K19")'
        with patch.object(app,'TMP',self.root),patch.object(koreksi,'grids',return_value=(self.values,raw)):
            base=self.initial['original']
            payload=dict(mode='excel',file=self.name,tab='Uji 50',spk_nama=TITLE,spk='001/UJI',
                         nama=base['nama'],amount=base['amount'],action='boq',correction_choices=self.choices())
            response=app.review(payload)
            self.assertIsNone(response['proposal'])
            self.assertTrue(response['report']['error'])
            approved={**payload,'review_token':response['review_token'],'review_decision':'keep'}
            self.assertEqual(app.reviewed(approved)['amount'],base['amount'])
            with self.assertRaises(ValueError):app.reviewed({**approved,'review_decision':'apply'})

    def test_review_confirmation_export_and_invalidation(self):
        with patch.object(app,'TMP',self.root),patch.object(app,'ROOT',self.root/'out'):
            base=baca_excel(self.path,'Uji 50')
            payload=dict(mode='excel',file=self.name,tab='Uji 50',spk_nama=TITLE,spk='001/UJI',
                         nama=base['nama'],lokasi=base['lokasi'],amount=base['amount'],action='boq')
            # Suggestions are optional, even when the SPK title differs.
            direct=app.make(payload)
            self.assertEqual(baca_pdf(Path(direct['folder_path'])/'BOQ.pdf')['amount'],base['amount'])
            response=app.review({**payload,'correction_choices':self.choices(),'correction_rename':True})
            keep={**payload,'review_token':response['review_token'],'review_decision':'keep'}
            self.assertEqual(app.reviewed(keep)['amount'],base['amount'])
            corrected={**keep,'review_decision':'apply','amount':response['proposal']['amount'],'nama':TITLE}
            result=app.make(corrected)
            self.assertEqual(baca_pdf(Path(result['folder_path'])/'BOQ.pdf')['amount'],corrected['amount'])
            for changed in ({'amount':1},{'tab':'lain'},{'file':'b'*32+'.xlsx'}):
                with self.assertRaises(ValueError):app.make({**corrected,**changed})
            manual={**corrected,'nama':'Nama pekerjaan manual','lokasi':'Alamat SPK manual SA. 9998887','spk':'002/UJI','spk_nama':'Judul SPK diperbarui'}
            manual_result=app.make(manual)
            manual_pdf=Path(manual_result['folder_path'])/'BOQ.pdf'
            self.assertEqual(baca_pdf(manual_pdf)['nama'],manual['nama'])
            self.assertEqual(baca_pdf(manual_pdf)['lokasi'],manual['lokasi'])
            self.assertEqual(baca_pdf(manual_pdf)['amount'],corrected['amount'])
            letter={**corrected,'action':'create','cara':'ulang','nomor':'1/BII-SP/11/2026','tgl':'2026-11-18','undangan':'2026-11-18'}
            with patch.object(app,'ekspor',side_effect=ValueError('Tes tanpa Word')):result=app.make(letter)
            with ZipFile(Path(result['folder_path'])/'1.docx') as doc:
                xml=doc.read('word/document.xml').decode()
                self.assertIn(TITLE,xml)
                self.assertIn(f"{corrected['amount']:,}".replace(',','.'),xml)
            with patch.object(app.sinkron,'buat') as register:
                with self.assertRaises(ValueError):app.make({**letter,'cara':'auto','checked':True,'amount':1})
                register.assert_not_called()
                app.make({**letter,'cara':'auto','checked':True})
                self.assertEqual(register.call_args.args[0]['amount'],corrected['amount'])
            self.assertEqual(self.path.read_bytes(),self.original_bytes)

    def test_template_locations_removed_and_manual_save_without_review(self):
        grid=demo(False)
        grid.insert(15,[None,'B2','Lokasi Alamat template kedua SA. 8887776']+[None]*8)
        parsed=baca_baris(grid)
        self.assertEqual(parsed['lokasi'],'WILAYAH PONTIANAK SELATAN')
        self.assertNotIn('1053437',json.dumps(parsed['rows']))
        self.assertNotIn('8887776',json.dumps(parsed['rows']))
        self.assertEqual(len(parsed['rows']),len(parsed['source_rows']))
        self.assertTrue(all(row[0]!='lokasi' for row in parsed['rows']))
        with patch.object(app,'TMP',self.root),patch.object(app,'ROOT',self.root/'out'):
            source=dict(mode='excel',file=self.name,tab='Uji 50')
            self.assertEqual(app.read(source)['lokasi'],'')
            payload={**source,'nama':'Nama benar dari SPK','lokasi':'Alamat benar dari SPK','amount':parsed['amount'],
                     'spk_nama':'Judul belum sesuai','action':'boq'}
            with patch.object(app,'read',return_value=parsed):
                result=app.make(payload)
            text=' '.join(page.extract_text() for page in PdfReader(Path(result['folder_path'])/'BOQ.pdf').pages)
            self.assertIn(payload['lokasi'],text)
            self.assertNotIn('1053437',text)
            self.assertNotIn('8887776',text)
            # A letter can also be saved without opening the correction panel.
            payload.update(amount=baca_excel(self.path,'Uji 50')['amount'],action='create',cara='ulang',
                           spk='001/UJI',tgl='2026-11-18',undangan='2026-11-18',nomor='1/BII-SP/11/2026')
            with patch.object(app,'ekspor',side_effect=ValueError('Tes tanpa Word')):result=app.make(payload)
            with ZipFile(Path(result['folder_path'])/'1.docx') as doc:
                xml=doc.read('word/document.xml').decode()
                self.assertIn(payload['lokasi'],xml)
                self.assertIn(payload['nama'],xml)

if __name__=='__main__':unittest.main(verbosity=2)
