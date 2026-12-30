'use strict';
ui.mode('dashboard');
const $=id=>document.getElementById(id),user=window.BII_CONFIG.user;
const labels={arsip:'Tinjau arsip',paket:'Siapkan berkas',rab:'Lengkapi RAB',surat:'Buat surat',gabung:'Gabungkan PDF',lihat:'Periksa & setujui',siap:'Siap input',selesai:'Input dicatat'};
const filters={all:'SPK Belum DED',work:'Dalam proses',lihat:'Perlu persetujuan',siap:'Siap input',selesai:'Input dicatat',follow:'Perlu tindak lanjut',issues:'Berkas perlu diperiksa',...labels};
let data,rows=[],issues=[],filter='all',limit=10;
function el(k,text,css=''){const e=document.createElement(k);e.textContent=text;e.className=css;return e;}
function matches(r,k){return k==='all'||(k==='work'?!['siap','lihat','selesai'].includes(r.step):k==='follow'?r.followup:r.step===k);}
function select(key){
 filter=key;limit=10;$('query').value='';render();$('listCard').scrollIntoView({block:'start',behavior:'smooth'});
}
function metric(k,n,css){
 const btn=el('button','',css);btn.setAttribute('aria-pressed',filter===k);btn.onclick=()=>select(k);
 btn.append(el('span',filters[k]),el('strong',n));return btn;
}
function render(){
 const cv=$('dashboardCV').value;
 rows=data.rows.filter(r=>!cv||r.cv===cv);issues=data.issues.filter(r=>!cv||r.cv===cv);
 $('metrics').replaceChildren(...['all','work','lihat','siap','selesai'].map(k=>metric(k,rows.filter(r=>matches(r,k)).length,'dash-stat metric-'+k)));
 $('breakdown').replaceChildren();
 for(const [key,title] of Object.entries(labels)){
  const n=rows.filter(r=>r.step===key).length;
  const btn=el('button','','dash-bar');btn.onclick=()=>select(key);btn.setAttribute('aria-pressed',filter===key);
  const track=el('span',''),fill=el('i','');fill.style.width=(100*n/(rows.length||1))+'%';track.append(fill);
  btn.append(el('b',title),track,el('strong',n));$('breakdown').append(btn);
 }
 $('attention').replaceChildren(metric('follow',rows.filter(r=>r.followup).length,'attention-line'));
 if(user.role!=='designer')$('attention').append(metric('issues',issues.length,'attention-line'));
 $('attention').append(el('p','Tindak lanjut menandai SPK dengan versi sebelumnya yang sudah dicatat di SIGAP.','hint'));
 const recent=data.recent.filter(a=>!cv||a.cv===cv).slice(0,8);
 $('recent').replaceChildren();
 for(const a of recent){
  const row=el(a.project?'a':'div','','activity-line');
  if(a.project)row.href='/pekerjaan?project='+a.project;
  row.append(el('b',a.action+' · '+a.name),el('small',a.detail),el('small',a.date));$('recent').append(row);
 }
 if(!recent.length)$('recent').append(el('p','Belum ada aktivitas yang tercatat.','hint'));
 showRows();
}
function showRows(){
 const words=$('query').value.toLowerCase().trim().split(/\s+/);
 const review=filter==='issues';
 const result=(review?issues:rows.filter(r=>matches(r,filter))).filter(r=>words.every(w=>[r.cv,r.nama,r.spk,r.lokasi,r.location,r.reason,r.pengawas].join(' ').toLowerCase().includes(w)));
 $('resultsTitle').textContent=filters[filter]+' · '+result.length;$('results').replaceChildren();
 for(const r of result.slice(0,limit)){
  const a=el('a','','dash-item');a.href=review?'/riwayat?batch='+r.batch:'/pekerjaan?project='+r.id;
  const info=el('div','');info.append(el('small',[r.cv,r.spk].filter(Boolean).join(' · ')),el('b',r.nama||r.location||'Periksa identitas dokumen'),el('small',r.reason||r.lokasi));
  a.append(info);
  if(!review)a.append(el('span',labels[r.step],'work-badge '+(r.step==='selesai'||r.step==='siap'?'ready':r.step==='lihat'?'review':'')));
  $('results').append(a);
 }
 if(!result.length)$('results').append(el('p','Tidak ada data untuk pilihan ini.','hint'));
 $('more').hidden=result.length<=limit;
}
let pendingSync=false;
async function refresh(background=false){
 if($('refresh').disabled){pendingSync=true;return;}
 $('refresh').disabled=true;
 try{
  const r=await fetch('/dashboard',{method:'POST',headers:{'X-BII':window.BII_TOKEN,'X-BII-Poll':background===true?'1':'0'},body:'{}'});
  const x=await r.json();if(!r.ok)throw Error(x.error);data=x;render();
  $('updated').textContent='Diperbarui '+new Date().toLocaleTimeString('id-ID')+' · '+user.name;
 }catch(e){$('updated').textContent=e.message;}finally{
  $('refresh').disabled=false;
  if(pendingSync){pendingSync=false;refresh(true);}
 }
}
$('dashboardCV').onchange=()=>{limit=10;if(data)render();};
$('query').oninput=()=>{limit=10;showRows();};
$('more').onclick=()=>{limit+=10;showRows();};
ui.onSpkChange(()=>refresh(true));
$('refresh').onclick=refresh;refresh();
setInterval(()=>{if(!document.hidden)refresh(true);},60000);
