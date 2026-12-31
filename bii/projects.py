"""Pekerjaan dibuka dengan ID internal SPK. Sumber diambil dari arsip terverifikasi."""
import hashlib
import json
from datetime import datetime
import secrets
import shutil
from sqlalchemy import text

from .storage import digest
from .database import encode
from . import access
from dokumen import clean


def project_id(value):
    if not str(value).isascii() or not str(value).isdigit() or not 0<int(value)<2**63:
        raise ValueError('Pilih pekerjaan dari daftar SPK.')
    return int(value)


def file_of(batch,kind):
    return next((d for d in (batch or {}).get('docs',[]) if d['kind']==kind),None)


def summary(row,batches):
    usable=[b for b in batches if not b['reason']]
    def latest(kind):
        return next((b for b in usable if file_of(b,kind)),None)
    # Simpan arsip surat lama untuk ditinjau tanpa memilih RAB lama secara otomatis.
    active=next((b for b in usable if b['active']),None)
    draft=latest('draft')
    pending=bool(draft and not file_of(draft,'boq') and (not active or draft['id']>active['id']))
    edit=draft if pending or not active else active
    if active and not pending and not file_of(active,'draft') and draft:
        if file_of(draft,'excel') and file_of(active,'excel') and file_of(draft,'excel')['sha']==file_of(active,'excel')['sha']:
            edit=draft
    package=latest('manifest')
    job=latest('job')
    unfinished=bool(package and not file_of(package,'job') and (not job or package['id']>job['id']))
    if unfinished:job=None
    # File pekerjaan di surat mungkin salinan dari paket yang sama.
    if package and job and file_of(package,'job') and file_of(job,'job')['sha']!=file_of(package,'job')['sha']:
        if job['id']>package['id']:package=None
    letter=latest('letter')
    merged=latest('merged')
    ready=bool(active and not pending and file_of(active,'excel') and file_of(active,'boq'))
    signed=bool(ready and file_of(active,'letter'))
    if signed:letter=active
    complete=False
    if signed and job and merged:
        if merged is active:complete=file_of(active,'job')==file_of(job,'job')
        elif merged['id']>active['id']:
            complete=all(file_of(merged,k) and file_of(merged,k)['sha']==file_of(b,k)['sha']
                         for k,b in [('letter',active),('boq',active),('job',job)])
    counts={k:sum(doc['kind']==k for doc in (package or {}).get('docs',[]))
            for k in ('desain','dokumentasi','bon')}
    if package and not any(counts.values()) and file_of(package,'job'):package=None
    fingerprint=hashlib.sha256(encode([row['id'],row['cv'],row['spk'],row['tgl'],row['nama'],row['lokasi'],
        [(b['id'],file_of(b,k)['sha']) for b,k in ((active,'boq'),(active,'letter'),(merged,'merged'),(job,'job'))
         if file_of(b,k)]]).encode()).hexdigest()
    approved=bool(complete and merged.get('approved') and merged['fingerprint']==fingerprint)
    recorded=bool(complete and merged.get('recorded'))
    followup=not recorded and any(b['recorded'] for b in batches)
    if recorded:step='selesai'
    elif complete:step='siap'
    elif not active and not job and not package and merged:step='arsip'
    elif not ready:step='rab'
    elif not signed:step='surat'
    elif not job:step='paket'
    else:step='gabung'
    stamp=hashlib.sha256(encode([row,[(b['id'],b['reason'],b['active'],b.get('event'),b.get('approval_id')) for b in batches]]).encode()).hexdigest()
    return dict(row=row,batches=batches,active=active,edit=edit,package=package,job=job,letter=letter,
                merged=merged,ready=ready,signed=signed,complete=complete,counts=counts,step=step,
                stamp=stamp,pending=pending,unfinished=unfinished,recorded=recorded,approved=approved,
                fingerprint=fingerprint,followup=followup)


