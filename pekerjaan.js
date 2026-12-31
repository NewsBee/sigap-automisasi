'use strict';
ui.mode('projects');
const role=window.BII_CONFIG.user.role,canWrite=['super','admin'].includes(role);
const $=id=>document.getElementById(id),token=window.BII_TOKEN;
const param=new URLSearchParams(location.search),project=param.get('project');
const edit='/persiapan?project='+encodeURIComponent(project);
const date=s=>s.slice(0,10).split('-').reverse().join('/');
const rupiah=n=>'Rp'+Number(n).toLocaleString('id-ID');
const fileUrl=doc=>'/dokumen/file/'+project+'/'+doc.id+'/'+encodeURIComponent(doc.name||doc.kind);
let rows=[],state,busy=false,limit=40,pendingSync=false;
function el(tag,text,css=''){
 const item=document.createElement(tag);item.textContent=text;item.className=css;return item;
}
function message(value){
 $('projectMessage').hidden=!value;$('projectMessage').textContent=value;
 if(value)$('projectMessage').scrollIntoView({block:'nearest'});
}
async function post(path,data={}){
 const r=await fetch('/'+path,{method:'POST',headers:{'X-BII':token},body:data instanceof File?data:JSON.stringify(data)});
 const result=await r.json();
 if(!r.ok)throw Error(result.error||'Gagal membuka data.');
 return result;
}
async function run(fn){
 if(busy)return;
 busy=true;message('');$('detail').inert=true;$('reload').disabled=true;
 try{await fn();}catch(e){message(e.message);}
 finally{busy=false;$('detail').inert=false;$('reload').disabled=false;syncList();}
}
function link(label,target,css='link'){
 if(typeof target==='function'){
  const btn=el('button',label,css);btn.onclick=target;return btn;
 }
 const a=el('a',label,css);
 if(typeof target==='string')a.href=target;
 else{
  a.href=fileUrl(target);a.title=target.name;
  if(/\.(pdf|png|jpe?g)$/i.test(target.name)){a.target='_blank';a.rel='noopener';}
  else a.download=target.name;
 }
 return a;
}
function filter(){
 const words=$('search').value.trim().toLowerCase().split(/\s+/),cv=$('companyFilter').value,status=$('stateFilter').value;
 const filtered=rows.filter(r=>(!cv||r.cv===cv)&&(!status||(status==='started'?r.total:r.step===status))
   &&words.every(w=>[r.spk,r.nama,r.lokasi,r.pengawas].join(' ').toLowerCase().includes(w)));
 $('total').textContent=filtered.length+' pekerjaan';
 $('projectRows').replaceChildren();
 for(const row of filtered.slice(0,limit)){
  const item=link('','/pekerjaan?project='+row.id,'work-row'),info=el('div','');
  info.append(el('small',row.cv+' · '+row.spk+' · '+date(row.tgl)),el('b',row.nama),el('span',row.lokasi));
  const steps={arsip:'Tinjau arsip',paket:'Siapkan berkas',rab:row.pending?'Lanjutkan draf RAB':'Lengkapi RAB',surat:'Buat surat',gabung:'Gabungkan PDF',lihat:'Periksa gabungan',siap:'Siap input',selesai:'Input dicatat'};
  const badge=el('span',steps[row.step],'work-badge '+(row.step==='selesai'?'ready':row.pending?'review':''));
  item.append(info,badge,el('span','›','work-arrow'));$('projectRows').append(item);
 }
 if(!filtered.length)$('projectRows').append(el('p','Tidak ada pekerjaan yang cocok. Periksa filter atau perbarui daftar SPK.','hint'));
 $('more').hidden=filtered.length<=limit;
}
for(const id of ['search','stateFilter','companyFilter'])$(id).oninput=()=>{limit=40;filter();};
$('more').onclick=()=>{limit+=40;filter();};
const doc=(batch,kind)=>batch?.docs.find(d=>d.kind===kind);
const batch=id=>state.batches.find(b=>b.id===id);
function download(doc){
 const a=link('Unduh PDF',doc);a.removeAttribute('target');a.download=doc.name;return a;
}
const label={job:'Pekerjaan.pdf',draft:'Draf RAB',manifest:'Susunan berkas',boq:'BOQ',word:'Surat Word',
 letter:'Surat PDF',merged:'Gabungan',excel:'RAB Excel',cad:'Desain asli',cadinfo:'Identitas desain'};
