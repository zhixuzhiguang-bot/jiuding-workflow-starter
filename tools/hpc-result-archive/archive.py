"""Create an indexed, SHA256-verified local archive of regular files."""
import argparse,hashlib,json,os,sqlite3,tarfile,tempfile,shutil
from contextlib import closing
from pathlib import Path

def sha(path):
    h=hashlib.sha256()
    with Path(path).open('rb') as f:
        for data in iter(lambda:f.read(4*1024**2),b''):h.update(data)
    return h.hexdigest()

def create(source,destination):
    source=Path(source).resolve();destination=Path(destination).resolve()
    if not source.is_dir():raise ValueError('source must be an existing directory')
    if destination.exists():raise FileExistsError(destination)
    if destination.is_relative_to(source):raise ValueError('archive destination must be outside source')
    paths=sorted(source.rglob('*'))
    if any(p.is_symlink() for p in paths):raise ValueError('source contains symlinks; select regular-file inputs')
    paths=[p for p in paths if p.is_file()]
    destination.parent.mkdir(parents=True,exist_ok=True)
    stage=Path(tempfile.mkdtemp(prefix='.archive-',dir=destination.parent))
    try:
        (stage/'chunks').mkdir();chunk='chunk000001';archive=stage/'chunks'/(chunk+'.tar.gz')
        rows=[]
        with tarfile.open(archive,'w:gz') as tar:
            for path in paths:
                before=path.stat();member=path.relative_to(source).as_posix();digest=sha(path)
                tar.add(path,arcname=member,recursive=False)
                after=path.stat()
                if (before.st_size,before.st_mtime_ns)!=(after.st_size,after.st_mtime_ns):raise RuntimeError('source changed while packing')
                rows.append((str(path),chunk,member,before.st_size,digest))
        # Read back each member and compare the original byte digest.
        with tarfile.open(archive,'r:gz') as tar:
            for _,_,member,size,digest in rows:
                with tar.extractfile(member) as f:
                    h=hashlib.sha256()
                    for block in iter(lambda:f.read(4*1024**2),b''):h.update(block)
                if h.hexdigest()!=digest:raise RuntimeError('packed member mismatch')
        with closing(sqlite3.connect(stage/'archive_index.sqlite3')) as db:
            db.execute('CREATE TABLE files (remote TEXT PRIMARY KEY, chunk TEXT, member TEXT, bytes INTEGER, sha256 TEXT)')
            db.executemany('INSERT INTO files VALUES (?,?,?,?,?)',rows)
            db.commit()
        proof={chunk:dict(sha256=sha(archive),files=len(rows),bytes=sum(r[3] for r in rows))}
        (stage/'SHA_VERIFIED.json').write_text(json.dumps(proof,indent=2),encoding='utf-8')
        (stage/'chunks'/(chunk+'.manifest.json')).write_text(json.dumps([dict(source=r[0],member=r[2],bytes=r[3],sha256=r[4]) for r in rows],indent=2),encoding='utf-8')
        os.rename(stage,destination)
        return dict(status='created',archive_root=str(destination),files=len(rows),sha256=proof[chunk]['sha256'])
    except BaseException:
        shutil.rmtree(stage);raise

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--source',required=True);p.add_argument('--archive-root',required=True);a=p.parse_args()
    print(json.dumps(create(a.source,a.archive_root)))
