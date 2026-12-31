'use strict';
const $=id=>document.getElementById(id), token=window.BII_TOKEN;
const query=new URLSearchParams(location.search),project=query.get('project');
const projectURL='/pekerjaan?project='+encodeURIComponent(project);
let context=null;
let draft=null,templateFile='',sheets=[],catalog=null,entries=[],rabSaved=null,packageSaved=null;
let rabSnapshot='',packageSnapshot='',dirty=false,revision=0,timer,busy=false;
const categories={desain:'Desain',dokumentasi:'Dokumentasi pekerjaan',bon:'Bon / bukti barang'};
const money=value=>'Rp'+Number(value).toLocaleString('id-ID',{maximumFractionDigits:2});
const uiNumber=value=>String(value??'').replace(/^!/,'').replace('.',',');
function apiNumber(value){const s=value.trim();return !s?'':/^\d+(?:,\d{1,8})?$/.test(s)?s.replace(',','.'):'!'+s;}
function message(text=''){$('message').textContent=text;}
async function post(path,body){
 const save=project&&['rab/draft','rab/save','paket/draft','paket/save'].includes(path);
 if(save){
  if(!context)throw Error('Buka kembali pekerjaan dari daftar SPK.');
  body={...body,project,stamp:context.stamp};
 }
 const response=await fetch('/'+path,{method:'POST',headers:{'X-BII':token,...ui.workbookHeaders(body,$('cv').value)},body:body instanceof File?body:JSON.stringify(body)});
 if(response.ok&&response.headers.get('Content-Type')==='application/pdf')return response.blob();
 const data=await response.json();if(!response.ok)throw Error(data.error||'Proses gagal.');
 ui.rememberWorkbook(body,$('cv').value,data);
 if(data.needsReview)return post(path,{...body,...await ui.confirmReview(data)});
 if(save){context.stamp=data.stamp;context.ready=data.ready;}
 return data;
}
async function run(fn){
 if(busy)return;busy=true;document.querySelectorAll('button,input,select,textarea').forEach(el=>el.disabled=true);message('Sedang memproses…');
 try{await fn();message();}catch(e){message(e.message);}finally{busy=false;document.querySelectorAll('button,input,select,textarea').forEach(el=>el.disabled=false);}
}
function identity(){return Object.fromEntries(['nama','lokasi','cv','spk'].map(id=>[id,$(id).value.trim()]));}
function currentDraft(){if(!draft)throw Error('Pilih template RAB terlebih dahulu.');return {...draft,...identity()};}
const isDocPhoto=e=>e.category==='dokumentasi'&&!e.file.endsWith('.pdf');
const defaultSizes={caption_size:12,subtitle_size:9};
const docSizes={...defaultSizes};
function packageData(){
 return {...identity(),entries:entries.map(({url,...entry})=>isDocPhoto(entry)?{...docSizes,subtitle:'',...entry}:entry)};
}
function touch(){dirty=true;rabSaved=null;$('rabResult').hidden=true;queueCalculation();updateHandoff();}
function touchPackage(){dirty=true;packageSaved=null;$('packageResult').hidden=true;$('packagePreview').hidden=true;updateHandoff();}
function updateHandoff(){
 if(project){
  const saveFirst=draft&&(dirty||!context?.ready);
  const ready=context?.ready&&!dirty;
  $('continue').textContent=saveFirst?'Simpan RAB & lanjut ke surat':ready?'Lanjut ke surat penawaran':'Kembali ke pekerjaan';
  $('handoffHint').textContent=saveFirst?'Excel dan BOQ akan disimpan lalu dimuat bersama PDF pekerjaan yang tersedia.':dirty?'Simpan perubahan sebelum melanjutkan.':ready?'RAB aktif akan dimuat bersama PDF pekerjaan yang tersedia.':'Lihat tahap berikutnya dan versi yang sudah tersimpan di halaman pekerjaan.';
  return;
 }
 $('handoffHint').textContent=rabSaved?(packageSaved?'RAB dan Pekerjaan.pdf siap dimuat ke halaman surat.':entries.length?'RAB tersimpan. Buat ulang Pekerjaan.pdf setelah perubahan sebelum melanjutkan.':'RAB siap dimuat. PDF pekerjaan dapat ditambahkan pada halaman surat.'):'Simpan Excel & BOQ PDF setelah perubahan terakhir untuk melanjutkan ke surat.';
}
function tab(name){
 spkBii.close();
 closeSuggestions();
 ui.mode(name);
 for(const [id,key] of [['Rab','rab'],['Paket','paket'],['Master','master']]){
  $(key+'Panel').hidden=name!==key;$('tab'+id).classList.toggle('active',name===key);
 }
 $('identity').hidden=$('handoff').hidden=name==='master';
 history.replaceState(null,'','#'+(name==='rab'&&!$('editBox').hidden?'edit':name));
 if(name==='master')run(refreshMaster);
 if(!project&&name==='rab'&&!draft&&$('editBox').hidden)run(startRab);
}
for(const [id,key] of [['tabRab','rab'],['tabPaket','paket'],['tabMaster','master']]){
 if(project){
  if(key!=='master')$(id).href='/persiapan?project='+encodeURIComponent(project)+'#'+key;
 }else $(id).onclick=e=>{e.preventDefault();if(!busy){tab(key);window.scrollTo(0,0);}};
}
$('editRab').onclick=()=>{$('editBox').hidden=!$('editBox').hidden;if(!$('editBox').hidden&&!templateFile)reuseWorkbook();history.replaceState(null,'',$('editBox').hidden?'#rab':'#edit');};
async function startRab(reset=false){
 const value=await post('rab/new',{});
 await useDraft(value,false,true,reset);
 $('editBox').hidden=true;history.replaceState(null,'','#rab');
 if(!reset){
  const row=await spkBii.selected();
  if(row)selectBii(row);
 }
}
$('newRab').onclick=()=>run(async()=>{
 if(draft&&!confirm(project?'Mulai RAB baru untuk SPK ini? Perubahan yang belum disimpan akan hilang.':'Mulai RAB baru dan kosongkan identitas serta daftar berkas saat ini? Simpan dulu perubahan yang masih diperlukan.'))return;
 await startRab(!!draft);
 if(project)touch();
});
function clearPackage(){
 Object.assign(docSizes,defaultSizes);
 entries.forEach(e=>URL.revokeObjectURL(e.url));entries=[];renderEntries();touchPackage();
}
for(const id of ['nama','lokasi','cv','spk'])$(id).addEventListener('input',()=>{touch();touchPackage();});
function selectBii(row){
 $('cv').value=row.cv;
 for(const id of ['nama','lokasi','spk'])$(id).value=row[id];
 touch();touchPackage();
}
if(!project)spkBii.bind(['spk','nama','lokasi'],()=>true,selectBii,()=>$('lokasi').value+' '+$('nama').value);
function filterSheets(){
 const current=$('sheet').value,query=$('sheetSearch').value.toLocaleLowerCase();
 const visible=sheets.filter(s=>s.toLocaleLowerCase().includes(query));
 $('sheet').replaceChildren(new Option('Pilih tab pekerjaan…',''),...visible.map(s=>new Option(s,s)));
 if(visible.includes(current))$('sheet').value=current;
 else if(visible.length===1)$('sheet').value=visible[0];
}
$('sheetSearch').oninput=filterSheets;
function reuseWorkbook(){
 const book=window.BII_CONFIG.workbooks[$('cv').value];
 $('templateFile').value='';$('sheetSearch').value='';
 templateFile=book?.id||'';sheets=book?.tabs||[];filterSheets();
 $('sheet').value='';$('sheetBox').hidden=!book;
 $('sheetSource').textContent=book?'Excel terakhir · '+book.name+' · Pilih tab atau unggah ulang jika file di laptop berubah.':'';
}
$('cv').addEventListener('change',reuseWorkbook);
$('templateFile').onchange=()=>run(async()=>{
 templateFile='';sheets=[];$('sheetBox').hidden=true;filterSheets();
 const f=$('templateFile').files[0];if(!f)return;
 const ext=f.name.split('.').pop().toLowerCase();if(!['xlsx','xlsm'].includes(ext))throw Error('Pilih Excel .xlsx atau .xlsm.');
 const result=await post('upload/'+ext,f);templateFile=result.id;sheets=result.tabs;$('sheetSearch').value='';filterSheets();$('sheetBox').hidden=false;$('sheetSource').textContent='Excel ini dapat digunakan lagi selama sesi login.';
});
async function useDraft(value,restoreIdentity=false,fresh=false,reset=false){
 if(restoreIdentity&&!project&&!window.BII_CONFIG.user.cvs.includes(value.cv||'BII'))
  throw Error('Draf berasal dari CV di luar akses Anda. Periksa file atau hubungi Super Admin.');
 await post('rab/calculate',{draft:value});
 if(reset){
  clearPackage();
  for(const id of ['nama','lokasi','spk','draftFile'])$(id).value='';
  if(fresh){
   $('templateFile').value='';$('sheetSearch').value='';
   templateFile='';sheets=[];filterSheets();$('sheetBox').hidden=true;
  }
  dirty=false;
 }
 if(restoreIdentity&&entries.length)clearPackage();
 const previous=JSON.stringify(identity());
 draft=value;
 if(project)for(const id of ['nama','lokasi','cv','spk'])$(id).value=context.row[id];
 else if(restoreIdentity)for(const id of ['nama','lokasi','cv','spk'])$(id).value=value[id]||(id==='cv'?'BII':'');
 else if(!$('nama').value.trim())$('nama').value=value.nama||'';
 $('ppn').value=uiNumber(value.ppn);$('editor').hidden=false;$('templateName').textContent=value.template||'Draf RAB';
 $('templateNotes').textContent=(value.notes||[]).join('\n');$('templateNotes').hidden=!(value.notes||[]).length;
 const wasDirty=dirty;
 renderGroups();touch();
 if(previous!==JSON.stringify(identity()))touchPackage();
 if(fresh)dirty=wasDirty;
 try{await refreshMaster();}catch(e){
  catalog=null;updateSaveButtons();
  $('masterWarning').hidden=false;$('masterWarning').textContent=e.message+' Anda tetap dapat mengisi baris sendiri.';
 }
}
$('loadTemplate').onclick=()=>run(async()=>{
 if(!templateFile||!$('sheet').value)throw Error('Pilih Excel dan tab pekerjaan.');
 const replace=!!draft&&!pristineRab()&&(!project||dirty||!!context.draft||!!rabSaved);
 if(replace&&!confirm(project?'Ganti rincian RAB dengan tab Excel ini? Identitas SPK tetap sama.':'Ganti RAB dengan tab Excel ini dan kosongkan identitas serta lampiran lama? Simpan dulu perubahan yang masih diperlukan.'))return;
 const value=await post('rab/template',{file:templateFile,tab:$('sheet').value});
 await useDraft(value,false,false,replace);
});
function pristineRab(){
 return !dirty&&!rabSaved&&!entries.length&&!['nama','lokasi','spk'].some(k=>$(k).value.trim())&&draft?.template==='RAB Baru';
}
$('draftFile').onchange=()=>run(async()=>{
 const f=$('draftFile').files[0];if(!f)return;if(f.size>2*1024*1024)throw Error('Draf maksimal 2 MB.');
 $('draftFile').value='';
 if((entries.length||dirty||(draft&&!pristineRab()))&&!confirm(project?'Gunakan rincian draf ini untuk SPK yang sedang dibuka?':'Ganti RAB dan kosongkan lampiran lama untuk membuka draf ini?'))return;
 let value;try{value=JSON.parse(await f.text());}catch{throw Error('File draf JSON tidak terbaca.');}
 await useDraft(value,true);
});
$('ppn').oninput=()=>{draft.ppn=apiNumber($('ppn').value);touch();};
function button(text,action,title){const b=document.createElement('button');b.type='button';b.textContent=text;b.onclick=action;if(title)b.title=title;return b;}
function itemName(e){return [e.name,e.spec,e.material].filter(Boolean).join(' ');}
function searchText(text){
 return text.toLowerCase().replace(/[ø⌀]/g,'').replace(/³/g,'3').replace(/²/g,'2').replace(/×/g,'x').replace(/˚/g,'°').replace(/\s+/g,'');
}
function findItems(query,target){
 const terms=query.replace(/(\d)\s*mm\b/gi,'$1').trim().split(/\s+/).map(searchText).filter(Boolean);
 const tests=terms.map(term=>/^\d+$/.test(term)?new RegExp('(?:^|\\D)'+term+'(?!\\d)'):term);
 const rows=(catalog?.entries||[]).filter(e=>{
  const text=searchText(e.display);
  return tests.every(test=>typeof test==='string'?text.includes(test):test.test(text));
 });
 const rank=e=>Number(e.group.toLowerCase()===target?.title.toLowerCase())*2+Number(searchText(itemName(e)).startsWith(terms[0]||''));
 return rows.sort((a,b)=>rank(b)-rank(a));
}
function masterItem(entry){
 return {label:itemName(entry),columns:[entry.name,entry.spec,entry.material],unit:entry.unit,price:entry.price,
  source:'Master Harga / '+entry.group+(entry.check_unit?' · Periksa satuan':'')};
}
function focusCell(group,item,caption){
 const input=document.querySelector('[aria-label="'+group.key+' item '+(group.items.indexOf(item)+1)+' '+caption+'"]');
 input.scrollIntoView({block:'nearest'});input.focus({preventScroll:true});
}
function useSuggestion(group,item,entry){
 if(item.points&&measureKind(item.unit)!==measureKind(entry.unit)){
  message('Satuan berbeda dari perhitungan titik. Pilih Gunakan volume manual terlebih dahulu atau tambahkan baris baru.');return;
 }
 Object.assign(item,masterItem(entry));
 renderGroups();touch();message();
 focusCell(group,item,item.points?'Harga satuan':'Volume');
}