def states(store,sid=None):
    # Daftar kerja mengikuti Belum DED. Riwayat per ID tetap tersedia untuk arsip.
    where=' WHERE s.id=:sid' if sid is not None else ' WHERE s.listed=1'
    args=dict(sid=sid)
    with store.engine.connect() as con:
        rows=con.execute(text('''SELECT s.id,s.cv,s.number AS spk,s.job AS nama,s.location AS lokasi,
            s.issued AS tgl,s.supervisor AS pengawas,s.listed,s.status,p.id AS pid,p.active_rab
            FROM spk s JOIN projects p ON p.spk_id=s.id'''+where+' ORDER BY s.issued DESC,s.id'),args).mappings()
        data={r['pid']:dict(r,tgl=r['tgl'].isoformat(),listed=bool(r['listed'])) for r in rows}
        groups={pid:{} for pid in data}
        for r in con.execute(text('''SELECT b.id,b.project_id,b.feature,b.occurred,b.letter_number,b.reason,b.register_info,
            r.id AS version_id,r.amount,JSON_UNQUOTE(JSON_EXTRACT(r.data_raw,'$.source.sheet')) AS sheet,
            d.id AS doc_id,d.kind,d.path,d.source_name,d.sha256,
            e.id AS event_id,e.recorded,e.created_at,a.id AS approval_id,a.approved,a.fingerprint,
            a.created_at AS approved_at,a.note AS approval_note,reviewer.full_name AS reviewer,
            n.previous_id,n.reason AS revision_reason,author.full_name AS author
            FROM batches b JOIN documents d ON d.batch_id=b.id LEFT JOIN rab_versions r ON r.batch_id=b.id
            JOIN projects p ON p.id=b.project_id JOIN spk s ON s.id=p.spk_id
            LEFT JOIN project_input_events e ON e.id=(SELECT MAX(x.id) FROM project_input_events x WHERE x.batch_id=b.id)
            LEFT JOIN approvals a ON a.id=(SELECT MAX(z.id) FROM approvals z WHERE z.batch_id=b.id)
            LEFT JOIN version_notes n ON n.batch_id=b.id LEFT JOIN users author ON author.id=n.author_id
            LEFT JOIN users reviewer ON reviewer.id=a.user_id
            '''+where+' ORDER BY b.occurred DESC,b.id DESC,d.id'),args).mappings():
            batches=groups[r['project_id']]
            row=data[r['project_id']]
            batch=batches.setdefault(r['id'],dict(id=r['id'],date=str(r['occurred']),feature=r['feature'],
                number=r['letter_number'],reason=r['reason'],amount=r['amount'],sheet=r['sheet'],
                event=r['event_id'],recorded=bool(r['recorded']),checked_at=str(r['created_at'] or ''),
                approval_id=r['approval_id'],approved=bool(r['approved']),fingerprint=r['fingerprint'],
                approved_at=str(r['approved_at'] or ''),reviewer=r['reviewer'],note=r['approval_note'],
                author=r['author'],previous=r['previous_id'],revision_reason=r['revision_reason'],
                active=bool(r['version_id'] and r['version_id']==row['active_rab']),
                registered=bool(r['register_info']),docs=[]))
            batch['docs'].append(dict(id=r['doc_id'],kind=r['kind'],name=r['source_name'],
                                      path=r['path'],sha=r['sha256']))
    return [summary(row,list(groups[pid].values())) for pid,row in data.items()]


def load(store,value):
    rows=states(store,project_id(value))
    if not rows:raise ValueError('Pekerjaan tidak ditemukan.')
    return rows[0]


def public(state):
    result=dict(state)
    for k in ('active','edit','package','job','letter','merged'):
        result[k]=state[k]['id'] if state[k] else None
    result['batches']=[dict(b,docs=[dict(id=d['id'],kind=d['kind'],name=d['name']) for d in b['docs']])
                       for b in state['batches']]
    return result


def listing(store,user=None):
    rows=[]
    for state in states(store):
        if user and not access.permitted(user,state['row']):continue
        batches=state['batches']
        rows.append(dict(state['row'],total=len(batches),step=state['step'],pending=state['pending'],
                         updated=batches[0]['date'] if batches else '',followup=state['followup'],
                         amount=None if user and user['role']=='designer' else (state['active'] or {}).get('amount')))
    return sorted(rows,key=lambda r:r['updated'],reverse=True)


def record_input(store,state,d):
    batch=state['merged']
    value=d.get('recorded')
    if not state['complete'] or d.get('batch')!=batch['id'] or type(value) is not bool or value==state['recorded']:
        raise ValueError('Periksa kembali versi gabungan dan status pencatatan.')
    if value:
        from .validation import review
        if not state['approved'] and d.get('checked') is not True:
            raise ValueError('Konfirmasi bahwa versi ini sudah diinput di SIGAP.')
        report=review(store,state)
        if report['errors']:raise ValueError(' '.join(report['errors'][:4]))
    with store.engine.begin() as con:
        con.execute(text('SELECT id FROM projects WHERE id=:pid FOR UPDATE'),dict(pid=state['row']['pid']))
        check(load(store,state['row']['id']),d)
        con.execute(text('SELECT id FROM batches WHERE id=:id FOR UPDATE'),dict(id=batch['id']))
        last=con.execute(text('SELECT MAX(id) FROM project_input_events WHERE batch_id=:id'),dict(id=batch['id'])).scalar()
        if last!=batch['event']:raise ValueError('Status berubah. Muat ulang pekerjaan.')
        con.execute(text('''INSERT INTO project_input_events (batch_id,recorded,created_at)
                    VALUES (:id,:value,:now)'''),dict(id=batch['id'],value=value,now=datetime.now()))
        access.audit(con,'Input dicatat' if value else 'Catatan input dibatalkan','Versi '+str(batch['id']),state['row']['cv'],state['row']['id'])
    return dict(ok=True)


