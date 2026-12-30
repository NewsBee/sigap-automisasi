"""Uji riwayat dengan dua folder sementara dan dokumen contoh."""
import json
import os
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from reportlab.pdfgen.canvas import Canvas
from gabung import gabung
import riwayat


class HistoryTests(unittest.TestCase):
    def setUp(self):
        tmp=TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base=Path(tmp.name)
        self.results=self.base/'Hasil'
        self.joins=self.base/'Siap Print'
        self.roots={'hasil':self.results,'siap-print':self.joins}

    def folder(self,path,*files):
        path.mkdir(parents=True)
        for name in files:
            (path/name).write_bytes(b'')
        return path

    def records(self):
        return riwayat.scan(self.roots)['records']

    def test_processes(self):
        self.assertEqual(self.records(),[])
        self.folder(self.results/'.proses-test'/'20261210_100000_Jalan_beef','1.docx','BOQ.pdf')
        self.folder(self.joins/'Dokumen lain','Template.docx','1.pdf','BOQ.pdf','Data.xlsx')
        self.assertEqual(self.records(),[])
        draft=self.folder(self.results/'20261201_091400_RAB_abcde123','Draf RAB.json')
        (draft/'Draf RAB.json').write_text(json.dumps(dict(nama='Pipa',lokasi='Jl. Air',spk='123')))
        self.folder(self.results/'20261202_091400_RAB_bbbb1234','Draf RAB.json','RAB.xlsx','BOQ.pdf','~$RAB.xlsx')
        self.folder(self.results/'20261203_091400_Pekerjaan_1234abcd','Susunan berkas.json','Pekerjaan.pdf')
        self.folder(self.results/'20261204_091400_Jalan_beef','1.docx','1.pdf','BOQ.pdf','Gabungan.pdf')
        self.folder(self.results/'20261205_091400_Jalan_cafe','BOQ.pdf')
        folder=self.folder(self.joins/'Arsip'/'20261206_091400_Gabungan_abcd1234',
                           'Pekerjaan.pdf','1.pdf','BOQ.pdf','Jl. Karet #1.pdf')
        rows=self.records()
        self.assertEqual([r['feature'] for r in rows],['gabung','boq','surat','paket','rab','rab'])
        self.assertEqual([len(r['files']) for r in rows],[4,1,4,2,3,1])
        self.assertEqual(rows[0]['files'][0]['name'],'Jl. Karet #1.pdf')
        self.assertEqual(rows[-1]['spk'],'123')
        with patch.object(os,'startfile',create=True) as launch:
            riwayat.open_folder(self.roots,rows[0])
            launch.assert_called_once_with(str(folder.resolve()))
            for value in ('../Hasil','Dokumen lain','.proses-test',str(self.base)):
                with self.assertRaises(ValueError):
                    riwayat.open_folder(self.roots,dict(prefix='siap-print',folder=value))
            self.assertEqual(launch.call_count,1)
        (draft/'Draf RAB.json').unlink()
        self.assertEqual(len(self.records()),5)

    def test_moved_combination(self):
        folder=self.folder(self.joins/'Jl. Lama')
        src=folder/'Desain.pdf'
        c=Canvas(str(src))
        c.drawString(30,100,'Uji')
        c.save()
        gabung(src,src,src,folder/'Jl. Lama.pdf')
        row,=self.records()
        self.assertEqual(row['feature'],'gabung')
        self.assertEqual(row['files'],[dict(kind='merged',name='Jl. Lama.pdf')])


if __name__=='__main__':
    unittest.main(verbosity=2)
