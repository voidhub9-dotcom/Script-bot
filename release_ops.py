"""Source-only staging and rollback. Never edits environment, data or secrets."""
from __future__ import annotations
import hashlib
import json
import os
import stat
from pathlib import Path, PurePosixPath
import tempfile

PROTECTED = {'.venv', 'venv', 'data', '.git', 'node_modules', '__pycache__'}


def digest(path: Path) -> str | None:
    return hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else None


def checked(root: Path, relative: str) -> Path:
    rel=PurePosixPath(relative)
    if (not rel.parts or rel.is_absolute() or '..' in rel.parts
        or any(part in PROTECTED or part.startswith('.env') for part in rel.parts)):
        raise ValueError(f'protected or invalid source path: {relative}')
    path=root/relative
    for parent in (path,*path.parents):
        if parent==root.parent: break
        if parent.is_symlink(): raise ValueError(f'symlink is not a release target: {relative}')
    if path.exists() and not path.is_file(): raise ValueError(f'non-file target: {relative}')
    return path


def plan(stage: Path, target: Path, manifest: dict) -> list[dict]:
    if stage.resolve()==target.resolve(): raise ValueError('staging must be separate from production')
    if manifest.get('schema')!=1 or not isinstance(manifest.get('files'),list):
        raise ValueError('invalid release manifest')
    changes=[];seen=set()
    for entry in manifest['files']:
        name=entry['path']
        if name in seen:raise ValueError('duplicate manifest path')
        seen.add(name)
        source=checked(stage,name);dest=checked(target,name)
        if digest(source)!=entry['after_sha256']:raise ValueError(f'staged bytes changed: {name}')
        actual=digest(dest)
        if actual not in (entry['before_sha256'],entry['after_sha256']):
            raise ValueError(f'production has different/newer bytes; merge first: {name}')
        if actual!=entry['after_sha256']:changes.append(entry)
    return changes


def atomic_bytes(path: Path, content: bytes):
    path.parent.mkdir(parents=True,exist_ok=True)
    mode=stat.S_IMODE(path.stat().st_mode) if path.exists() else 0o644
    fd,name=tempfile.mkstemp(dir=path.parent,prefix='.release-')
    os.fchmod(fd,mode)
    try:
        with os.fdopen(fd,'wb') as f:f.write(content);f.flush();os.fsync(f.fileno())
        os.replace(name,path)
    finally:
        if os.path.exists(name):os.unlink(name)


def apply(stage: Path, target: Path, manifest: dict, backup: Path) -> list[dict]:
    changes=plan(stage,target,manifest)
    if backup.resolve().is_relative_to(target.resolve()) or backup.resolve().is_relative_to(stage.resolve()):
        raise ValueError('backup must be outside production and staging')
    if backup.exists():raise ValueError('backup path already exists')
    backup.mkdir(parents=True,mode=0o700)
    records=[]
    for entry in changes:
        dest=checked(target,entry['path']);old=dest.read_bytes() if dest.is_file() else None
        if old is not None:atomic_bytes(checked(backup,entry['path']),old)
        records.append({'path':entry['path'],'before_sha256':digest(dest),'after_sha256':entry['after_sha256']})
    state={'schema':1,'target':str(target.resolve()),'files':records}
    atomic_bytes(backup/'rollback.json',json.dumps(state,indent=2).encode())
    committed=[]
    try:
        for entry in changes:
            dest=checked(target,entry['path'])
            if digest(dest)!=entry['before_sha256']:raise ValueError('target changed during deployment')
            atomic_bytes(dest,checked(stage,entry['path']).read_bytes());committed.append(entry)
    except BaseException:
        # Only restore writes performed by this transaction.
        for entry in reversed(committed):
            dest=checked(target,entry['path'])
            if digest(dest)!=entry['after_sha256']:continue
            old=checked(backup,entry['path'])
            if entry['before_sha256'] is None:dest.unlink()
            else:atomic_bytes(dest,old.read_bytes())
        raise
    return records


def rollback(target: Path, backup: Path) -> int:
    state=json.loads((backup/'rollback.json').read_text())
    if state.get('schema')!=1 or state.get('target')!=str(target.resolve()):
        raise ValueError('backup does not belong to this target')
    for entry in state['files']:
        path=checked(target,entry['path'])
        if digest(path) not in (entry['before_sha256'],entry['after_sha256']):
            raise ValueError(f'production changed after install: {entry["path"]}')
        if entry['before_sha256'] is not None and digest(checked(backup,entry['path']))!=entry['before_sha256']:
            raise ValueError('backup hash mismatch')
    count=0
    for entry in reversed(state['files']):
        path=checked(target,entry['path'])
        if digest(path)==entry['before_sha256']:continue
        if entry['before_sha256'] is None:path.unlink()
        else:atomic_bytes(path,checked(backup,entry['path']).read_bytes())
        count+=1
    return count


def main():
    import argparse
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mode',choices=['plan','apply','rollback'])
    parser.add_argument('--target',type=Path,required=True)
    parser.add_argument('--backup',type=Path)
    parser.add_argument('--confirm-service-stopped',action='store_true')
    args=parser.parse_args()
    stage=Path(__file__).resolve().parent
    if args.mode!='plan' and (not args.confirm_service_stopped or args.backup is None):
        parser.error('apply/rollback require --backup and --confirm-service-stopped')
    if args.mode=='rollback':print(json.dumps({'restored':rollback(args.target,args.backup)}));return
    manifest=json.loads((stage/'REVIEW_PATCH_MANIFEST.json').read_text())
    if args.mode=='plan':print(json.dumps({'changes':plan(stage,args.target,manifest)},indent=2))
    else:print(json.dumps({'backup':str(args.backup),'changed':len(apply(stage,args.target,manifest,args.backup))}))


if __name__=='__main__':main()
