'use strict';
ui.mode('akun');
const $=id=>document.getElementById(id),me=window.BII_CONFIG.user;
const names={super:'Super Admin',admin:'Admin',viewer:'Viewer',designer:'Designer'};
const roles={super:'Akses seluruh CV, akun, register dan Master Harga.',admin:'Mengelola SPK, RAB, dokumen dan catatan input dalam CV yang dipilih.',viewer:'Hanya melihat pekerjaan dan dokumen dalam CV yang dipilih.',designer:'Melihat dan mengunggah desain hanya untuk SPK yang ditugaskan.'};
let options=[],editing=null,own=false;
function tag(kind,text){const e=document.createElement(kind);e.textContent=text;return e;}
async function post(path,data={}){
 const r=await fetch('/akun/'+path,{method:'POST',headers:{'X-BII':window.BII_TOKEN},body:JSON.stringify(data)});
 const value=await r.json();if(!r.ok)throw Error(value.error);return value;
}
function feedback(t){$('feedback').textContent=t;$('feedback').hidden=false;}
$('myName').textContent=me.name+' · '+me.username;
$('myAccess').textContent=names[me.role]+' · '+me.cvs.join(', ')+' · '+roles[me.role];
async function reload(){
 const data=await post('list');options=data.options;
 $('accounts').hidden=$('logBox').hidden=false;
 $('users').replaceChildren();$('logs').replaceChildren();
 for(const u of data.users){
  const row=tag('div','');row.className='account-row';
  const info=tag('div','');info.append(tag('b',u.name+' · '+u.username),tag('small',names[u.role]+' · '+u.cvs.join(', ')+(u.role==='designer'?' · '+u.assigned.length+' tugas':'')+' · '+(u.enabled?'Aktif':'Nonaktif')));
  const btn=tag('button','Edit');btn.onclick=()=>openEditor(u);
  row.append(info,btn);$('users').append(row);
 }
 for(const log of data.logs){
  const row=tag('div','');row.className='activity-line';row.append(tag('b',log.action+' · '+log.name),tag('small',[log.date,log.detail].filter(Boolean).join(' · ')));$('logs').append(row);
 }
}
function fields(){
 const role=$('role').value;$('roleHint').textContent=roles[role];$('cvs').hidden=role==='super';$('tasks').hidden=role!=='designer';
 for(const lab of $('options').children)lab.hidden=!$(lab.dataset.cv).checked||!lab.textContent.toLowerCase().includes($('findTask').value.trim().toLowerCase());
}
for(const id of ['role','BII','AA','findTask'])$(id).oninput=fields;
function openEditor(u,personal=false){
 own=personal;editing=u;$('editForm').reset();$('error').textContent='';
 $('editTitle').textContent=own?'Ubah kata sandi':u?'Edit pengguna':'Tambah pengguna';
 $('oldBox').hidden=!own;$('userFields').hidden=own;
 $('passwordLabel').textContent='Kata sandi baru '+(!own&&u?'(kosongkan jika tetap)':'(minimal 12 karakter)');
 $('password').required=own||!u;
 $('username').value=u?.username||'';$('name').value=u?.name||'';
 $('role').value=u?.role||'admin';$('enabled').checked=u?.enabled??true;
 for(const cv of ['BII','AA'])$(cv).checked=(u?.cvs||['BII']).includes(cv);
 $('options').replaceChildren();
 for(const o of options){
  const label=tag('label',''),input=document.createElement('input');label.dataset.cv=o.cv;
  input.type='checkbox';input.value=o.id;input.checked=u?.assigned?.includes(o.id)||false;
  label.append(input,document.createTextNode(o.cv+' · '+o.label));$('options').append(label);
 }
 fields();$('editor').showModal();
}
$('addUser').onclick=()=>openEditor(null);
$('changePassword').onclick=()=>openEditor(null,true);
$('editForm').onsubmit=async e=>{
 e.preventDefault();$('save').disabled=true;
 try{
  if($('password').value!==$('repeat').value)throw Error('Kedua kata sandi belum sama.');
  const cvs=['BII','AA'].filter(cv=>$(cv).checked);
  const assigned=[...$('options').querySelectorAll(':checked')].filter(el=>cvs.includes(el.parentElement.dataset.cv)).map(el=>+el.value);
  const value={id:editing?.id,name:$('name').value,username:$('username').value,enabled:$('enabled').checked,role:$('role').value,cvs,assigned,previous:$('previous').value,password:$('password').value};
  await post(own?'sandi':'simpan',value);$('editor').close();$('editForm').reset();
  if(own||editing?.id===me.id){location.replace('/login');return;}
  await reload();feedback('Akun tersimpan. Perubahan berlaku saat pengguna masuk kembali.');
 }catch(err){$('error').textContent=err.message;}finally{$('save').disabled=false;}
};
if(me.role==='super')reload().catch(e=>feedback(e.message));
