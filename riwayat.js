'use strict';
ui.mode('history');
const $=id=>document.getElementById(id);
const features={gabung:'Gabung PDF',rab:'Editor RAB',paket:'Berkas pekerjaan',surat:'Surat penawaran',boq:'BOQ'};
const fileTypes={merged:'PDF gabungan',excel:'RAB Excel',draft:'Draf RAB',manifest:'Susunan berkas',job:'Pekerjaan',letter:'Surat penawaran',word:'Surat penawaran',boq:'BOQ'};
const icons={gabung:'merge',rab:'rab',paket:'folder',surat:'letter',boq:'master'};
Object.assign(fileTypes,{cad:'Desain asli',cadinfo:'Identitas desain'});
const filters=[
 ['all','Semua',()=>true],
 ['gabung','Gabung PDF',r=>r.feature==='gabung'||r.files.some(f=>f.kind==='merged')],
 ['rab','RAB',r=>r.feature==='rab'],
 ['paket','Berkas pekerjaan',r=>r.feature==='paket'],
 ['surat','Surat penawaran',r=>r.feature==='surat'],
 ['boq','BOQ',r=>r.files.some(f=>f.kind==='boq')],
 ['review','Perlu diperiksa',r=>!!r.reason]
];
const dateFormat=new Intl.DateTimeFormat('id-ID',{day:'numeric',month:'short',year:'numeric'});
const pageSize=20;
let records=[],active='all',limit=pageSize;
let selectedBatch=Number(new URLSearchParams(location.search).get('batch'))||0;
function element(tag,css,text){
 const el=document.createElement(tag);
 if(css)el.className=css;
 if(text)el.textContent=text;
 return el;
}
async function request(path,data){
 const response=await fetch(path,{method:'POST',headers:{'X-BII':window.BII_TOKEN,'Content-Type':'application/json'},body:JSON.stringify(data)});
 const result=await response.json();
 if(!response.ok)throw new Error(result.error||'Tidak dapat membaca riwayat.');
 return result;
}
function warning(text){
 $('historyWarning').hidden=!text;
 $('historyWarning').textContent=text;
}
function fileLink(record,file){
 const ext=file.name.split('.').pop().toLowerCase();
 const link=element('a','archive-file');
 link.href='/'+record.prefix+'/'+window.BII_TOKEN+'/'+[...record.folder.split('/'),file.name].map(encodeURIComponent).join('/');
 if(ext==='pdf'){link.target='_blank';link.rel='noopener';}
 else link.download=file.name;
 const label=fileTypes[file.kind];
 link.title=(ext==='pdf'?'Buka ':'Unduh ')+label+' · '+file.name;
 link.setAttribute('aria-label',link.title);
 const short=file.kind==='merged'?'Gabungan':file.kind==='letter'||file.kind==='word'?'Surat':'';
 link.append(element('b','ext-'+ext,ext.toUpperCase()),element('span','',short?short+' · '+file.name:file.name));
 return link;
}
function row(record,files){
 const el=element('article','archive-row');
 const badge=element('span','archive-icon kind-'+record.feature);badge.innerHTML=ui.icon(icons[record.feature]);
 const body=element('div','archive-content'),title=record.location||record.name||record.folder;
 const time=element('time','',dateFormat.format(new Date(record.date))+' · '+record.date.slice(11,16));
 time.dateTime=record.date;
 const meta=element('div','archive-meta');
 const draftOnly=record.files.length===1&&record.files[0].kind==='draft';
 const revised=/(?:^|\/)\d{8}_\d{6}_Revisi[ _]/.test(record.folder);
 meta.append(element('strong','',(revised?'Revisi · ':'')+(draftOnly?'Draf RAB':features[record.feature])),time);
 body.append(meta,element('h3','',title));
 const spk=record.spk&&!/^spk\b/i.test(record.spk)?'SPK '+record.spk:record.spk;
 const details=[record.name!==title?record.name:'',spk,record.number].filter(Boolean);
 if(details.length)body.append(element('small','',details.join(' · ')));
 if(record.reason)body.append(element('small','','Perlu diperiksa · '+record.reason));
 if(record.active)body.append(element('small','','RAB aktif'));
 const links=element('div','archive-links');
 for(const file of files)links.append(fileLink(record,file));
 if(record.batch){
  const archive=element('button','link',record.reason?'Folder pemeriksaan':'Folder SPK');
  archive.onclick=async()=>{
   try{await request('/arsip/folder',{batch:record.batch});}catch(e){warning(e.message);}
  };
  links.append(archive);
 }
 for(const file of record.files.filter(f=>f.kind==='merged')){
  const edit=element('a','link edit-combined','Edit gabungan');
  edit.href='/?'+new URLSearchParams({edit:record.folder,prefix:record.prefix,pdf:file.name})+'#excel';
  edit.title='Revisi '+file.name;
  links.append(edit);
 }
 body.append(links);
 const open=element('button','open-output');open.innerHTML=ui.icon('folder')+'Buka folder';open.title=record.path;
 open.onclick=async()=>{
  open.disabled=true;
  try{await request('/riwayat/folder',{prefix:record.prefix,folder:record.folder});}
  catch(error){open.title=error.message;path.open=true;status.textContent=error.message+' Salin lokasi folder di bawah ini.';}
  finally{open.disabled=false;}
 };
 const path=element('details','archive-path'),status=element('div','err');
 path.append(element('summary','','Lokasi folder'),status,element('span','',record.path));
 body.append(path);
 el.append(badge,body,open);
 return el;
}
function render(){
 const terms=$('historySearch').value.toLowerCase().trim().split(/\s+/).filter(Boolean);
 const format=$('historyFormat').value;
 const matches=[];
 for(const record of records){
  if(selectedBatch&&record.batch!==selectedBatch)continue;
  const files=record.files.filter(f=>!format||f.name.toLowerCase().endsWith('.'+format));
  if(!files.length)continue;
  const text=[record.name,record.location,record.number,record.spk,record.folder,record.date,record.reason,features[record.feature],
    ...files.map(f=>fileTypes[f.kind]+' '+f.name)].join(' ').toLowerCase();
  if(terms.every(term=>text.includes(term)))matches.push({record,files});
 }
 let filtered=[];
 for(const [key,,test] of filters){
  const button=$('filter-'+key),subset=matches.filter(m=>test({...m.record,files:m.files}));
  button.querySelector('span').textContent=subset.length;
  button.setAttribute('aria-pressed',String(key===active));
  if(key===active)filtered=subset;
 }
 if($('historySort').value==='old')filtered.reverse();
 const total=filtered.reduce((sum,m)=>sum+m.files.length,0);
 $('historyCount').textContent=(selectedBatch?'Dari dashboard · Versi '+selectedBatch+' · ':'')+filtered.length+' proses · '+total+' berkas';
 $('historyReset').hidden=!selectedBatch&&active==='all'&&!format&&!terms.length;
 $('historyRows').replaceChildren(...filtered.slice(0,limit).map(m=>row(m.record,m.files)));
 $('historyMore').hidden=filtered.length<=limit;
 $('historyEmpty').hidden=!!filtered.length;
 $('emptyTitle').textContent=records.length?'Tidak ada hasil yang cocok':'Belum ada berkas';
 $('emptyHint').textContent=records.length?'Coba kata kunci lain atau hapus filter.':'Hasil yang sudah disimpan akan muncul di sini.';
}
function update(){limit=pageSize;render();}
async function reload(){
 $('reloadHistory').disabled=true;warning('');$('historyCount').textContent='Membaca folder hasil…';
 try{
  const result=await request('/riwayat',{});
  $('openStorage').hidden=$('filter-review').hidden=!result.storage;
  records=result.records;warning(result.warnings.join('\n'));update();
 }catch(error){
  warning(error.message);$('historyCount').textContent='Riwayat gagal diperbarui.';
 }finally{$('reloadHistory').disabled=false;}
}
for(const [key,title] of filters){
 const button=element('button','',title);button.id='filter-'+key;button.append(element('span','','0'));
 if(key==='review')button.hidden=true;
 button.onclick=()=>{active=key;update();};$('historyFilters').append(button);
}
$('historySearch').oninput=update;
$('historyFormat').onchange=$('historySort').onchange=update;
$('historyReset').onclick=()=>{
 active='all';selectedBatch=0;history.replaceState(null,'','/riwayat');
 $('historySearch').value=$('historyFormat').value='';update();
};
$('historyMore').onclick=()=>{limit+=pageSize;render();};
$('openStorage').onclick=async()=>{
 try{await request('/arsip/folder',{});}catch(e){warning(e.message);}
};
$('reloadHistory').onclick=reload;
$('historySearch').value=new URLSearchParams(location.search).get('spk')||'';
reload();
