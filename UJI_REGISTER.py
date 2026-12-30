r"""Uji kompatibilitas penanda register dengan Apps Script lokal, tanpa jaringan.

Jalankan .venv\Scripts\python.exe UJI_REGISTER.py. Memerlukan Node.js.
"""
import json
import re
import shutil
import subprocess
import unittest
from pathlib import Path

from sinkron import metadata, _hash, _normalize


BASE_DATA=dict(nama='Perbaikan pipa',lokasi='Jl. Contoh Satu',tgl='2026-11-18',
               undangan='2026-11-19',pemohon='Operator',spk='001/SPK/2026',amount=552553)


def old_metadata(data):
    # Exact ordering used before CV selection was introduced.
    x={k:' '.join(str(data.get(k,'')).split()) for k in ('nama','lokasi','tgl','undangan','pemohon')}
    spk=re.sub(r'\s+','',_normalize(data['spk']))
    x['sid']=_hash('BII-SP|'+spk)
    x['fid']=_hash(json.dumps([_normalize(x[k]) for k in sorted(x)]+[data['amount']],ensure_ascii=False))
    return x


class RegisterCompatibilityTests(unittest.TestCase):
    def test_existing_formats_are_preserved(self):
        current=metadata(BASE_DATA)
        previous=old_metadata(BASE_DATA)
        # The new/current marker must not change while adding legacy support.
        expected=_hash(json.dumps([_normalize(BASE_DATA[k]) for k in ('lokasi','nama','pemohon','tgl','undangan')]+[BASE_DATA['amount']],ensure_ascii=False))
        self.assertEqual(current['fid'],expected)
        self.assertEqual(current['fid_legacy'],previous['fid'])
        self.assertEqual(current['sid'],previous['sid'])
        self.assertNotEqual(current['fid'],current['fid_legacy'])
        self.assertNotIn('fid_legacy',metadata({**BASE_DATA,'cv':'AA'}))

    @unittest.skipUnless(shutil.which('node'),'Node.js diperlukan untuk simulasi Apps Script.')
    def test_apps_script_reuses_numbers_and_rejects_changed_data(self):
        current=metadata(BASE_DATA)
        fixtures=dict(current=current,old=old_metadata(BASE_DATA),aa=metadata({**BASE_DATA,'cv':'AA'}),
                      fresh=metadata({**BASE_DATA,'spk':'002/SPK/2026'}),
                      changed=[metadata({**BASE_DATA,**change}) for change in (
                          {'amount':552554},{'nama':'Pekerjaan lain'},{'lokasi':'Jl. Lain'},
                          {'pemohon':'Operator lain'},{'tgl':'2026-11-20'},{'undangan':'2026-11-20'})])
        program=r'''
const fs=require('fs'),vm=require('vm'),assert=require('node:assert/strict');
const input=JSON.parse(fs.readFileSync(0,'utf8'));
const sandbox={writes:[],LockService:{getScriptLock:()=>({tryLock:()=>true,releaseLock:()=>{}})}};
sandbox.Sheets={Spreadsheets:{batchUpdate:(body)=>sandbox.writes.push(body)}};
vm.createContext(sandbox);
vm.runInContext(input.script,sandbox);
const f=input.fixtures;
const plain=x=>JSON.parse(JSON.stringify(x));
function registry(record,code='BII'){
 const cv=code==='BII'?'CV. BARA INTAN INTERNUSA':'CV. ABHINAYA ABADI';
 const empty={isBlank:()=>true,isPartOfMerge:()=>false,getNote:()=>'',getNumberFormat:()=> 'General'};
 const cell={...empty,getNote:()=>'BII12:'+record.sid+':'+record.fid,getDisplayValue:()=>'118/'+code+'-SP/11/2026'};
 return {h:0,values:[[],['118','19 November 2026',record.nama,record.lokasi,'118/'+code+'-SP/11/2026',cv,record.pemohon]],
  notes:[[''],['BII12:'+record.sid+':'+record.fid]],
  sheet:{getRange:(row,col)=>row===2&&col===5?cell:empty,getMaxRows:()=>100,getName:()=> 'BII'}};
}
function request(record,data,op='plan',code='BII',nomor){
 const reg=registry(record,code);sandbox.bacaTab_=()=>reg;sandbox.writes=[];
 const before=JSON.stringify(reg.notes);
 const result=sandbox.proses_({op,data,nomor});
 assert.equal(JSON.stringify(reg.notes),before,'Catatan lama harus tetap utuh');
 return plain(result);
}
// An updated client recognizes both historical BII versions and current AA.
for(const [record,data,code] of [[f.old,f.current,'BII'],[f.current,f.current,'BII'],[f.old,f.old,'BII'],[f.aa,f.aa,'AA']]){
 for(const op of ['plan','commit']){
  const result=request(record,data,op,code,'118/'+code+'-SP/11/2026');
  assert.deepEqual(result,{nomor:'118/'+code+'-SP/11/2026',row:2,existing:true});
  assert.equal(sandbox.writes.length,0,'Pengulangan tidak boleh mencatat nomor baru');
 }
}
// Each real change must still be rejected against either BII record format.
for(const record of [f.old,f.current]){
 for(const data of f.changed){
  assert.throws(()=>request(record,data,'commit'),/SPK sudah dicatat, tetapi datanya berbeda/);
  assert.equal(sandbox.writes.length,0);
 }
 assert.throws(()=>request(record,f.aa),/SPK sudah dicatat, tetapi datanya berbeda/);
 assert.equal(sandbox.writes.length,0);
}
assert.throws(()=>request(f.aa,f.current,'commit','AA'),/SPK sudah dicatat, tetapi datanya berbeda/);
assert.throws(()=>request(f.old,{...f.current,fid_legacy:'tidak-valid'}),/Penanda kompatibilitas BII tidak valid/);
assert.throws(()=>request(f.aa,{...f.aa,fid_legacy:f.old.fid},'plan','AA'),/Penanda kompatibilitas BII tidak valid/);
// Fresh records retain the current format, never rewriting legacy notes.
const plan=request(f.old,f.fresh);
assert.equal(plan.nomor,'119/BII-SP/11/2026');assert.equal(sandbox.writes.length,0);
const committed=request(f.old,f.fresh,'commit','BII',plan.nomor);
assert.equal(committed.nomor,plan.nomor);assert.equal(sandbox.writes.length,1);
const note=sandbox.writes[0].requests.flatMap(r=>r.updateCells.rows.flatMap(row=>row.values)).find(v=>v.note).note;
assert.equal(note,'BII12:'+f.fresh.sid+':'+f.fresh.fid);
// Only update the existing note, never create a row or retarget another SPK.
const revision={...f.current,fid_baru:f.changed[0].fid},number='118/BII-SP/11/2026';
for(const original of [f.current,f.old]){
 assert.equal(request(original,revision,'revisionPlan','BII',number).row,2);
 assert.equal(sandbox.writes.length,0);
 request(original,revision,'revisionCommit','BII',number);
 assert.equal(sandbox.writes.length,1);
 const updates=sandbox.writes[0].requests;
 assert.equal(updates.length,1);
 const u=updates[0].updateCells;
 assert.equal(u.start.rowIndex,1);assert.equal(u.start.columnIndex,4);
 assert.equal(u.fields,'note');assert.equal(u.rows[0].values[0].note,'BII12:'+f.current.sid+':'+f.changed[0].fid);
}
request(f.changed[0],revision,'revisionCommit','BII',number);
assert.equal(sandbox.writes.length,0);
for(const bad of [f.fresh,f.changed[1],f.changed[4]]){
 assert.throws(()=>request(bad,revision,'revisionCommit','BII',number));
 assert.equal(sandbox.writes.length,0);
}
assert.throws(()=>request(f.current,revision,'revisionCommit','BII','119/BII-SP/11/2026'));
assert.equal(sandbox.writes.length,0);
assert.throws(()=>request(f.changed[0],revision,'commit','BII',number));
assert.equal(sandbox.writes.length,0);
process.stdout.write('OK: dua format BII, AA, retry tanpa duplikasi, perubahan data ditolak, format catatan baru dipertahankan.');
'''
        payload=dict(script=Path(__file__).with_name('NomorSurat.gs').read_text(encoding='utf-8'),fixtures=fixtures)
        result=subprocess.run([shutil.which('node'),'-e',program],input=json.dumps(payload),capture_output=True,text=True,timeout=20)
        self.assertEqual(result.returncode,0,result.stderr)
        self.assertIn('OK:',result.stdout)


if __name__=='__main__':unittest.main(verbosity=2)