def verified(store,doc):
    if not doc:raise ValueError('Dokumen belum tersedia untuk pekerjaan ini.')
    path=store.safe(doc['path'])
    if not path.is_file() or digest(path)!=doc['sha']:
        raise ValueError('Berkas arsip hilang atau berubah. Periksa folder SPK dan cadangan.')
    return path


def document(store,sid,doc_id):
    with store.engine.connect() as con:
        doc=con.execute(text('''SELECT d.path,d.sha256 AS sha FROM documents d
            JOIN batches b ON b.id=d.batch_id JOIN projects p ON p.id=b.project_id
            WHERE p.spk_id=:sid AND d.id=:did'''),dict(sid=project_id(sid),did=project_id(doc_id))).mappings().first()
    return verified(store,doc)


def check(state,d):
    if state['stamp']!=d.get('stamp'):
        raise ValueError('Data pekerjaan telah berubah. Buka kembali pekerjaan dari daftar SPK sebelum melanjutkan.')
    values=d.get('draft') or d
    for k in ('cv','spk','nama','lokasi','tgl'):
        if k in values and clean(values[k])!=clean(state['row'][k]):
            raise ValueError('Identitas berbeda dari SPK. Buka kembali pekerjaan sebelum menyimpan.')


def restore(store,state,part,tmp,version=None):
    def stage(doc):
        path=verified(store,doc)
        name=secrets.token_hex(16)+path.suffix.lower()
        shutil.copyfile(path,tmp/name)
        return name
    def read(doc):
        return json.loads(verified(store,doc).read_text(encoding='utf-8-sig'))
    result=dict(row=state['row'],stamp=state['stamp'],ready=state['ready'])
    chosen=None
    if version is not None:
        bid=project_id(version)
        chosen=next((b for b in state['batches'] if b['id']==bid and not b['reason']),None)
        if not chosen or part not in ('rab','paket') or not file_of(chosen,'draft' if part=='rab' else 'manifest'):
            raise ValueError('Versi ini tidak dapat digunakan untuk SPK yang dipilih.')
        result.update(version=bid,date=chosen['date'],ready=False)
    if part=='rab':
        batch=chosen or state['edit']
        if file_of(batch,'draft'):result['draft']=read(file_of(batch,'draft'))
        elif file_of(batch,'excel'):
            from persiapan import template
            result['draft']=template(verified(store,file_of(batch,'excel')),batch['sheet'] or 'RAB')
    elif part=='paket':
        package=chosen or state['package']
        result['entries']=[]
        if package:
            entries=read(file_of(package,'manifest'))['entries']
            sources=[d for d in package['docs'] if d['kind'] in ('desain','dokumentasi','bon')]
            if len(entries)!=len(sources):raise ValueError('Arsip sumber paket belum lengkap.')
            for item,doc in zip(entries,sources):
                if item['category']!=doc['kind']:raise ValueError('Urutan arsip sumber paket tidak cocok.')
                result['entries'].append(dict(item,file=stage(doc),document=doc['id']))
    elif part=='surat':
        if not state['row']['listed']:raise ValueError('SPK sudah tidak ada di daftar Belum DED.')
        if state['pending']:raise ValueError('Selesaikan draf RAB terbaru terlebih dahulu.')
        active=state['active']
        if active and not state['ready']:raise ValueError('Simpan Excel dan BOQ dari RAB terbaru terlebih dahulu.')
        if active:
            result.update(file=stage(file_of(active,'excel')),tab='RAB' if active['feature']=='rab' else active['sheet'],
                          amount=active['amount'])
        result.update(number=(active or {}).get('number') or (state['letter'] or {}).get('number'),
                      unfinished=state['unfinished'])
        if state['job']:result['job']=stage(file_of(state['job'],'job'))
    elif part=='gabung':
        if not state['signed'] or not state['job']:raise ValueError('Pekerjaan, surat dan BOQ terbaru belum lengkap.')
        result.update(job=stage(file_of(state['job'],'job')),letter=stage(file_of(state['active'],'letter')),
                      file=stage(file_of(state['active'],'boq')))
    else:raise ValueError('Langkah pekerjaan tidak dikenal.')
    return result
