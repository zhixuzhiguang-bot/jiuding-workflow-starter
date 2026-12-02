"""Restore one indexed original file after verifying the archive SHA256."""
from pathlib import Path
import argparse,sqlite3,json,hashlib,tarfile,shutil,os
from archive import sha
from contextlib import closing

def restore(root,source,output):
    root=Path(root).resolve();out=Path(output).resolve()
    if out.exists():raise FileExistsError('Choose a new output path')
    with closing(sqlite3.connect((root/'archive_index.sqlite3').as_uri()+'?mode=ro',uri=True)) as db:
        row=db.execute('select chunk,member,bytes from files where remote=?',(source,)).fetchone()
    if row is None:raise KeyError('Original path absent from index')
    chunk,member,size=row
    if Path(chunk).name!=chunk or chunk in ('.','..'):raise ValueError('invalid chunk name')
    proof=json.loads((root/'SHA_VERIFIED.json').read_text(encoding='utf-8'))[chunk]
    archive=root/'chunks'/(chunk+'.tar.gz')
    if not archive.exists():
        tiers=json.loads((root/'TIER_VERIFIED.json').read_text(encoding='utf-8'));archive=Path(tiers[chunk]['archive_path'])
    digest=sha(archive)
    if digest!=proof['sha256']:raise ValueError('Archive SHA mismatch')
    with tarfile.open(archive,'r:gz') as tar:
        entry=tar.getmember(member)
        if not entry.isfile() or entry.size!=size:raise ValueError('member type/size mismatch')
        out.parent.mkdir(parents=True,exist_ok=True)
        created=False
        try:
            with tar.extractfile(entry) as src,out.open('xb') as dst:
                created=True;shutil.copyfileobj(src,dst);dst.flush();os.fsync(dst.fileno())
            if out.stat().st_size!=size:raise ValueError('restored size mismatch')
        except BaseException:
            if created:out.unlink()
            raise
    return dict(original=source,restored=str(out),archive=str(archive),archive_sha256=digest,bytes=size)

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--archive-root',required=True);p.add_argument('--source',required=True,help='Exact original absolute path from the index');p.add_argument('--output',required=True);a=p.parse_args()
    print(json.dumps(restore(a.archive_root,a.source,a.output)))