function stage(title,description,status,css,actions){
 const row=el('div','','work-stage'),info=el('div',''),buttons=el('div','','flex');
 info.append(el('b',title),el('small',description));
 buttons.append(...actions.filter(Boolean));
 row.append(info,el('span',status,'work-badge '+css),buttons);$('stages').append(row);
}
const combine=()=>run(async()=>{
 if(!confirm('Gabungkan Pekerjaan.pdf, surat dan BOQ untuk '+state.row.spk+' di '+state.row.lokasi+'?'))return;
 message('Menyiapkan gabungan…');
 const result=await post('pekerjaan/gabung',{project,stamp:state.stamp});
 await refresh();message(['Gabungan tersimpan.',...result.notice].join(' '));
});
const reuse=b=>run(async()=>{
 if(!confirm('Gunakan bagian Pekerjaan dari gabungan versi '+b.date+' untuk '+state.row.spk+'?\n\nPDF pekerjaan akan disimpan sebagai versi baru. Surat dan BOQ lama tetap di arsip.'))return;
 const result=await post('pekerjaan/ambil',{project,stamp:state.stamp,batch:b.id});
 await refresh();message(['Bagian pekerjaan tersimpan.',...(result.notice||[])].join(' '));
});
const recordInput=()=>run(async()=>{
 const recorded=!state.recorded;
 const action=recorded?'Saya sudah memeriksa di SIGAP bahwa PDF gabungan ini berhasil diinput.':'Batalkan catatan lokal untuk versi ini?';
 if(!confirm(action+'\n\n'+state.row.spk+'\n'+state.row.lokasi+'\nVersi '+batch(state.merged).date+'\n\nHanya catatan lokal yang berubah. Tidak ada pengiriman ke SIGAP.'))return;
 await post('pekerjaan/input',{project,stamp:state.stamp,batch:state.merged,recorded});
 await refresh();message(recorded?'Catatan input tersimpan untuk versi ini.':'Catatan input dibatalkan.');
});
async function reviewVersion(revoke=false){
 const dialog=$('approvalDialog'),body=$('approvalReport'),approve=$('approve');
 $('approvalTitle').textContent=revoke?'Batalkan persetujuan':'Pemeriksaan PDF gabungan';
 $('approvalError').textContent='';$('checked').checked=false;$('approvalReason').value='';
 $('approvalCheck').hidden=$('approvalLabel').hidden=approve.hidden=true;
 body.replaceChildren(el('p',state.row.spk+' · '+state.row.lokasi),link('Buka PDF gabungan',doc(batch(state.merged),'merged')));
 dialog.showModal();
 try{
  let required=revoke;
  if(!revoke){
   const loading=el('p','Memeriksa dokumen…');body.append(loading);
   const report=await post('pekerjaan/validasi',{project,stamp:state.stamp});
   loading.remove();body.append(el('p',report.totals,'sum'));
   body.scrollTop=0;
   for(const [key,title,css] of [['errors','Harus diperbaiki','err'],['warnings','Perlu konfirmasi','warn'],['changes','Perubahan RAB','hint'],['checks','Pemeriksaan selesai','hint']]){
    if(!report[key].length)continue;
    const group=el('div','',css);group.append(el('b',title));
    for(const t of report[key])group.append(el('p',t));
    body.append(group);
   }
   if(report.errors.length)return;
   required=!!report.warnings.length;
  }
  $('approvalCheck').hidden=revoke;$('approvalLabel').hidden=approve.hidden=false;
  $('reasonLabel').textContent=revoke?'Alasan pembatalan':required?'Alasan untuk mengonfirmasi peringatan':'Catatan (opsional)';
  approve.textContent=revoke?'Batalkan persetujuan':'Setujui versi ini';
  approve.onclick=async()=>{
   approve.disabled=true;
   try{
    await post('pekerjaan/setujui',{project,stamp:state.stamp,batch:state.merged,approved:!revoke,reason:$('approvalReason').value,checked:$('checked').checked});
    dialog.close();await refresh();message(revoke?'Persetujuan dibatalkan.':'Versi ini disetujui. Belum ada pengiriman ke SIGAP.');
   }catch(e){$('approvalError').textContent=e.message;}finally{approve.disabled=false;}
  };
 }catch(e){$('approvalError').textContent=e.message;}
}
function render(){
 const r=state.row,active=batch(state.active),job=batch(state.job),letter=batch(state.letter),merged=batch(state.merged);
 const ready=state.ready,signed=state.signed,done=state.complete;
 const cad=state.batches.find(b=>!b.reason&&doc(b,'cad'));
 const letterUrl='/?project='+project+'#excel';
 const steps={
  arsip:['Tinjau gabungan lama','Periksa isinya. Jika sesuai, pilih Ambil pekerjaan pada baris PDF gabungan.','Lihat arsip',doc(merged,'merged')],
  paket:['Siapkan berkas lapangan','Susun desain, dokumentasi dan bon, atau gunakan PDF yang sudah jadi.',state.unfinished?'Lanjutkan berkas':'Siapkan berkas',edit+'#paket'],
  rab:['Lengkapi rincian biaya','Simpan Excel dan BOQ untuk menggunakan RAB ini di surat penawaran.',state.edit?'Lanjutkan RAB':'Buat RAB',edit+'#rab'],
  surat:['Siapkan surat penawaran','RAB aktif dan PDF pekerjaan akan dimuat bersama identitas SPK.','Buat surat',letterUrl],
  gabung:['Gabungkan dokumen','Pekerjaan, surat dan BOQ versi terbaru tersedia.','Gabungkan PDF',combine],
  lihat:['Periksa PDF gabungan','Periksa seluruh halaman dan nominal sebelum input ke SIGAP.','Periksa & setujui',()=>reviewVersion()],
  siap:['Siap input SIGAP','Disetujui oleh '+merged?.reviewer+' · '+merged?.approved_at,'Buka gabungan',doc(merged,'merged')],
  selesai:['Input dicatat oleh admin','Catatan lokal untuk gabungan versi '+(merged?.date||''),'Buka gabungan',doc(merged,'merged')]
 };
 $('backList').hidden=false;$('detail').hidden=false;$('history').href='/riwayat?spk='+encodeURIComponent(r.spk);
 $('pageTitle').textContent='Detail pekerjaan';$('subtitle').textContent='Berkas dan progres untuk satu SPK';
 document.title=r.spk+' · Pekerjaan';
 for(const [key,value] of Object.entries({companyBadge:r.cv,number:r.spk,listed:'Daftar SIGAP · '+r.status,
   jobName:r.nama,location:r.lokasi,issued:date(r.tgl),supervisor:r.pengawas||'Belum diisi',amount:active?rupiah(active.amount):'Belum tersedia'}))$(key).textContent=value;
 if(role==='designer'){
  $('primary').replaceChildren(link('Unggah desain',()=>upload(false,true)));
  $('nextTitle').textContent='Desain pekerjaan';$('nextNote').textContent='Unggah PDF atau gambar untuk admin. Berkas CAD disimpan terpisah.';
  $('amount').parentElement.hidden=$('readyJob').hidden=$('history').hidden=true;
  $('stages').replaceChildren();stage('Desain asli','DWG atau DXF',cad?'Tersimpan':'Belum ada','',[link('Simpan CAD',()=>upload(true))]);
  $('versions').replaceChildren();
  for(const b of state.batches){
   const box=el('div',b.date,'work-version flex');for(const d of b.docs)box.append(link(d.name,d));$('versions').append(box);
  }
  return;
 }
 const [title,note,cta,target]=steps[state.step];
 $('nextTitle').textContent=title;$('nextNote').textContent=note;
 $('primary').replaceChildren(...(canWrite?[link(cta,target,'link primary')]:[]));
 if(state.followup)$('nextNote').append(el('p','Versi lama sudah dicatat di SIGAP. Periksa tindak lanjut sebelum input ulang.','warn'));
 $('stages').replaceChildren();
 for(const [kind,title] of Object.entries({desain:'Desain',dokumentasi:'Dokumentasi',bon:'Bon'})){
  const count=state.counts[kind],design=kind==='desain';
  const text=design?(cad?doc(cad,'cad').name:'PDF atau gambar hasil desain'):kind==='bon'?'Bukti barang dan material':'Foto, judul dan subjudul';
  stage(title,text,count?count+' berkas':design&&cad?'CAD tersimpan':job&&!state.package?'PDF jadi':job?'Tidak disertakan':'Belum ada',
   count||design&&cad?'ready':'',[design&&cad&&link('Unduh',doc(cad,'cad')),design&&link(cad?'Ganti CAD':'Simpan CAD',()=>upload(true)),
    link(count?'Edit':'Tambah',edit+'&bagian='+kind+'#paket')]);
 }
 stage('Berkas pekerjaan',state.unfinished?'Susunan terbaru belum dibuat menjadi PDF':job?'Pekerjaan.pdf':'Buat dari sumber atau gunakan PDF jadi',
       job?'Tersedia':state.unfinished?'Draf':'Belum dibuat',job?'ready':state.unfinished?'review':'',
       [job&&link('Lihat',doc(job,'job')),link(state.package?'Edit susunan':'Susun',edit+'#paket')]);
 stage('RAB',state.pending?'Selesaikan draf untuk memperbarui RAB aktif':active?'Disimpan '+date(active.date):'Mulai dari bagian A atau impor Excel',
       state.pending?'Draf':ready?'Aktif':'Belum aktif',state.pending?'review':ready?'ready':'',
       [doc(active,'excel')&&link('Excel',doc(active,'excel')),doc(active,'boq')&&link('BOQ',doc(active,'boq')),link(state.ready?'Revisi RAB':state.edit?'Lanjutkan':'Buat RAB',edit+'#rab')]);
 stage('Surat penawaran',letter?.number||'Nomor surat mengikuti register Google Sheets',signed?'Tersedia':letter?'Versi lama':'Belum dibuat',
       signed?'ready':letter?'review':'',[letter&&link(signed?'Lihat':'Lihat arsip',doc(letter,'letter')),
       ready&&link(signed?'Buka surat':'Buat surat',letterUrl)]);
 stage('PDF gabungan','Pekerjaan, surat penawaran dan BOQ',done?'Tersedia':merged?'Versi lama':'Belum dibuat',
       done?'ready':merged?'review':'',[merged&&link(done?'Pratinjau':'Lihat arsip',doc(merged,'merged')),
       done&&download(doc(merged,'merged')),
       !job&&merged&&!state.unfinished&&link('Ambil pekerjaan',()=>reuse(merged)),
       !done&&signed&&job&&link('Gabungkan',combine)]);
 stage('Persetujuan',state.approved?'Oleh '+merged.reviewer+' · '+merged.approved_at:'Periksa alamat, item, dan nominal sesuai SPK.',
       state.approved?'Disetujui':done?'Perlu dicek':'Menunggu',state.approved?'ready':'',
       [done&&!state.recorded&&link(state.approved?'Batalkan persetujuan':'Periksa & setujui',()=>reviewVersion(state.approved))]);
 stage('Input SIGAP',state.recorded?'Dicatat secara lokal pada '+merged.checked_at:state.approved?'Periksa di SIGAP sebelum mencatat hasilnya di sini.':'Perlu persetujuan PDF gabungan terbaru.',
       state.recorded?'Input dicatat':state.approved?'Siap input':'Menunggu',state.recorded?'ready':'',
       [(state.approved||state.recorded)&&link(state.recorded?'Batalkan catatan':'Catat sudah diinput',recordInput)]);
 $('versions').replaceChildren();
 for(const b of state.batches){
  const box=el('details','','work-version');
  const heading=b.reason?'Perlu diperiksa':doc(b,'merged')?'PDF gabungan':doc(b,'letter')?'Surat penawaran':doc(b,'cad')?'Desain asli':
    doc(b,'manifest')?(doc(b,'job')?'Berkas pekerjaan':'Draf berkas'):doc(b,'excel')?'RAB':doc(b,'draft')?'Draf RAB':'BOQ';
  box.append(el('summary',[date(b.date)+' '+b.date.slice(11,16),heading,b.number,b.active?'RAB aktif':'',b.registered?'Register tercatat':''].filter(Boolean).join(' · ')));
  if(b.reason)box.append(el('p',b.reason,'warn'));
  if(b.author)box.append(el('p','Versi '+b.id+' · '+b.author+(b.previous?' · Dari versi '+b.previous:'')+(b.revision_reason?' · '+b.revision_reason:''),'hint'));
  if(b.reviewer)box.append(el('p',(b.approved?'Disetujui':'Persetujuan dibatalkan')+' oleh '+b.reviewer+' · '+b.approved_at+' · '+b.note,'hint'));
  if(b.recorded)box.append(el('p','Input versi ini dicatat oleh admin pada '+b.checked_at+'.','hint'));
  const files=el('div','','flex');
  for(const d of b.docs)files.append(link(label[d.kind]||d.name,d));
  if(!b.reason&&doc(b,'merged')&&!doc(b,'job'))files.append(link('Ambil pekerjaan',()=>reuse(b)));
  if(!b.reason&&doc(b,'draft'))files.append(link('Buka di editor RAB',edit+'&versi='+b.id+'#rab'));
  if(!b.reason&&doc(b,'manifest')&&b.docs.some(d=>['desain','dokumentasi','bon'].includes(d.kind)))
   files.append(link('Buka susunan ini',edit+'&versi='+b.id+'#paket'));
  box.append(files);$('versions').append(box);
 }
 if(!state.batches.length)$('versions').append(el('p','Versi akan muncul setelah berkas pertama disimpan.','hint'));
}
function upload(cad,design=false){
 $('uploadTitle').textContent=cad?'Simpan desain asli':design?'Unggah desain':'Gunakan PDF pekerjaan jadi';
 $('uploadInfo').textContent=state.row.spk+' · '+state.row.lokasi+'. '+(cad?'DWG atau DXF disimpan sebagai arsip. Sertakan hasil ekspor PDF untuk menyusun berkas.':'Pastikan PDF sesuai SPK. Versi sebelumnya tetap ada di riwayat.');
 $('upload').value='';$('upload').accept=cad?'.dwg,.dxf':'.pdf';$('uploadError').textContent='';
 if(design){$('upload').accept='.pdf,.jpg,.jpeg,.png';$('uploadInfo').textContent='Desain ini menggantikan desain di draf paket. Dokumentasi dan bon dalam susunan dipertahankan. Admin perlu membuat ulang PDF.';}
 const dialog=$('uploadDialog');
 $('saveUpload').onclick=async()=>{
  const f=$('upload').files[0];if(!f){$('uploadError').textContent='Pilih berkas terlebih dahulu.';return;}
  dialog.inert=true;
  try{
   const ext=f.name.split('.').pop().toLowerCase();
   if(!$('upload').accept.split(',').includes('.'+ext))throw Error('Format berkas tidak sesuai.');
   const saved=await post('upload/'+ext,f);
   const result=await post(cad?'pekerjaan/cad':design?'pekerjaan/desain':'paket/ready',{project,stamp:state.stamp,file:saved.id,name:f.name});
   dialog.close();await refresh();message(['Versi baru tersimpan.',...(result.notice||[])].join(' '));
  }catch(e){if(dialog.open)$('uploadError').textContent=e.message;else message(e.message);}
  finally{dialog.inert=false;}
 };
 dialog.showModal();
}
$('readyJob').onclick=()=>upload(false);
$('openFolder').onclick=()=>run(()=>ui.openFolder('arsip/folder',{project}));
async function refresh(){
 if(project){
  state=await post('pekerjaan/detail',{project});
  if(state.archived){
   $('detail').hidden=true;$('backList').hidden=false;
   message('SPK ini sudah tidak ada di daftar Belum DED. Berkas dan riwayatnya tetap tersimpan.');
   return;
  }
  render();
 }
 else{rows=(await post('pekerjaan/list')).rows;$('projectList').hidden=false;filter();}
}
$('reload').onclick=()=>run(refresh);
function syncList(){
 if(!pendingSync||busy||document.querySelector('dialog[open]'))return;
 pendingSync=false;
 run(refresh);
}
ui.onSpkChange(()=>{pendingSync=true;syncList();});
document.addEventListener('close',syncList,true);
run(refresh);
