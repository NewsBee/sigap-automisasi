"""Dokumen terautentikasi dan navigasi folder arsip melalui browser."""
import os
from pathlib import Path
from urllib.parse import quote

from fastapi import HTTPException
from fastapi.responses import FileResponse
from sqlalchemy import text

import riwayat
from . import access, projects

TYPES = {
    '.pdf': 'application/pdf', '.jpg': 'image/jpeg', '.jpeg': 'image/jpeg', '.png': 'image/png',
    '.docx': 'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
    '.xlsx': 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
    '.json': 'application/json', '.csv': 'text/csv', '.dwg': 'application/octet-stream',
    '.dxf': 'application/octet-stream', '.xlsm': 'application/octet-stream',
}
FOLDERS = {'/gabungan/folder', '/arsip/folder', '/riwayat/folder', '/berkas/folder'}


def inside(root, relative):
    """Terima jalur relatif dari URL yang sudah didekode tepat sekali."""
    root = root.resolve()
    path = root
    if relative:
        for name in relative.split('/'):
            if not name or name.startswith(('.', '~')) or any(c in name for c in ('\\', ':', '\x00')):
                raise HTTPException(404)
            path = path / name
            if riwayat.linked(path):
                raise HTTPException(404)
    if not path.resolve().is_relative_to(root):
        raise HTTPException(404)
    return path


def download(path):
    ext = path.suffix.lower()
    if ext not in TYPES or not path.is_file():
        raise HTTPException(404)
    disposition = 'inline' if ext in ('.pdf', '.jpg', '.jpeg', '.png') else 'attachment'
    return FileResponse(path, media_type=TYPES[ext], filename=path.name, content_disposition_type=disposition)


def document(core, user, sid, did):
    try:
        with core.DB.connect() as con:
            access.project(con, user, sid)
            if user['role'] == 'designer':
                kind = con.execute(text('SELECT kind FROM documents WHERE id=:id'), dict(id=did)).scalar()
                access.require(kind in ('cad', 'desain'))
        return download(projects.document(core.STORE, sid, did))
    except (OSError, ValueError):
        raise HTTPException(404) from None


def output(core, user, area, relative):
    roots = core.output_roots()
    if user['role'] == 'super':
        roots['arsip'] = core.STORAGE
    if area not in roots:
        raise HTTPException(404)
    root = roots[area].resolve()
    path = inside(root, relative)
    if user['role'] != 'super':
        folder = path.parent.relative_to(root).as_posix()
        with core.DB.connect() as con:
            if not access.folder_allowed(con, user, area, folder):
                raise HTTPException(404)
            hashes = con.execute(text('''SELECT d.sha256 FROM batches b JOIN documents d ON b.id=d.batch_id
              WHERE b.source_key=:sk AND d.source_name=:name'''),
              dict(sk=access.source_key(area, folder), name=path.name)).scalars().all()
        if not hashes or not path.is_file() or projects.digest(path) not in hashes:
            raise HTTPException(404)
    return download(path)


def folder(core, user, route, data, desktop):
    access.require(user['role'] == 'super')
    roots = core.output_roots()
    roots['arsip'] = core.STORAGE
    if route == '/gabungan/folder':
        area, path = 'hasil', core.collection_folder()
    elif route == '/arsip/folder':
        area, path = 'arsip', core.STORE.folder(data)
    elif route == '/riwayat/folder':
        area = data.get('prefix')
        path = riwayat.result_folder(core.output_roots(), data)
    else:
        area = data.get('area')
        if area not in roots or not isinstance(data.get('path'), str):
            raise HTTPException(404)
        path = inside(roots[area], data['path'])
    root = roots[area].resolve()
    if not path.is_dir() or not path.resolve().is_relative_to(root):
        raise HTTPException(404)
    if desktop and os.name == 'nt' and route != '/berkas/folder':
        os.startfile(str(path))
        return {'ok': True}
    rel = path.resolve().relative_to(root)
    entries = []
    for item in path.iterdir():
        if item.name.startswith(('.', '~')) or riwayat.linked(item):
            continue
        name = (rel / item.name).as_posix()
        if item.is_dir():
            entries.append(dict(name=item.name, path=name))
        elif item.is_file() and item.suffix.lower() in TYPES:
            entries.append(dict(name=item.name, size=item.stat().st_size,
                                url=f'/{area}/file/'+quote(name)))
    entries.sort(key=lambda e: ('url' in e, e['name'].casefold()))
    return dict(area=area, path=rel.as_posix() if rel.parts else '',
                parent='/'.join(rel.parts[:-1]) if rel.parts else None, entries=entries)
