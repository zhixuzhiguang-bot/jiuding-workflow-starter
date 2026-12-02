"""Read-only Slurm snapshot through an existing OpenSSH host alias."""
import argparse,datetime,hashlib,json,re,subprocess
from pathlib import Path
def command(jobs):
 if any(not re.fullmatch(r'[0-9]+(?:_[0-9]+)?',j) for j in jobs):raise ValueError('job IDs must be numeric or array task IDs')
 lines=['set -eu','date -u +%FT%TZ','squeue --me --noheader --format="%i|%T|%M|%l|%C|%R"']
 if jobs:lines.append('sacct --jobs='+','.join(jobs)+' --noheader --parsable2 --format=JobID,State,ExitCode,Elapsed,Timelimit')
 return '\n'.join(lines)+'\n'
def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--host',required=True);p.add_argument('--job',action='append',default=[]);p.add_argument('--output',type=Path,required=True);p.add_argument('--dry-run',action='store_true');a=p.parse_args()
 if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._-]*',a.host):p.error('use a configured SSH alias without shell metacharacters')
 payload=command(a.job)
 if a.dry_run:print(payload);return
 start=datetime.datetime.now(datetime.timezone.utc).isoformat()
 r=subprocess.run(['ssh','-o','BatchMode=yes','-o','StrictHostKeyChecking=yes',a.host,'bash','-s'],input=payload,text=True,capture_output=True,timeout=120)
 receipt={'started_at':start,'host_alias':a.host,'command_sha256':hashlib.sha256(payload.encode()).hexdigest(),'exit_code':r.returncode,'stdout':r.stdout,'stderr':r.stderr}
 a.output.parent.mkdir(parents=True,exist_ok=True);a.output.write_text(json.dumps(receipt,indent=2),encoding='utf-8')
 raise SystemExit(r.returncode)
if __name__=='__main__':main()
