'use strict';
const spkBii=(()=>{
 const by=id=>document.getElementById(id);
 const page=document.body.dataset.page==='spk';
 let rows=[],error='',log=[],generation=0;
 const param=new URLSearchParams(location.search);
 const allowed=window.BII_CONFIG.user.cvs;
 if(page&&allowed.includes(param.get('cv')))by('spkCV').value=param.get('cv');
 const company=()=>by('spkCV')?.value||by('cv')?.value||by('cvMark')?.textContent.trim()||'BII';
 const channel=window.BroadcastChannel&&new BroadcastChannel('spk');
 async function post(path,data){
  const r=await fetch(path.startsWith('/')?path:'/spk/'+path,{method:'POST',headers:{'X-BII':window.BII_TOKEN},body:JSON.stringify(data)});
  const answer=await r.json();
  if(!r.ok)throw Error(answer.error||'Pembaruan gagal.');
  return answer;
 }
 const text=value=>value.toLowerCase().replace(/[ø⌀]/g,' ').replace(/[^a-z0-9]+/g,' ').trim();
 const words=value=>text(value).split(/\s+/).filter(Boolean);
 const date=row=>row.tgl.split('-').reverse().join('-');
 const element=(tag,value,css)=>{
  const el=document.createElement(tag);el.textContent=value;if(css)el.className=css;return el;
 };
 async function load(){
  const current=++generation;
  try{
   const companies=page?[company()]:allowed;
   const lists=await Promise.all(companies.map(cv=>post('list',{cv})));
   if(current!==generation)return;
   log=lists[0].history;
   const data=lists.flatMap((list,i)=>list.rows.map(r=>({...r,cv:companies[i]})));
   rows=data.map(row=>({...row,search:text([row.spk,row.lokasi,row.nama,row.pengawas,row.id,date(row)].join(' '))}));
   error='';
  }catch(e){if(current===generation){rows=[];log=[];error='Daftar SPK tidak dapat dibaca. '+e.message;}}
 }
 const ready=load();
 function find(query,context=''){
  const terms=words(query),hints=words(context).filter(w=>w.length>2);
  const diameter=query.match(/(?:[ø⌀]\s*(\d+)|\b(\d+)\s*mm\b)/i);
  const number=diameter?.[1]||diameter?.[2];
  const prefix=text(query);
  const score=row=>hints.reduce((n,w)=>n+(row.search.includes(w)?(/^\d{6,}$/.test(w)?100:1):0),
   prefix&&text(row.spk).startsWith(prefix)?200:0);
  return rows.filter(row=>row.cv===company()&&terms.every(w=>row.search.includes(w))&&
   (!number||words(row.nama).includes(number))).sort((a,b)=>score(b)-score(a));
 }
 function description(row){
  const box=element('div','','spk-description');
  box.append(element('b',row.spk),element('small',date(row)),element('strong',row.nama),element('span',row.lokasi));
  return box;
 }
 if(page){
  ui.mode('spk');
  function render(){
   const matches=find(by('spkQuery').value).filter(r=>!by('supervisor').value||r.pengawas===by('supervisor').value);
   by('spkStatus').textContent=error||matches.length+' dari '+rows.length+' SPK '+company()+' · Belum DED';
   by('spkRows').replaceChildren();
   for(const row of matches){
    const item=element('article','','spk-row'),info=description(row),actions=element('div','','flex');
    info.append(element('small','Pengawas lapangan · '+(row.pengawas||'Belum diisi')));
    const rab=element('a','Buat RAB','link'),merge=element('a','Gabung PDF','link');
    const query='?spk='+encodeURIComponent(row.id)+(row.cv==='AA'?'&cv=AA':'');
    rab.href='/persiapan'+query+'#rab';
    merge.href='/'+query+'#gabung';
    actions.append(rab,merge);item.append(info,actions);by('spkRows').append(item);
    if(row.internal_id){
     rab.href='/persiapan?project='+row.internal_id+'#rab';
     rab.textContent='RAB';
     const letter=element('a','Buat surat','link');
     letter.href='/?project='+row.internal_id+'#excel';
     actions.insertBefore(letter,merge);
     const project=element('a','Buka pekerjaan','link');
     project.href='/pekerjaan?project='+row.internal_id;
     info.append(project);
     const open=element('button','Folder SPK');
     open.onclick=async()=>{
      try{await ui.openFolder('arsip/folder',{project:row.internal_id});}
      catch(e){by('spkNotice').hidden=false;by('spkNotice').textContent=e.message;}
     };
     actions.append(open);
    }
   }
  }
  async function refresh(pending){
   by('reloadSpk').disabled=true;await pending;
   const people=[...new Set(rows.map(r=>r.pengawas).filter(Boolean))].sort();
   by('supervisor').replaceChildren(new Option('Semua pengawas',''),...people.map(name=>new Option(name,name)));
   by('importEntries').replaceChildren(...log.map(r=>element('p',r.date+' · '+r.source+' · '+r.mode+' · '+summary(r))));
   if(!log.length)by('importEntries').textContent='Belum ada pembaruan.';
   render();by('reloadSpk').disabled=false;
  }
  const summary=c=>c.baru+' baru · '+c.ubah+' berubah · '+c.arsip+' diarsipkan · '+c.sama+' tetap · '+c.duplikat+' duplikat';
  const dialog=by('spkImport'),next=by('importNext'),full=by('fullList');
  let mode,preview;
  function reset(){
   preview=null;by('importBack').hidden=by('importReview').hidden=true;
   by('importInputs').hidden=false;by('importError').textContent='';
   next.disabled=false;next.textContent='Periksa daftar';
  }
  function select(kind){
   mode=kind;reset();
   for(const btn of dialog.querySelectorAll('[data-input]')){
    const active=btn.dataset.input===mode;
    by(btn.dataset.input+'Input').hidden=!active;
    btn.classList.toggle('primary',active);btn.setAttribute('aria-pressed',active);
   }
   by('importMode').hidden=mode==='one';full.checked=false;full.onchange();
  }
  full.onchange=()=>by('modeInfo').textContent=full.checked?
   'SPK '+company()+' yang tidak tercantum akan keluar dari daftar aktif, Pekerjaan, hitungan Dashboard, dan saran. Riwayat dan berkas tetap disimpan.':
   'Hanya tambah atau perbarui baris yang diinput. SPK lainnya tetap ada.';
  for(const btn of dialog.querySelectorAll('[data-input]'))btn.onclick=()=>select(btn.dataset.input);
  by('updateSpk').onclick=()=>{
   by('importTitle').textContent='Perbarui SPK · '+company();
   for(const input of dialog.querySelectorAll('input:not([type=checkbox]),textarea'))input.value='';
   select('csv');dialog.showModal();
  };
  by('importBack').onclick=reset;
  dialog.oncancel=e=>{if(by('importBack').disabled)e.preventDefault();};
  async function payload(){
   const d={cv:company(),complete:full.checked};
   if(mode==='one'){
    d.source='Input satu SPK';
    d.manual={spk:by('manualSpk').value,tgl:by('manualDate').value,nama:by('manualJob').value,
     lokasi:by('manualLocation').value,pengawas:by('manualSupervisor').value,id:by('manualId').value};
   }else if(mode==='paste'){
    d.source='Tempel tabel';d.content=by('spkPaste').value;
   }else{
    const f=by('spkCsv').files[0];if(!f)throw Error('Pilih file CSV terlebih dahulu.');
    if(f.size>8000000)throw Error('File terlalu besar. Gunakan ekspor CSV Belum DED.');
    d.source=f.name;d.content=await f.text();
   }
   return d;
  }
  function review(result){
   preview=result;by('importReview').hidden=by('importBack').hidden=false;by('importInputs').hidden=true;
   by('importTotals').textContent=result.cv+' · '+summary(result.counts);
   const diff=by('importDiff');diff.replaceChildren();
   const labels={baru:'Tambah',ubah:'Ubah',arsip:'Arsipkan'};
   const fields={tgl:'Tanggal',nama:'Pekerjaan',lokasi:'Lokasi',pengawas:'Pengawas',id:'ID SIGAP',verified:'Verifikasi',spk:'Nomor'};
   for(const {action,row,old} of result.changes){
    const item=element('article','',action==='arsip'?'archived':'');
    item.append(element('b',labels[action]+' · '+row.spk),element('div',row.nama+' · '+row.lokasi));
    if(action==='ubah'){
     if(!old.listed)item.append(element('small','Tampilkan kembali dari arsip'));
     for(const [k,title] of Object.entries(fields))if(old[k]!==row[k])
      item.append(element('small',title+' · '+(old[k]||'—')+' → '+(row[k]||'—')));
    }else item.append(element('small',[date(row),row.pengawas,row.id].filter(Boolean).join(' · ')));
    diff.append(item);
   }
   next.textContent=result.changes.length?'Simpan perubahan':'Tidak ada perubahan';
  }
  next.onclick=async()=>{
   next.disabled=true;by('importError').textContent='';by('importBack').disabled=true;
   by('importInputs').inert=true;dialog.querySelector('[data-close]').disabled=true;
   try{
    if(!preview)review(await post('preview',await payload()));
    else{
     const saved=await post('import',{cv:company(),token:preview.token});
     dialog.close();by('spkNotice').hidden=false;
     by('spkNotice').textContent='Tersimpan · '+summary(saved.counts)+(saved.warning?' · '+saved.warning:'');
     by('spkQuery').value='';channel?.postMessage(saved.cv);await refresh(load());
    }
   }catch(e){if(preview)reset();by('importError').textContent=e.message;}
   finally{
    next.disabled=!!preview&&!preview.changes.length;by('importBack').disabled=false;
    by('importInputs').inert=false;dialog.querySelector('[data-close]').disabled=false;
   }
  };
  by('spkCV').onchange=()=>{by('spkNotice').hidden=true;by('spkQuery').value='';refresh(load());};
  if(channel)channel.onmessage=()=>refresh(load());
  by('spkQuery').oninput=by('supervisor').onchange=render;
  by('reloadSpk').onclick=()=>refresh(load());
  refresh(ready);
  return;
 }

 const list=element('div','','spk-options');
 if(channel)channel.onmessage=()=>{close();load();};
 list.id='spkOptions';list.hidden=true;list.setAttribute('role','listbox');list.setAttribute('aria-label','SPK Belum DED');
 document.body.append(list);
 let field=null,active=-1;
 function close(){
  if(field){field.setAttribute('aria-expanded','false');field.removeAttribute('aria-activedescendant');}
  field=null;active=-1;list.hidden=true;list.replaceChildren();
 }
 function position(){
  if(!field)return;
  const r=field.getBoundingClientRect(),width=Math.min(Math.max(470,r.width),innerWidth-24);
  if(!r.height||r.bottom<0||r.top>=innerHeight){close();return;}
  const below=innerHeight-r.bottom,up=below<260&&r.top>below;
  Object.assign(list.style,{width:width+'px',left:Math.max(12,Math.min(r.left,innerWidth-width-12))+'px',
   maxHeight:Math.min(340,(up?r.top:below)-16)+'px',top:up?'auto':r.bottom+5+'px',bottom:up?innerHeight-r.top+5+'px':'auto'});
 }
 document.addEventListener('scroll',e=>{if(e.target!==list)position();},true);
 window.addEventListener('resize',position);
 list.onmousedown=e=>e.preventDefault();
 function bind(ids,enabled,choose,context=()=>''){
  for(const id of ids){
   const input=by(id);
   input.autocomplete='off';input.setAttribute('role','combobox');input.setAttribute('aria-autocomplete','list');
   input.setAttribute('aria-expanded','false');input.setAttribute('aria-controls',list.id);
   function open(){
    close();
    if(!enabled()||input.disabled||input.readOnly||document.activeElement!==input)return;
    const matches=find(input.value,context());
    if(!matches.length)return;
    field=input;
    list.append(element('div','SPK Belum DED · '+company(),'spk-caption'));
    for(const row of matches){
     const option=description(row);option.id='spk-'+row.id;option.setAttribute('role','option');option.setAttribute('aria-selected','false');
     option.onclick=()=>{close();if(enabled())choose(row,id);};
     list.append(option);
    }
    list.hidden=false;list.scrollTop=0;input.setAttribute('aria-expanded','true');position();
   }
   input.addEventListener('input',e=>{if(e.isTrusted)open();});
   input.addEventListener('focus',()=>{if(id==='spk'||id==='mergeLokasi')open();});
   input.addEventListener('click',()=>{if(field!==input)open();});
   input.addEventListener('blur',()=>{if(field===input)close();});
   input.addEventListener('keydown',e=>{
    if(e.isComposing)return;
    if(e.key==='Escape'){close();return;}
    if(e.key==='Enter'&&field===input&&active>=0){e.preventDefault();list.children[active+1].click();return;}
    if(!['ArrowDown','ArrowUp'].includes(e.key))return;
    if(field!==input)open();
    if(field!==input)return;
    e.preventDefault();
    const count=list.children.length-1;
    if(active>=0)list.children[active+1].setAttribute('aria-selected','false');
    active=e.key==='ArrowDown'?(active+1)%count:active<=0?count-1:active-1;
    const option=list.children[active+1];option.setAttribute('aria-selected','true');
    input.setAttribute('aria-activedescendant',option.id);option.scrollIntoView({block:'nearest'});
   });
   ready.then(()=>{if(document.activeElement===input)open();});
  }
 }
 return {bind,close,async selected(){
  const id=param.get('spk');
  if(!id)return;
  await ready;
  history.replaceState(null,'',location.pathname+location.hash);
  const row=rows.find(r=>r.id===id&&r.cv===(param.get('cv')||allowed[0]));
  if(!row)throw Error(error||'SPK tidak ditemukan. Periksa daftar terbaru.');
  return row;
 },async number(value){
  await ready;
  const matches=rows.filter(r=>r.spk===value&&r.cv===company());
  return matches.length===1?matches[0]:null;
 }};
})();