function addRow(group){
 const item={label:'',unit:'',volume:'',price:'',source:'Ditambahkan manual'};
 group.items.push(item);
 renderGroups();touch();message();focusCell(group,item,'Uraian');
}
function itemKey(label){
 return searchText(label.replace(/(\d)\s*mm\b/gi,'$1')).replace(/(\d\/\d+)"/g,'$1');
}
const knownNames=new Set();
function updateSaveButton(input){
 const key=itemKey(input.value),cell=input.closest('td');
 cell.querySelector('.save-item').hidden=!catalog||!key||knownNames.has(key)||suggestionField===input||!cell.classList.contains('manual');
}
function updateSaveButtons(){
 document.querySelectorAll('#groups textarea').forEach(updateSaveButton);
}

// Keep the list outside the scrolling table so that it is not clipped by the last row.
const suggestions=$('itemSuggestions');
let suggestionField=null,activeSuggestion=-1;
function closeSuggestions(){
 const input=suggestionField;
 suggestionField=null;activeSuggestion=-1;suggestions.hidden=true;suggestions.replaceChildren();
 if(input){
  input.setAttribute('aria-expanded','false');
  input.removeAttribute('aria-activedescendant');
  updateSaveButton(input);
 }
}
function placeSuggestions(){
 if(!suggestionField)return;
 const rect=suggestionField.getBoundingClientRect(),width=Math.min(Math.max(rect.width,425),innerWidth-24);
 if(rect.bottom<0||rect.top>=innerHeight){closeSuggestions();return;}
 const below=innerHeight-rect.bottom,above=rect.top,up=below<230&&above>below;
 Object.assign(suggestions.style,{width:width+'px',left:Math.max(12,Math.min(rect.left,innerWidth-width-12))+'px',
  maxHeight:Math.min(308,Math.max(100,(up?above:below)-18))+'px',
  top:up?'auto':rect.bottom+5+'px',bottom:up?innerHeight-rect.top+5+'px':'auto'});
}
window.addEventListener('resize',placeSuggestions);
document.addEventListener('scroll',e=>{if(e.target!==suggestions)placeSuggestions();},true);
suggestions.onmousedown=e=>e.preventDefault();
function bindSuggestions(input,group,item){
 input.placeholder='Ketik nama pekerjaan…';input.autocomplete='off';
 input.setAttribute('aria-autocomplete','list');input.setAttribute('aria-controls',suggestions.id);
 input.setAttribute('aria-expanded','false');
 function open(showAll=false){
  closeSuggestions();
  if(!catalog||input.disabled||(!showAll&&!input.value.trim()))return;
  const matches=findItems(input.value,group);
  if(!matches.length)return;
  suggestionField=input;
  updateSaveButton(input);
  const key=itemKey(input.value);
  const exact=key&&!item.price&&!item.unit?matches.filter(e=>itemKey(itemName(e))===key||itemKey(e.display)===key):[];
  for(const entry of matches){
   const option=document.createElement('div');option.setAttribute('role','option');option.setAttribute('aria-selected','false');
   option.id='suggestion-'+entry.id;
   const title=document.createElement('strong'),price=document.createElement('b'),info=document.createElement('small');
   title.textContent=entry.display;price.textContent=money(entry.price)+' / '+entry.unit;
   info.textContent=entry.group+(entry.check_unit?' · Periksa satuan':'');
   option.append(title,price,info);
   option.onclick=()=>{closeSuggestions();useSuggestion(group,item,entry);};
   if(exact.length===1&&exact[0]===entry)option.classList.add('exact');
   suggestions.append(option);
  }
  input.setAttribute('aria-expanded','true');suggestions.hidden=false;suggestions.scrollTop=0;placeSuggestions();
 }
 input.addEventListener('input',()=>open());
 input.onclick=()=>open();
 input.onblur=()=>{if(suggestionField===input)closeSuggestions();};
 input.onkeydown=e=>{
  if(e.isComposing)return;
  if(e.key==='Escape'){closeSuggestions();return;}
  if(e.key==='Enter'&&!e.shiftKey){
   e.preventDefault();
   const selected=suggestions.children[activeSuggestion]||suggestions.querySelector('.exact');
   if(suggestionField===input&&selected)selected.click();
   else{closeSuggestions();focusCell(group,item,item.points?'Harga satuan':'Satuan');}
   return;
  }
  if(!['ArrowDown','ArrowUp'].includes(e.key))return;
  if(suggestionField!==input)open(true);
  const rows=suggestions.children;if(!rows[0]?.hasAttribute('role'))return;
  e.preventDefault();
  if(activeSuggestion>=0)rows[activeSuggestion].setAttribute('aria-selected','false');
  activeSuggestion=e.key==='ArrowDown'?(activeSuggestion+1)%rows.length:activeSuggestion<=0?rows.length-1:activeSuggestion-1;
  const selected=rows[activeSuggestion];selected.setAttribute('aria-selected','true');
  input.setAttribute('aria-activedescendant',selected.id);selected.scrollIntoView({block:'nearest'});
 };
}
function renderGroups(){
 closeSuggestions();
 refreshSections();
 $('groups').replaceChildren();
 for(const group of draft.groups){
  const box=document.createElement('section');box.className='group';
  const top=document.createElement('div');top.className='flex';const title=document.createElement('h3');
  const badge=document.createElement('span');badge.className='groupKey';badge.textContent=group.key;
  title.append(badge,group.title==='PEKERJAAN PERSIAPAN'?'Pekerjaan persiapan':group.title);
  top.append(title);
  if(group.key!=='A'){
   const edit=button('Ubah bagian',()=>sectionDialog(group.key,group));
   edit.className='edit-section';edit.insertAdjacentHTML('afterbegin',ui.icon('pen'));top.append(edit);
  }
  const scroll=document.createElement('div');scroll.className='scroll';const table=document.createElement('table');
  const head=table.createTHead().insertRow();for(const label of ['Uraian pekerjaan','Satuan','Volume','Harga satuan (Rp)','Jumlah','Tindakan']){const th=document.createElement('th');th.textContent=label;head.append(th);}
  const body=table.createTBody();
  group.items.forEach((item,index)=>{
   const tr=body.insertRow();
   for(const [key,caption] of [['label','Uraian'],['unit','Satuan'],['volume','Volume'],['price','Harga satuan']]){
    const td=tr.insertCell(),input=document.createElement(key==='label'?'textarea':'input');
    input.setAttribute('aria-label',group.key+' item '+(index+1)+' '+caption);input.value=['volume','price'].includes(key)?uiNumber(item[key]):item[key];
    if(key==='unit'){input.className='unit';input.maxLength=20;}
    if(key==='label'){input.maxLength=350;input.rows=1;bindSuggestions(input,group,item);}
    if(['volume','price'].includes(key)){input.className='number';input.inputMode='decimal';}
    if(item.points&&['volume','unit'].includes(key))input.readOnly=true;
    if(key!=='label')input.onkeydown=e=>{
     if(e.key!=='Enter'||e.isComposing)return;
     e.preventDefault();
     if(key==='price'){
      if(group.items[index+1])focusCell(group,group.items[index+1],'Uraian');
      else if(item.label.trim()&&input.value.trim())addRow(group);
     }else focusCell(group,item,key==='unit'&&!item.points?'Volume':'Harga satuan');
    };
    input.oninput=()=>{
     item[key]=['volume','price'].includes(key)?apiNumber(input.value):input.value;
     if(key==='label'){
      delete item.columns;item.source='Ditambahkan manual';
      td.classList.add('manual');tr.querySelector('.source').hidden=true;updateSaveButton(input);
     }
     if(key==='unit')tr.querySelector('.measureBtn').hidden=!measureKind(item.unit);
     touch();
    };td.append(input);
    if(key==='volume'){
     const calc=button(item.points?item.points.length+' titik · Edit':'Hitung ukuran',()=>openMeasure(item));
     calc.className='measureBtn';calc.hidden=!measureKind(item.unit);td.append(calc);
    }
    if(key==='label'){
     const s=document.createElement('small');s.className='source';s.textContent=item.source||'';
     const save=button('+ Tambah ke Master Harga',()=>editPrice(null,{group,item}));
     td.classList.toggle('manual',!item.source||item.source==='Ditambahkan manual');
     save.className='save-item';save.hidden=true;s.hidden=td.classList.contains('manual')||item.source==='Master Harga / Persiapan';
     td.append(s,save);
    }
   }
   const amount=tr.insertCell();amount.className='amount';amount.dataset.group=group.key;amount.dataset.index=index;amount.textContent='—';
   const actions=tr.insertCell();actions.className='actions';
   for(const [label,delta] of [['↑',-1],['↓',1]])actions.append(button(label,()=>{const target=index+delta;if(target<0||target>=group.items.length)return;[group.items[index],group.items[target]]=[group.items[target],group.items[index]];renderGroups();touch();},'Pindah item '+(delta<0?'ke atas':'ke bawah')));
   actions.append(button('Hapus',()=>{if(!confirm('Hapus item '+item.label+'?'))return;group.items.splice(index,1);renderGroups();touch();}));
  });
  const add=button('Tambah baris',()=>addRow(group));
  add.className='add-row';add.insertAdjacentHTML('afterbegin',ui.icon('plus'));
  box.append(top);
  if(group.items.length){scroll.append(table);box.append(scroll);}
  box.append(add);$('groups').append(box);
 }
 updateSaveButtons();
}
function queueCalculation(){
 const version=++revision;clearTimeout(timer);if(!draft)return;
 $('calculation').textContent='Perubahan belum dihitung…';document.querySelectorAll('.amount').forEach(el=>el.textContent='—');
 timer=setTimeout(async()=>{
  try{
   const result=await post('rab/calculate',{draft:currentDraft()});if(version!==revision)return;
   const box=$('calculation');box.replaceChildren();const total=document.createElement('strong');total.textContent=money(result.amount);
   const details=document.createElement('div');details.textContent='Jumlah biaya: '+money(result.subtotal)+'\nPPN: '+money(result.tax)+'\n'+result.words;
   if(draft.original_amount!=null)details.textContent+='\nTotal template: '+money(draft.original_amount)+' · Selisih: '+money(result.amount-Number(draft.original_amount));
   box.append(total,details);
   if(result.skipped){const note=document.createElement('div');note.className='err';note.textContent=result.skipped+' item tanpa volume hanya disimpan di draf dan tidak masuk Excel atau BOQ.';box.append(note);}
   const items=result.raw_rows.filter(Boolean);
   for(const g of draft.groups){let included=0;for(let i=0;i<g.items.length;i++){
    if(g.items[i].volume==='')continue;
    // Match by group instead of assuming imported group order.
    const raw=items.filter(x=>x.bagian.startsWith(g.section+'.')&&(g.key==='A'||x.judul.startsWith(g.key[1]+'.')))[included++];
    const el=document.querySelector('.amount[data-group="'+g.key+'"][data-index="'+i+'"]');if(el&&raw)el.textContent=money(raw.jumlah);
   }}
  }catch(e){if(version===revision)$('calculation').textContent=e.message;}
 },250);
}
function resultLinks(container,result){
 container.hidden=false;container.replaceChildren();container.className='result';
 const text=document.createElement('p');text.className='hint path';text.textContent='Tersimpan di '+result.folder_path;container.append(text);
 const links=document.createElement('div');links.className='flex';
 for(const file of result.files){const a=document.createElement('a');a.className='link';a.textContent=file;a.href=resultURL(result,file);a.target='_blank';if(file.endsWith('.json')||file.endsWith('.xlsx'))a.download=file;links.append(a);}
 container.append(links);
 if(project){
  const back=document.createElement('a');back.className='link';back.href=projectURL;back.textContent='Lihat pekerjaan';links.append(back);
 }
 for(const message of result.notice||[]){const hint=document.createElement('p');hint.className='hint';hint.textContent=message;container.append(hint);}
}
function resultURL(result,file){return '/'+result.download_prefix+'/file/'+encodeURIComponent(result.folder)+'/'+encodeURIComponent(file);}
$('saveDraft').onclick=()=>run(async()=>{const r=await post('rab/draft',{draft:currentDraft()});resultLinks($('rabResult'),r);dirty=entries.length>0;updateHandoff();});
async function saveCurrentRab(){
 const value=currentDraft(),result=await post('rab/save',{draft:value});rabSaved=result;rabSnapshot=JSON.stringify(value);resultLinks($('rabResult'),result);dirty=entries.length>0&&!packageSaved;updateHandoff();
}
$('saveRab').onclick=()=>run(saveCurrentRab);
const uploadTypes={designFiles:'desain',documentationFiles:'dokumentasi',voucherFiles:'bon'};
for(const [id,category] of Object.entries(uploadTypes))$(id).onchange=()=>run(async()=>{
 const files=Array.from($(id).files);if(entries.length+files.length>100)throw Error('Maksimal 100 berkas dalam satu paket.');
 try{for(const f of files){
  const ext=f.name.split('.').pop().toLowerCase();if(!['pdf','jpg','jpeg','png'].includes(ext))throw Error('Gunakan PDF, JPG atau PNG. Ekspor DWG/DXF ke PDF terlebih dahulu.');
  const saved=await post('upload/'+ext,f);entries.push({file:saved.id,name:f.name,category,rotation:0,caption:'',url:URL.createObjectURL(f)});touchPackage();
 }}finally{$(id).value='';renderEntries();}
});
function sizeControls(target,preview){
 const common=target===docSizes,box=document.createElement('div');box.className='caption-sizes';
 for(const [key,title,min,max] of [['caption_size','Judul tebal',9,16],['subtitle_size','Subjudul',7,14]]){
  const label=document.createElement('label'),select=document.createElement('select');
  label.textContent=title;select.name=key;
  if(!common)select.add(new Option('Ikuti umum',''));
  for(let pt=min;pt<=max;pt++)select.add(new Option(pt+' pt',pt));
  select.value=target[key]??'';
  const update=()=>preview.style.setProperty('--'+key,select.value?select.value+'px':'');
  update();
  select.onchange=()=>{
   if(select.value)target[key]=Number(select.value);else delete target[key];
   update();touchPackage();
  };
  label.append(select);box.append(label);
 }
 return box;
}
function captionEditor(entry,info,thumb){
 const preview=document.createElement('figure');preview.className='photo-sample';preview.append(thumb);
 info.className='caption-editor';
 for(const [key,title,example] of [['caption','Judul foto','Ketik atau pilih judul'],['subtitle','Subjudul (opsional)','Contoh: Pipa PVC Ø 50 mm']]){
  const label=document.createElement('label'),input=document.createElement(key==='caption'?'input':'textarea');
  const sample=document.createElement(key==='caption'?'strong':'span');
  if(key==='caption')input.setAttribute('list','captionOptions');else input.rows=2;
  label.textContent=title;input.name=key;input.maxLength=160;input.placeholder=example;
  sample.textContent=input.value=entry[key]??'';
  input.oninput=()=>{sample.textContent=entry[key]=input.value;touchPackage();};
  label.append(input);info.append(label);preview.append(sample);
 }
 const details=document.createElement('details'),summary=document.createElement('summary');
 summary.textContent='Ukuran khusus foto ini';
 details.open=!!(entry.caption_size||entry.subtitle_size);
 details.append(summary,sizeControls(entry,preview));info.append(details);
 return preview;
}
function previewDocumentation(){
 return run(async()=>{
  const pdf=await post('paket/preview',packageData());
  $('docPreviewFrame').src=URL.createObjectURL(pdf);
  $('docPreviewDialog').showModal();
 });
}
$('docPreviewDialog').onclose=()=>{
 const frame=$('docPreviewFrame');URL.revokeObjectURL(frame.src);frame.removeAttribute('src');
};
function renderEntries(){
 $('packageEntries').replaceChildren();
 for(const [category,label] of Object.entries(categories)){
  const group=entries.filter(e=>e.category===category);if(!group.length)continue;
  const heading=document.createElement('h3');heading.textContent=label+' · '+group.length+' berkas';$('packageEntries').append(heading);
  if(group.some(isDocPhoto)){
   const bar=document.createElement('div');bar.className='caption-toolbar';
   const heading=document.createElement('strong');heading.textContent='Ukuran teks umum';
   bar.append(heading,sizeControls(docSizes,$('packageEntries')),button('Pratinjau dokumentasi',previewDocumentation));
   $('packageEntries').append(bar);
  }
  for(const [index,entry] of group.entries()){
   const row=document.createElement('div');row.className='fileRow';const thumb=document.createElement('div');thumb.className='thumb';
   if(!entry.file.endsWith('.pdf')){const image=document.createElement('img');image.src=entry.url;image.alt=entry.name;image.style.transform='rotate('+entry.rotation+'deg)';thumb.append(image);}else thumb.textContent='PDF · '+entry.rotation+'°';
   const info=document.createElement('div'),link=document.createElement('a');link.href=entry.url;link.target='_blank';link.textContent=(index+1)+'. '+entry.name;info.append(link);
   if(isDocPhoto(entry)){
    row.classList.add('doc-photo');row.append(captionEditor(entry,info,thumb));
   }else{
    row.append(thumb);
    if(!entry.file.endsWith('.pdf')){const lab=document.createElement('label');lab.textContent='Keterangan foto (opsional)';const input=document.createElement('input');input.value=entry.caption;input.maxLength=160;input.placeholder=category==='bon'?'Contoh: Bon material pekerjaan ini':'Contoh: Ukuran panjang galian titik A';input.oninput=()=>{entry.caption=input.value;touchPackage();};lab.append(input);info.append(lab);}
   }
   const controls=document.createElement('div');controls.className='controls';
   for(const [label,delta] of [['↑',-1],['↓',1]])controls.append(button(label,()=>{const other=group[index+delta];if(!other)return;const a=entries.indexOf(entry),b=entries.indexOf(other);[entries[a],entries[b]]=[entries[b],entries[a]];touchPackage();renderEntries();},'Pindah urutan'));
   controls.append(button('Putar 90°',()=>{entry.rotation=(entry.rotation+90)%360;touchPackage();renderEntries();}));
   controls.append(button('Hapus',()=>{URL.revokeObjectURL(entry.url);entries.splice(entries.indexOf(entry),1);touchPackage();renderEntries();}));
   row.append(info,controls);$('packageEntries').append(row);
  }
 }
}
$('savePackageDraft').onclick=()=>run(async()=>{
 const result=await post('paket/draft',packageData());
 resultLinks($('packageResult'),result);dirty=false;updateHandoff();
});
$('savePackage').onclick=()=>run(async()=>{
 const value=packageData(),result=await post('paket/save',value);packageSaved=result;packageSnapshot=JSON.stringify(value);resultLinks($('packageResult'),result);
 const count=document.createElement('p');count.className='hint';count.textContent=Object.entries(result.counts).map(([k,v])=>categories[k]+': '+v+' halaman').join(' · ');$('packageResult').append(count);
 $('packagePreview').src=resultURL(result,'Pekerjaan.pdf');$('packagePreview').hidden=false;dirty=!!draft&&!rabSaved;updateHandoff();
});
$('continue').onclick=()=>run(async()=>{
 if(project){
  if(draft&&(dirty||!context.ready))await saveCurrentRab();
  if(dirty)throw Error('Simpan perubahan terlebih dahulu.');
  location.href=context.ready?'/?project='+encodeURIComponent(project)+'#excel':projectURL;return;
 }
 if(!rabSaved||rabSnapshot!==JSON.stringify(currentDraft()))throw Error('Simpan Excel & BOQ PDF setelah perubahan terakhir terlebih dahulu.');
 if(entries.length&&(!packageSaved||packageSnapshot!==JSON.stringify(packageData())))throw Error('Buat ulang Pekerjaan.pdf setelah perubahan terakhir.');
 const value={...rabSaved,token,job:packageSaved?.job||''};sessionStorage.setItem('bii-persiapan',JSON.stringify(value));dirty=false;location.href='/?persiapan=1';
});
for(const link of [$('tabHistory'),$('tabSpk')])link.onclick=()=>{link.target=dirty||rabSaved||packageSaved?'_blank':'_self';};
window.addEventListener('beforeunload',event=>{if(dirty){event.preventDefault();event.returnValue='';}});

const sectionDefaults={
 B1:'Pengadaan Pipa Dan Accessories',
 B2:'Pekerjaan Galian & Pemasangan Pipa',
 B3:'Pekerjaan Pemasangan Accesories Pipa',
 B4:'Pekerjaan Pembongkaran & Perbaikan',
 C1:'Pengadaan Pipa Dan Accessories',C2:'Pekerjaan PE-Nisasi',C3:'',C4:''
};
function sectionName(section){
 return draft.sections[section]||(section==='B'?'PEKERJAAN PENGADAAN & PEMASANGAN PIPA DAN ACCESSORIES PIPA':'PEKERJAAN TAMBAHAN');
}
function refreshSections(){
 const keys=Object.keys(sectionDefaults).filter(key=>!draft.groups.some(g=>g.key===key));
 $('newSection').hidden=!keys.length;
 $('sectionChoice').replaceChildren(new Option('Pilih bagian untuk menambah baris…',''),
  ...keys.map(key=>new Option(key+' · '+(sectionDefaults[key]||'Isi judul sendiri'),key)));
}
function startGroup(key,title){
 const group={key,section:key[0],title,items:[]};
 draft.sections[group.section]=sectionName(group.section);
 draft.groups.push(group);draft.groups.sort((a,b)=>a.key.localeCompare(b.key));
 addRow(group);
}
$('sectionChoice').onchange=()=>{
 const key=$('sectionChoice').value;
 if(!key)return;
 $('sectionChoice').value='';
 if(sectionDefaults[key])startGroup(key,sectionDefaults[key]);
 else sectionDialog(key);
};
function sectionDialog(key,group=null){
 const section=key[0],dialog=$('sectionDialog');
 $('sectionHeading').textContent=(group?'Ubah bagian ':'Mulai bagian ')+key;
 $('sectionTitle').value=group?.title||'';
 $('sectionName').value=sectionName(section);
 $('sectionNote').textContent='Judul utama berlaku untuk seluruh bagian '+section+'.';
 $('saveSection').textContent=group?'Simpan':'Tambah baris';
 $('deleteSection').hidden=!group;
 $('deleteSection').onclick=()=>{
  if(group.items.length&&!confirm('Hapus bagian '+key+' beserta seluruh barisnya?'))return;
  dialog.close();draft.groups.splice(draft.groups.indexOf(group),1);renderGroups();touch();
 };
 $('sectionForm').onsubmit=event=>{
  event.preventDefault();
  const title=$('sectionTitle').value.trim();
  draft.sections[section]=$('sectionName').value.trim();
  dialog.close();
  if(group){group.title=title;renderGroups();touch();}
  else startGroup(key,title);
 };
 dialog.showModal();
}
$('cancelSection').onclick=()=>$('sectionDialog').close();

let editingPrice=null,manualRow=null;
async function refreshMaster(){
 setCatalog(await post('rab/catalog',{}));
}
function setCatalog(book){
 catalog=book;
 const groups=[...new Set(catalog.entries.map(e=>e.group))].sort();
 const selected=$('masterGroup').value;
 $('masterGroup').replaceChildren(new Option('Semua kelompok',''),...groups.map(g=>new Option(g,g)));
 if(groups.includes(selected))$('masterGroup').value=selected;
 $('groupOptions').replaceChildren(...groups.map(g=>new Option(g,g)));
 $('unitOptions').replaceChildren(...[...new Set(catalog.entries.map(e=>e.unit))].sort().map(u=>new Option(u,u)));
 $('masterWarning').hidden=true;
 knownNames.clear();
 for(const entry of catalog.entries){
  knownNames.add(itemKey(entry.display));knownNames.add(itemKey(itemName(entry)));
 }
 updateSaveButtons();renderMaster();
}
function renderMaster(){
 if(!catalog)return;
 const group=$('masterGroup').value;
 const matches=findItems($('masterSearch').value).filter(e=>!group||e.group===group);
 $('masterStatus').textContent=matches.length+' dari '+catalog.entries.length+' item · '+catalog.source;
 $('priceRows').replaceChildren();
 for(const e of matches){
  const row=$('priceRows').insertRow(),name=row.insertCell();name.textContent=e.display;
  if(e.sources.length){
   const details=document.createElement('details'),caption=document.createElement('summary'),source=document.createElement('small');
   caption.textContent=e.edited?'Sumber harga awal':'Sumber harga';
   source.textContent=e.sources.map(s=>s.sheet+' '+s.cell).join(', ');
   details.append(caption,source);name.append(details);
  }
  for(const field of [e.group,e.unit,Number(e.price).toLocaleString('id-ID',{maximumFractionDigits:8})])row.insertCell().textContent=field;
  if(e.check_unit){const note=document.createElement('small');note.className='check-unit';note.textContent='Periksa satuan';row.cells[2].append(note);}
  if(e.edited){const badge=document.createElement('small');badge.textContent='Diubah lokal';row.cells[3].append(badge);}
  const edit=button('Ubah harga',()=>editPrice(e));edit.insertAdjacentHTML('afterbegin',ui.icon('pen'));row.insertCell().append(edit);
 }
}
function editPrice(entry,row=null){
 if(!catalog)return message('Buka menu Master Harga dan muat ulang daftar terlebih dahulu.');
 editingPrice=entry;manualRow=row;
 $('priceTitle').textContent=entry?entry.display:'Tambah item Master Harga';
 $('priceFields').hidden=!!entry;
 for(const id of ['priceName','priceSpec','priceMaterial','priceUnit'])$(id).value='';
 $('priceGroup').value=row?.group.title||$('masterGroup').value;
 $('priceValue').value=uiNumber(entry?.price??row?.item.price);
 if(row){
  $('priceName').value=row.item.label;$('priceUnit').value=row.item.unit;
  $('priceUnit').readOnly=!!row.item.points;
 }else{
  $('priceUnit').readOnly=false;
  $('priceUnit').value=entry?.unit||'';
 }
 $('priceInfo').textContent=entry?entry.group+' · Harga awal '+money(entry.original)+' / '+entry.original_unit+
  (entry.check_unit?'. Ada beberapa satuan di data awal. Pastikan satuan sesuai harga sebelum menyimpan.':''):row?'Item yang disimpan juga akan dipakai di baris ini. Volume tetap.':'';
 $('priceError').textContent='';$('priceDialog').showModal();
}
$('masterSearch').oninput=renderMaster;$('masterGroup').onchange=renderMaster;
$('addPrice').onclick=()=>editPrice(null);
$('refreshMaster').onclick=()=>run(refreshMaster);
$('cancelPrice').onclick=()=>$('priceDialog').close();
$('commitPrice').onclick=async()=>{
 $('commitPrice').disabled=true;
 try{
  const payload={id:editingPrice?.id,version:catalog.version,price:apiNumber($('priceValue').value)};
  for(const key of ['Name','Group','Spec','Material','Unit'])payload[key.toLowerCase()]=$('price'+key).value;
  const book=await post('rab/master',payload);
  $('priceDialog').close();
  if(!editingPrice){$('masterSearch').value=payload.name;$('masterGroup').value='';}
  setCatalog(book);
  if(manualRow){
   useSuggestion(manualRow.group,manualRow.item,book.entries.find(e=>e.id===book.saved_id));
   manualRow=null;
  }
  $('masterStatus').textContent='Tersimpan. '+$('masterStatus').textContent;
 }catch(e){if($('priceDialog').open)$('priceError').textContent=e.message;else message(e.message);}
 finally{$('commitPrice').disabled=false;}
};

function measureKind(value){
 const unit=value.trim().toLowerCase().replace('³','3').replace('²','2');
 return ['m2','m3','ton','liter','l'].includes(unit)?unit:'';
}
let measureItem,points,pointFields,measureSources,measureVersion=0,measureTimer;
function openMeasure(item){
 measureItem=item;
 const unit=measureKind(item.unit);
 pointFields={nama:'Titik',panjang:'Panjang (m)',lebar:'Lebar (m)'};
 if(['m3','ton'].includes(unit))pointFields.tebal='Dalam / tebal (m)';
 if(unit==='ton')pointFields.faktor='Berat isi (ton/m³)';
 if(['liter','l'].includes(unit))pointFields.faktor='Pemakaian (L/m²)';
 $('measureTitle').textContent=item.label+' · '+item.unit;
 $('measureRule').textContent='Jumlahkan setiap titik dari panjang × lebar'+(pointFields.tebal?' × kedalaman atau tebal':'')+(pointFields.faktor?' × '+pointFields.faktor.toLowerCase():'')+'. Gunakan koma desimal. Ukuran yang disalin dapat diedit terpisah.';
 $('pointHead').replaceChildren();const head=$('pointHead').insertRow();
 for(const label of [...Object.values(pointFields),'Hasil','']){const th=document.createElement('th');th.textContent=label;head.append(th);}
 measureSources=draft.groups.flatMap(g=>g.items.filter(i=>i!==item&&i.points?.length).map(i=>({key:g.key,item:i})));
 $('copyFrom').parentElement.hidden=!measureSources.length;
 $('copyFrom').replaceChildren(...measureSources.map((s,i)=>new Option(s.key+' · '+s.item.label+' ('+s.item.points.length+' titik)',i)));
 points=item.points?structuredClone(item.points):[{nama:'1'}];
 $('detachPoints').hidden=!item.points;
 renderPoints();$('measureDialog').showModal();
}
function renderPoints(){
 $('pointRows').replaceChildren();
 points.forEach((point,i)=>{
  const row=$('pointRows').insertRow();
  for(const [key,title] of Object.entries(pointFields)){
   const field=document.createElement('input');field.setAttribute('aria-label','Titik '+(i+1)+' '+title);
   if(key!=='nama')field.inputMode='decimal';else field.maxLength=80;
   field.value=key==='nama'?point.nama||'':uiNumber(point[key]);
   field.oninput=()=>{point[key]=key==='nama'?field.value:apiNumber(field.value);previewMeasure();};
   row.insertCell().append(field);
  }
  row.insertCell().append(document.createElement('output'));
  if(points.length>1)row.insertCell().append(button('Hapus',()=>{points.splice(i,1);renderPoints();}));
 });
 previewMeasure();
}
function previewMeasure(){
 const version=++measureVersion;clearTimeout(measureTimer);
 const outputs=$('pointRows').querySelectorAll('output');outputs.forEach(el=>el.textContent='—');
 $('pointTotal').textContent='Lengkapi ukuran setiap titik.';
 if(points.some(p=>Object.keys(pointFields).some(k=>k!=='nama'&&!p[k])))return;
 measureTimer=setTimeout(async()=>{
  try{
   const r=await post('rab/measure',{unit:measureItem.unit,points});
   if(version!==measureVersion)return;
   outputs.forEach((el,i)=>el.textContent=uiNumber(r.results[i]));
   $('pointTotal').textContent='Total '+uiNumber(r.volume)+' '+measureItem.unit;
  }catch(e){if(version===measureVersion)$('pointTotal').textContent=e.message;}
 },180);
}
$('copyPoints').onclick=()=>{
 const source=measureSources[$('copyFrom').value].item;
 points=source.points.map(p=>({nama:p.nama,panjang:p.panjang,lebar:p.lebar}));
 renderPoints();
};
$('addPoint').onclick=()=>{points.push({nama:String(points.length+1)});renderPoints();};
$('cancelPoints').onclick=()=>$('measureDialog').close();
$('detachPoints').onclick=()=>{delete measureItem.points;$('measureDialog').close();renderGroups();touch();};
$('applyPoints').onclick=async()=>{
 const target=measureItem,version=measureVersion;
 try{
  const r=await post('rab/measure',{unit:target.unit,points});
  if(version!==measureVersion||!$('measureDialog').open)return;
  target.volume=r.volume;target.points=structuredClone(points);
  $('measureDialog').close();renderGroups();touch();
 }catch(e){$('pointTotal').textContent=e.message;}
};
function openPanel(){
 const initial=location.hash.slice(1);
 $('editBox').hidden=initial!=='edit';if(initial==='edit')reuseWorkbook();
 tab(['master','paket'].includes(initial)?initial:'rab');
}
async function openProject(){
 const part=location.hash==='#paket'?'paket':'rab';
 $('projectTrail').hidden=false;$('projectBack').href=projectURL;
 $('projectLabel').textContent='Memuat pekerjaan…';
 $('tabProjects').href=projectURL;
 $('identity').hidden=$('rabPanel').hidden=$('paketPanel').hidden=$('handoff').hidden=$('rabActions').hidden=true;
 $('cv').parentElement.inert=true;
 context=await post('pekerjaan/buka',{project,part,version:query.get('versi')});
 const row=context.row;
 $('projectLabel').textContent=row.cv+' · '+row.spk;
 if(context.version)$('projectLabel').textContent+=' · Versi '+context.date+' · Simpan untuk membuat versi baru';
 for(const id of ['nama','lokasi','cv','spk']){$(id).value=row[id];$(id).readOnly=true;}
 $('identity').querySelector('small').hidden=true;
 const initial=location.hash;
 tab(part);
 if(part==='rab'){
  await useDraft(context.draft||await post('rab/new',{}),false,true);
  $('editBox').hidden=initial!=='#edit';if(initial==='#edit')reuseWorkbook();
 }else{
  $('savePackageDraft').hidden=false;
  entries=context.entries.map(({document:doc,...item})=>({...item,url:'/dokumen/file/'+project+'/'+doc+'/'+encodeURIComponent(item.name)}));
  renderEntries();
  const input=Object.keys(uploadTypes).find(k=>uploadTypes[k]===query.get('bagian'));
  if(input){$(input).parentElement.classList.add('project-target');$(input).scrollIntoView({block:'center'});}
 }
 dirty=false;updateHandoff();
}
if(project){
 $('tabSurat').onclick=e=>{
  if((dirty||draft&&!context?.ready)&&!e.ctrlKey&&!e.metaKey){e.preventDefault();$('handoff').scrollIntoView({block:'center'});$('continue').focus();}
 };
 window.addEventListener('hashchange',()=>location.reload());
 run(openProject);
}else{
 $('tabSurat').onclick=e=>{
  if(rabSaved&&!e.ctrlKey&&!e.metaKey){e.preventDefault();$('continue').click();}
 };
 window.addEventListener('hashchange',openPanel);
 openPanel();
}
