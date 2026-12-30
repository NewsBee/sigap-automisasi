"""Uji revisi dari PDF gabungan saja, tanpa Word atau akses register sungguhan."""
import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from pypdf import PdfReader
from reportlab.pdfgen.canvas import Canvas

import app
from UJI_PERSIAPAN import fixture


def pdf(path,lines):
    c=Canvas(str(path))
    for i,line in enumerate(lines):
        c.drawString(25,800-i*24,line)
    c.save()
    return path


class RevisionTest(unittest.TestCase):
    def setUp(self):
        work=TemporaryDirectory()
        self.addCleanup(work.cleanup)
        root=Path(work.name)
        env=patch.multiple(app,TMP=root,ROOT=root/'Hasil',JOIN_ROOT=root/'Gabung',REVISIONS={})
        env.start()
        self.addCleanup(env.stop)
        self.req=dict(cv='BII',tgl='2026-12-10',undangan='2026-12-12',nomor='152/BII-SP/12/2026',
                      nama='Flushing',lokasi='Jl. Uji',spk='065/SPK/2026')
        self.excel='a'*32+'.xlsx'
        fixture(root/self.excel)
        value=app.baca_excel(root/self.excel,'Template Uji')
        self.amount=value['amount']
        old=app.ROOT/'20261230_085744_Lama_1234'
        old.mkdir(parents=True)
        job=pdf(root/'job.pdf',['Dokumentasi asal'])
        self.letter=['CV. BARA INTAN INTERNUSA','Nomor : 152/BII-SP/12/2026',
                     'Surat undangan Nomor: 065/SPK/2026, tanggal 10 Desember 2026']
        letter=pdf(root/'letter.pdf',self.letter)
        boq=pdf(root/'boq.pdf',['BOQ lama'])
        raw=app.build_autoinput(dict(value,**self.req,amount=12345),{**self.req,'tab':'Lama'})
        app.attach_file(boq,app.AUTOINPUT_NAME,json.dumps(raw).encode())
        self.path=old/'Jl. Uji.pdf'
        app.gabung(job,letter,boq,self.path)
        self.before=self.path.read_bytes()
        self.copy=app.collection_folder()/self.path.name
        self.copy.write_bytes(self.before)
        self.query=dict(prefix='hasil',folder=old.name,pdf=self.path.name)
        opened=app.open_revision(self.query)
        self.parts=opened['files']
        self.data=dict(**self.req,mode='excel',action='create',cara='lokal',checked=True,
                       revision=opened['revision'],file=self.excel,tab='Template Uji',
                       amount=self.amount,job=self.parts['job'])

    def export(self,doc):
        return pdf(doc.with_suffix('.pdf'),self.letter)

    def test_local(self):
        with patch.object(app.sinkron,'request',side_effect=AssertionError),patch.object(app,'ekspor',self.export):
            result=app.make(dict(self.data,archive=True))
        revised=Path(result['collection_file'])
        self.assertIn('Revisi',revised.name)
        self.assertEqual(self.before,self.path.read_bytes())
        self.assertFalse(self.copy.exists())
        out=PdfReader(revised)
        self.assertIn('Dokumentasi asal',out.pages[0].extract_text())
        attachment,=out.attachments[app.AUTOINPUT_NAME]
        new=json.loads(attachment)
        self.assertEqual(new['source']['sheet'],'Template Uji')
        self.assertEqual(new['meta']['amount_boq'],self.amount)
        self.assertEqual(new['meta']['nomor_surat'],self.req['nomor'])
        self.assertEqual(new['meta']['tanggal'],self.req['undangan'])

    def test_validation(self):
        for wrong in [{'spk':'lain'},{'nomor':'151/BII-SP/12/2026'},{'checked':False},
                      {'tgl':'2026-12-11'},{'amount':0},{'job':''},{'cara':'auto'}]:
            with self.assertRaises(ValueError):
                app.make({**self.data,**wrong})
        with self.assertRaises(ValueError):
            app.open_revision({**self.query,'pdf':'../lain.pdf'})
        self.assertEqual(self.copy.read_bytes(),self.before)

    def test_registered(self):
        calls=[]
        def register(op,x,number):
            calls.append(op)
            self.assertEqual(number,self.req['nomor'])
            self.assertEqual(x['fid'],app.sinkron.metadata(dict(self.req,amount=12345))['fid'])
            self.assertEqual(x['fid_baru'],app.sinkron.metadata(self.data)['fid'])
            return dict(nomor=number,row=153,existing=True)
        with patch.object(app.sinkron,'request',register),patch.object(app,'ekspor',self.export):
            result=app.make(dict(self.data,cara='revisi'))
        self.assertEqual(calls,['revisionPlan','revisionCommit'])
        self.assertEqual(result['register']['row'],153)
        self.assertEqual(self.copy.read_bytes(),self.before)

    def test_export_failure(self):
        with patch.object(app.sinkron,'request',return_value=dict(nomor=self.req['nomor'],existing=True)) as request, \
             patch.object(app,'ekspor',side_effect=OSError('Word')):
            with self.assertRaises(ValueError):
                app.make(dict(self.data,cara='revisi',archive=True))
        self.assertEqual([c.args[0] for c in request.call_args_list],['revisionPlan'])
        self.assertEqual(self.copy.read_bytes(),self.before)

    def test_pdf(self):
        d=dict(**self.parts,mode='gabung',action='join',lokasi='Jl. Uji',checked=True,revision=self.data['revision'])
        with self.assertRaises(ValueError):app.make(d)
        d['job']='c'*32+'.pdf'
        pdf(app.source(d['job']),['Dokumentasi baru'])
        with patch.object(app.sinkron,'request',side_effect=AssertionError):
            result=app.make(d)
        self.assertIn('Dokumentasi baru',PdfReader(result['collection_file']).pages[0].extract_text())
        self.assertEqual(self.before,self.path.read_bytes())


if __name__=='__main__':unittest.main(verbosity=2)
