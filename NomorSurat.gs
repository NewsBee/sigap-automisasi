/*
 * BII 1.2. Gunakan SATU proyek Apps Script privat untuk semua operator.
 * Aktifkan layanan Google Sheets API (Sheets v4).
 * Atur Script property BII_KEY ke kunci acak 64 digit heksadesimal.
 * Web app dijalankan sebagai pemilik. Tidak ada fungsi GET untuk menampilkan data.
 */
const BOOK_BII='__BOOK_BII__';
const TAB_BII=0;
const CV_LIST={
  BII:{nama:'CV. BARA INTAN INTERNUSA',prefix:'BII-SP'},
  AA:{nama:'CV. ABHINAYA ABADI',prefix:'AA-SP'}
};
function pilihCV_(kode){
  const k=kode==null||kode===''?'BII':String(kode).trim().toUpperCase();
  butuh_(Object.prototype.hasOwnProperty.call(CV_LIST,k),'Pilihan CV tidak dikenal.');
  return CV_LIST[k];
}
function butuh_(ok,pesan){ if(!ok) throw new Error('BII: '+pesan); }
function hex_(bytes){return bytes.map(b=>('0'+(b&255).toString(16)).slice(-2)).join('')}
function hmac_(key,raw){
  return hex_(Utilities.computeHmacSha256Signature(raw,key,Utilities.Charset.UTF_8));
}
function sama_(a,b){
  if(typeof b!=='string'||b.length!==a.length)return false;
  let selisih=0;
  for(let i=0;i<a.length;i++)selisih|=a.charCodeAt(i)^b.charCodeAt(i);
  return selisih===0;
}
function properti_(){
  const k=PropertiesService.getScriptProperties().getProperty('BII_KEY');
  butuh_(/^[a-f0-9]{64}$/.test(k||''),'Periksa properti skrip BII_KEY.');
  return k;
}
function normal_(s){return String(s).trim().replace(/\s+/g,' ').toLowerCase()}
function label_(s){return normal_(s).replace(/[^a-z0-9]/g,'')}
function cekData_(x){
  for(const k of ['tgl','undangan']){
    butuh_(typeof x[k]==='string'&&/^(19|20)\d\d-\d\d-\d\d$/.test(x[k]),'Periksa kedua tanggal.');
    const d=new Date(x[k]+'T00:00:00Z');
    butuh_(isFinite(+d)&&d.toISOString().slice(0,10)===x[k],'Tanggal tidak valid.');
  }
  for(const k of ['nama','lokasi','pemohon']){
    butuh_(typeof x[k]==='string' && x[k].length<=600 && !/[\x00-\x1f]/.test(x[k]) && (k==='pemohon'||x[k].trim()),'Periksa '+k+'.');
  }
  butuh_(/^[a-f0-9]{64}$/.test(x.sid)&&/^[a-f0-9]{64}$/.test(x.fid),'Identitas surat tidak lengkap.');
  const cv=pilihCV_(x.cv);
  if(x.fid_legacy!==undefined){
    butuh_(cv.prefix==='BII-SP' && typeof x.fid_legacy==='string' && /^[a-f0-9]{64}$/.test(x.fid_legacy),
      'Penanda kompatibilitas BII tidak valid.');
  }
}
function bacaTab_(){
  butuh_(typeof Sheets!=='undefined','Aktifkan layanan Google Sheets API di Apps Script.');
  const sheet=SpreadsheetApp.openById(BOOK_BII).getSheetById(TAB_BII);
  butuh_(sheet,'Tab register tidak ditemukan.');
  const n=sheet.getLastRow();
  butuh_(n>1,'Tab kosong. Periksa register.');
  const values=sheet.getRange(1,1,n,7).getDisplayValues();
  const notes=sheet.getRange(1,5,n,1).getNotes();
  const h=values.findIndex(r=>['no','tanggal','keterangan','lokasi','nomorsurat','namacv','namayangmengajukan'].every((t,i)=>label_(r[i])===t));
  butuh_(h>=0,'Judul kolom A–G berbeda dengan contoh. Tidak ada data yang ditulis.');
  return {sheet,values,notes,h};
}
function rencana_(reg,x,revisi=false){
  const cv=x?pilihCV_(x.cv):null;
  const {sheet,values,notes,h}=reg;
  let max=0,last=h,existing=null,similar='',seen=new Set();
  const periode=x?x.tgl.slice(5,7)+'/'+x.tgl.slice(0,4):'';
  for(let i=h+1;i<values.length;i++){
    const r=values[i],s=String(r[4]).trim(),m=s.match(/^(\d+)\/(BII-SP|AA-SP)\/(0?[1-9]|1[0-2])\/(\d{4})$/i);
    const mark=String(notes[i][0]||'').match(/^BII12:([a-f0-9]{64}):([a-f0-9]{64})$/);
    if(!m){
      butuh_(!mark&&!/(?:BII|AA)-SP/i.test(s),'Periksa nomor di E'+(i+1)+'.');
      continue;
    }
    const n=Number(m[1]);
    butuh_(Number.isSafeInteger(n)&&n>0&&!seen.has(n),'Nomor urut ganda atau tidak valid di E'+(i+1)+'.');
    seen.add(n);
    if(n>max){max=n;last=i}
    if(!x)continue;
    if(mark&&mark[1]===x.sid){
      // Read both BII formats; keep existing notes and write only x.fid for new records.
      const sameData=mark[2]===x.fid || (cv.prefix==='BII-SP' && typeof x.fid_legacy==='string' && mark[2]===x.fid_legacy)
        || (revisi && mark[2]===x.fid_baru);
      butuh_(!existing && sameData && m[2].toUpperCase()===cv.prefix && s.endsWith('/'+periode) &&
        normal_(r[2])===normal_(x.nama) && normal_(r[3])===normal_(x.lokasi) &&
        label_(r[5])===label_(cv.nama) && normal_(r[6])===normal_(x.pemohon),
        'SPK sudah dicatat, tetapi datanya berbeda. Periksa E'+(i+1)+' sebelum merevisi.');
      existing={nomor:s,row:i+1,existing:true};
    }
    if(!mark && normal_(r[2])===normal_(x.nama)&&normal_(r[3])===normal_(x.lokasi)
      && Number(m[3])===Number(x.tgl.slice(5,7))&&m[4]===x.tgl.slice(0,4))similar=s;
  }
  butuh_(max>0,'Belum ada nomor BII-SP atau AA-SP untuk dilanjutkan di kolom E.');
  if(!x)return {last:String(values[last][4]).trim(),tab:sheet.getName()};
  if(existing)return existing;
  butuh_(!revisi,'SPK lama tidak ditemukan. Tidak ada nomor baru yang dibuat.');
  butuh_(!similar,'Ada entri lama yang mirip ('+similar+'). Periksa register atau pilih Cetak ulang.');
  const row=last+2;
  butuh_(row<=sheet.getMaxRows(),'Tambahkan satu baris kosong di bawah register, kemudian ulangi.');
  const range=sheet.getRange(row,1,1,7);
  const a=sheet.getRange(row,1);
  const isiA=a.isBlank();
  butuh_(isiA||Number(a.getDisplayValue())===max+1,'Nomor di A'+row+' tidak sesuai urutan.');
  butuh_(!range.isPartOfMerge() && sheet.getRange(row,2,1,6).isBlank() && !sheet.getRange(row,5).getNote(),
         'Baris '+row+' terisi, memuat rumus, catatan nomor, atau sel gabungan. Periksa tanpa menimpa data.');
  const fmt=sheet.getRange(row,2).getNumberFormat();
  return {row,isiA,formatDate:!fmt||/^general$/i.test(fmt),n:max+1,nomor:(max+1)+'/'+cv.prefix+'/'+periode,existing:false};
}
function catat_(plan,x){
  // Nilai dan penanda percobaan ulang dikirim sebagai satu pembaruan atomik.
  const cv=pilihCV_(x.cv);
  const row=plan.row-1,col=plan.isiA?0:1;
  const serial=Date.parse(x.undangan+'T00:00:00Z')/86400000+25569;
  const strings=[x.nama,x.lokasi,plan.nomor,cv.nama,x.pemohon];
  const cells=[{userEnteredValue:{numberValue:serial}},...strings.map(v=>({userEnteredValue:{stringValue:v}}))];
  if(plan.isiA)cells.unshift({userEnteredValue:{numberValue:plan.n}});
  const upd=(c,values,fields)=>({updateCells:{start:{sheetId:TAB_BII,rowIndex:row,columnIndex:c},rows:[{values}],fields}});
  const requests=[
    upd(col,cells,'userEnteredValue'),
    upd(4,[{note:'BII12:'+x.sid+':'+x.fid}],'note')
  ];
  // Jangan mengganti format tanggal yang ditetapkan pengelola.
  if(plan.formatDate)requests.push(upd(1,[{userEnteredFormat:{numberFormat:{type:'DATE',pattern:'d mmmm yyyy'}}}],'userEnteredFormat.numberFormat'));
  Sheets.Spreadsheets.batchUpdate({requests},BOOK_BII);
}
function revisiRAB_(reg,q){
  const x=q.data;
  butuh_(typeof x.fid_baru==='string' && /^[a-f0-9]{64}$/.test(x.fid_baru),'Penanda RAB baru tidak valid.');
  // Cocokkan identitas, nomor dan penanda lama. Jika respons hilang, percobaan
  // ulang dengan penanda baru yang sama tidak perlu menulis untuk kedua kalinya.
  const plan=rencana_(reg,x,true);
  butuh_(plan.nomor===q.nomor,'Nomor surat di register berbeda. Periksa riwayat.');
  const cell=reg.sheet.getRange(plan.row,5);
  const prior=reg.notes[plan.row-1][0];
  const next='BII12:'+x.sid+':'+x.fid_baru;
  if(q.op==='revisionCommit' && prior!==next){
    butuh_(!cell.isPartOfMerge() && cell.getNote()===prior && cell.getDisplayValue().trim()===plan.nomor,
           'Register berubah. Periksa lagi nomor dan SPK.');
    // Hanya perbarui penanda validasi nominal. Nilai A–G tetap utuh.
    Sheets.Spreadsheets.batchUpdate({requests:[{updateCells:{
      start:{sheetId:TAB_BII,rowIndex:plan.row-1,columnIndex:4},
      rows:[{values:[{note:next}]}],fields:'note'
    }}]},BOOK_BII);
  }
  return plan;
}
function proses_(q){
  const revisi=['revisionPlan','revisionCommit'].includes(q.op);
  butuh_(revisi||['check','plan','commit'].includes(q.op),'Operasi tidak dikenal.');
  const x=q.op==='check'?null:q.data;
  if(revisi)butuh_(x && q.nomor,'Data revisi belum lengkap.');
  if(x)cekData_(x);
  const lock=LockService.getScriptLock();
  butuh_(lock.tryLock(20000),'Register sedang dipakai. Ulangi dengan data yang sama.');
  try{
    if(revisi)return revisiRAB_(bacaTab_(),q);
    const plan=rencana_(bacaTab_(),x);
    if(q.op==='check'){
      Sheets.Spreadsheets.get(BOOK_BII,{fields:'spreadsheetId'});
      return plan;
    }
    if(q.op!=='commit'||plan.existing)return plan;
    if(q.nomor!==plan.nomor)return {retry:true};
    catat_(plan,x);
    return {nomor:plan.nomor,row:plan.row,existing:false};
  }finally{lock.releaseLock()}
}
function kirim_(obj){return ContentService.createTextOutput(JSON.stringify(obj)).setMimeType(ContentService.MimeType.JSON)}
function doPost(e){
  let key,q;
  try{
    key=properti_();
    const b=e.postData.contents;
    if(b.length>16000)throw Error();
    const a=JSON.parse(b);
    if(typeof a.raw!=='string'||!sama_(hmac_(key,'req:'+a.raw),a.sig))throw Error();
    q=JSON.parse(a.raw);
    if(!Number.isFinite(q.ts)||Math.abs(Date.now()-q.ts)>300000||!/^[a-f0-9]{32}$/.test(q.id))throw Error();
  }catch(_){return kirim_({error:'AUTH'})}
  let result;
  try{result={ok:true,result:proses_(q)}}
  catch(err){const m=String(err.message||'');result={ok:false,error:m.startsWith('BII: ')?m.slice(5):'Google tidak dapat memproses register. Periksa izin editor, layanan Sheets dan riwayat Eksekusi.'}}
  const raw=JSON.stringify({id:q.id,tabId:TAB_BII,book:BOOK_BII,...result});
  return kirim_({raw,sig:hmac_(key,'res:'+raw)});
}
// Jalankan satu kali di editor untuk meminta izin dan menguji pembacaan tanpa menulis.
function ujiBII(){
  properti_();
  const info=proses_({op:'check'});
  console.log('Tab '+info.tab+' terbaca. Nomor terakhir '+info.last+'. Tidak ada baris yang ditambahkan.');
}
