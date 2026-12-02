"""Opaque-ID task pool. Only this authority-side CLI opens the local SQLite DB."""
import argparse
from collections import deque
import json
import math
from pathlib import Path
import re
import sqlite3
import sys
import time
import uuid

ID_PATTERN = re.compile(r'^[A-Za-z0-9][A-Za-z0-9_.-]{0,127}$')
SCHEMA = (
    'CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT NOT NULL)',
    '''CREATE TABLE IF NOT EXISTS tasks (
        id TEXT PRIMARY KEY, cpu INTEGER NOT NULL, memory_mb INTEGER NOT NULL,
        estimated_duration_s REAL NOT NULL, state TEXT NOT NULL DEFAULT 'queued',
        created_at REAL NOT NULL, queued_at REAL NOT NULL, attempt_number INTEGER NOT NULL DEFAULT 0,
        current_token TEXT, result_json TEXT, error TEXT)''',
    '''CREATE TABLE IF NOT EXISTS dependencies (
        task_id TEXT NOT NULL REFERENCES tasks(id), dependency_id TEXT NOT NULL REFERENCES tasks(id),
        PRIMARY KEY(task_id,dependency_id))''',
    '''CREATE TABLE IF NOT EXISTS attempts (
        token TEXT PRIMARY KEY, task_id TEXT NOT NULL REFERENCES tasks(id), number INTEGER NOT NULL,
        worker_id TEXT NOT NULL, state TEXT NOT NULL, lease_expires_at REAL NOT NULL,
        started_at REAL NOT NULL, finished_at REAL, result_key TEXT NOT NULL UNIQUE,
        result_dir TEXT NOT NULL, result_json TEXT, error TEXT,
        UNIQUE(task_id,number))''',
    'CREATE INDEX IF NOT EXISTS attempts_worker_state ON attempts(worker_id,state)',
    'CREATE INDEX IF NOT EXISTS tasks_state ON tasks(state)',
)


class PoolError(Exception):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


def _require(condition, code, message):
    if not condition:
        raise PoolError(code, message)


def _json(value):
    try:
        return json.dumps(value, sort_keys=True, separators=(',', ':'), allow_nan=False)
    except (TypeError, ValueError) as exc:
        raise PoolError('INVALID_JSON', str(exc)) from exc


def _id(value, field='id'):
    _require(isinstance(value, str) and ID_PATTERN.fullmatch(value), 'INVALID_ID', field+' must be a safe opaque ID')
    return value


def _resources(value):
    _require(isinstance(value, dict) and set(value)=={'cpu','memory_mb'}, 'INVALID_RESOURCES', 'resources require only cpu and memory_mb')
    _require(all(type(value[k]) is int and value[k]>0 for k in value), 'INVALID_RESOURCES', 'cpu and memory_mb must be positive integers')
    return value


def _positive(value, field):
    _require(type(value) in (int,float) and math.isfinite(value) and value>0, 'INVALID_VALUE', field+' must be positive and finite')
    return float(value)


def _setting(conn, key):
    row=conn.execute('SELECT value FROM settings WHERE key=?',(key,)).fetchone()
    _require(row is not None,'NOT_INITIALIZED','pool settings missing; run init')
    return json.loads(row[0])


def _expire(conn, now):
    # A lost lease does not prove that its process stopped. Keep its reservation.
    expired=conn.execute("SELECT token,task_id FROM attempts WHERE state='running' AND lease_expires_at<=?",(now,)).fetchall()
    for row in expired:
        conn.execute("UPDATE attempts SET state='quarantined',error='lease expired; execution state unknown' WHERE token=?",(row['token'],))
        conn.execute("UPDATE tasks SET state='quarantined',error='lease expired; execution state unknown' WHERE id=? AND current_token=?",(row['task_id'],row['token']))


def _import(conn, payload, now):
    _require(set(payload)=={'tasks'} and isinstance(payload['tasks'],list),'INVALID_IMPORT','import accepts only a tasks list')
    definitions={}
    allowed={'id','resources','dependencies','estimated_duration_s'}
    for item in payload['tasks']:
        _require(isinstance(item,dict) and set(item)==allowed,'INVALID_TASK','task fields must be id/resources/dependencies/estimated_duration_s')
        task_id=_id(item['id']);res=_resources(item['resources']);duration=_positive(item['estimated_duration_s'],'estimated_duration_s')
        deps=item['dependencies']
        _require(isinstance(deps,list) and all(isinstance(d,str) for d in deps),'INVALID_DEPENDENCIES','dependencies must be opaque ID list')
        deps=[_id(d,'dependency') for d in deps]
        _require(len(deps)==len(set(deps)) and task_id not in deps,'INVALID_DEPENDENCIES','duplicate or self dependency')
        _require(task_id not in definitions,'DUPLICATE_ID','duplicate imported ID: '+task_id)
        definitions[task_id]=(res['cpu'],res['memory_mb'],duration,sorted(deps))
    existing={r['id']:r for r in conn.execute('SELECT * FROM tasks')}
    graph={task_id:[] for task_id in existing}
    for row in conn.execute('SELECT task_id,dependency_id FROM dependencies'):graph[row[0]].append(row[1])
    for task_id,(cpu,memory,duration,deps) in definitions.items():
        if task_id in existing:
            old=existing[task_id]
            _require((old['cpu'],old['memory_mb'],old['estimated_duration_s'],sorted(graph[task_id]))==(cpu,memory,duration,deps),'TASK_CONFLICT','immutable task definition differs: '+task_id)
        graph[task_id]=deps
    unknown=sorted({d for deps in graph.values() for d in deps if d not in graph})
    _require(not unknown,'UNKNOWN_DEPENDENCY','unknown dependency IDs: '+','.join(unknown))
    indegree={k:len(v) for k,v in graph.items()};children={k:[] for k in graph}
    for key,deps in graph.items():
        for dep in deps:children[dep].append(key)
    ready=deque(k for k,v in indegree.items() if v==0);seen=0
    while ready:
        key=ready.popleft();seen+=1
        for child in children[key]:
            indegree[child]-=1
            if indegree[child]==0:ready.append(child)
    _require(seen==len(graph),'DEPENDENCY_CYCLE','dependency graph contains a cycle')
    added=[]
    for task_id,(cpu,memory,duration,deps) in definitions.items():
        if task_id not in existing:
            conn.execute('INSERT INTO tasks(id,cpu,memory_mb,estimated_duration_s,created_at,queued_at) VALUES(?,?,?,?,?,?)',(task_id,cpu,memory,duration,now,now));added.append(task_id)
    for task_id in added:
        conn.executemany('INSERT INTO dependencies(task_id,dependency_id) VALUES(?,?)',[(task_id,d) for d in definitions[task_id][3]])
    return dict(imported=len(added),reused=len(definitions)-len(added),ids=sorted(definitions))


def _claim(conn, payload, now):
    worker=_id(payload.get('worker_id'),'worker_id');capacity=_resources(payload.get('capacity'))
    lease=_positive(payload.get('lease_seconds',300),'lease_seconds')
    reserved=conn.execute("SELECT COALESCE(SUM(t.cpu),0),COALESCE(SUM(t.memory_mb),0) FROM attempts a JOIN tasks t ON t.id=a.task_id WHERE a.worker_id=? AND a.state IN ('running','quarantined')",(worker,)).fetchone()
    free_cpu=capacity['cpu']-reserved[0];free_memory=capacity['memory_mb']-reserved[1]
    # Longest estimated run first; one second of waiting adds one priority unit.
    task=conn.execute("""SELECT t.* FROM tasks t WHERE t.state='queued' AND t.cpu<=? AND t.memory_mb<=?
        AND NOT EXISTS (SELECT 1 FROM dependencies d JOIN tasks p ON p.id=d.dependency_id
                        WHERE d.task_id=t.id AND p.state!='complete')
        ORDER BY t.estimated_duration_s + (? - t.queued_at) DESC,t.queued_at,t.id LIMIT 1""",(free_cpu,free_memory,now)).fetchone()
    if task is None:
        return dict(task=None,reason='no_ready_task',reserved_resources=dict(cpu=reserved[0],memory_mb=reserved[1]))
    token=uuid.uuid4().hex;number=task['attempt_number']+1;result_key=task['id']+'/'+token
    result_dir=str(Path(_setting(conn,'result_root'))/task['id']/token)
    conn.execute('INSERT INTO attempts(token,task_id,number,worker_id,state,lease_expires_at,started_at,result_key,result_dir) VALUES(?,?,?,?,?,?,?,?,?)',(token,task['id'],number,worker,'running',now+lease,now,result_key,result_dir))
    conn.execute("UPDATE tasks SET state='running',attempt_number=?,current_token=?,error=NULL,result_json=NULL WHERE id=?",(number,token,task['id']))
    return dict(task=dict(id=task['id'],attempt_token=token,attempt_number=number,worker_id=worker,
                lease_expires_at=now+lease,result_key=result_key,result_dir=result_dir,
                resources=dict(cpu=task['cpu'],memory_mb=task['memory_mb']),estimated_duration_s=task['estimated_duration_s']))


def _active_attempt(conn, payload):
    task_id=_id(payload.get('id'));token=payload.get('attempt_token')
    _require(isinstance(token,str) and re.fullmatch('[0-9a-f]{32}',token),'INVALID_TOKEN','attempt_token must be 32 hex characters')
    task=conn.execute('SELECT * FROM tasks WHERE id=?',(task_id,)).fetchone()
    _require(task is not None,'UNKNOWN_TASK','unknown task: '+task_id)
    _require(task['current_token']==token,'STALE_ATTEMPT','attempt token is no longer current')
    attempt=conn.execute('SELECT * FROM attempts WHERE token=?',(token,)).fetchone()
    _require(task['state']!='quarantined','LEASE_EXPIRED','attempt quarantined; explicit stopped confirmation is required')
    _require(task['state']=='running' and attempt is not None and attempt['state']=='running','STALE_ATTEMPT','attempt is not running')
    return task,attempt


def _update_attempt(conn, action, payload, now):
    task,attempt=_active_attempt(conn,payload);token=attempt['token']
    if action=='heartbeat':
        until=now+_positive(payload.get('lease_seconds',300),'lease_seconds')
        conn.execute('UPDATE attempts SET lease_expires_at=? WHERE token=?',(until,token))
        return dict(id=task['id'],attempt_token=token,lease_expires_at=until)
    if action=='complete':
        result=payload.get('result',{})
        _require(isinstance(result,dict),'INVALID_RESULT','result must be a JSON object')
        result_json=_json(result);state='complete';error=None
    else:
        error=payload.get('error');_require(isinstance(error,str) and bool(error.strip()),'INVALID_ERROR','fail requires an error message')
        result_json=None;state='failed'
    conn.execute('UPDATE attempts SET state=?,finished_at=?,result_json=?,error=? WHERE token=?',(state,now,result_json,error,token))
    conn.execute('UPDATE tasks SET state=?,result_json=?,error=? WHERE id=?',(state,result_json,error,task['id']))
    return dict(id=task['id'],state=state,attempt_token=token,result_key=attempt['result_key'])


def _recover(conn, payload, now):
    task_id=_id(payload.get('id'));reason=payload.get('reason')
    _require(payload.get('confirm_old_execution_stopped') is True and isinstance(reason,str) and bool(reason.strip()),'STOP_CONFIRMATION_REQUIRED','recover requires confirm_old_execution_stopped=true and a reason')
    task=conn.execute('SELECT * FROM tasks WHERE id=?',(task_id,)).fetchone()
    _require(task is not None,'UNKNOWN_TASK','unknown task: '+task_id)
    _require(task['state'] in ('quarantined','failed'),'NOT_RECOVERABLE','only quarantined or failed tasks can be recovered')
    old_token=task['current_token']
    conn.execute("UPDATE attempts SET state='stopped_confirmed',finished_at=?,error=? WHERE token=?",(now,'recovered after stopped confirmation: '+reason,old_token))
    conn.execute("UPDATE tasks SET state='queued',queued_at=?,current_token=NULL,error=NULL,result_json=NULL WHERE id=?",(now,task_id))
    return dict(id=task_id,state='queued',invalidated_attempt_token=old_token)


def _status(conn, payload):
    counts={s:0 for s in ('queued','running','quarantined','complete','failed')}
    counts.update({r[0]:r[1] for r in conn.execute('SELECT state,COUNT(*) FROM tasks GROUP BY state')})
    wanted=payload.get('id')
    if wanted is not None:_id(wanted)
    rows=conn.execute('SELECT * FROM tasks'+(' WHERE id=?' if wanted else '')+' ORDER BY id',(wanted,) if wanted else ()).fetchall()
    if wanted:_require(bool(rows),'UNKNOWN_TASK','unknown task: '+wanted)
    tasks=[]
    for row in rows:
        value=dict(row);value['resources']=dict(cpu=value.pop('cpu'),memory_mb=value.pop('memory_mb'))
        value['dependencies']=[r[0] for r in conn.execute('SELECT dependency_id FROM dependencies WHERE task_id=? ORDER BY dependency_id',(row['id'],))]
        value['result']=json.loads(value.pop('result_json')) if row['result_json'] else None
        token=value.pop('current_token')
        attempt=conn.execute('SELECT worker_id,lease_expires_at,result_key,result_dir FROM attempts WHERE token=?',(token,)).fetchone() if token else None
        value['active_attempt']=dict(attempt) if attempt else None;tasks.append(value)
    return dict(counts=counts,total=sum(counts.values()),tasks=tasks)


def run_pool_action(db_path, action, payload=None):
    """Return action data; raise PoolError(code,message) for a rejected action."""
    payload={} if payload is None else payload
    _require(isinstance(payload,dict),'INVALID_PAYLOAD','payload must be a JSON object')
    _require(action in ('init','import','claim','heartbeat','complete','fail','status','recover'),'UNKNOWN_ACTION','unknown action')
    db=Path(db_path).expanduser().resolve()
    if action=='init':db.parent.mkdir(parents=True,exist_ok=True)
    else:_require(db.is_file(),'NOT_INITIALIZED','pool DB does not exist; run init')
    conn=sqlite3.connect(str(db),timeout=30,isolation_level=None);conn.row_factory=sqlite3.Row
    try:
        conn.execute('PRAGMA foreign_keys=ON');conn.execute('PRAGMA busy_timeout=30000')
        if action=='init':conn.execute('PRAGMA journal_mode=WAL')
        conn.execute('BEGIN IMMEDIATE');now=time.time()
        if action=='init':
            for statement in SCHEMA:conn.execute(statement)
            root=str(Path(payload.get('result_root',db.parent/'results')).expanduser().resolve())
            for key,value in (('schema_version',1),('result_root',root)):
                prior=conn.execute('SELECT value FROM settings WHERE key=?',(key,)).fetchone()
                _require(prior is None or json.loads(prior[0])==value,'INIT_CONFLICT','existing setting differs: '+key)
                conn.execute('INSERT OR IGNORE INTO settings(key,value) VALUES(?,?)',(key,_json(value)))
            conn.commit();return dict(db_path=str(db),result_root=root,schema_version=1)
        _require(_setting(conn,'schema_version')==1,'SCHEMA_MISMATCH','unsupported DB schema')
        _expire(conn,now)
        # Preserve a newly detected quarantine even when this action is rejected.
        conn.execute('SAVEPOINT requested_action')
        try:
            if action=='import':result=_import(conn,payload,now)
            elif action=='claim':result=_claim(conn,payload,now)
            elif action in ('heartbeat','complete','fail'):result=_update_attempt(conn,action,payload,now)
            elif action=='recover':result=_recover(conn,payload,now)
            else:result=_status(conn,payload)
        except PoolError:
            conn.execute('ROLLBACK TO requested_action');conn.execute('RELEASE requested_action');conn.commit();raise
        conn.execute('RELEASE requested_action');conn.commit();return result
    except Exception:
        if conn.in_transaction:conn.rollback()
        raise
    finally:conn.close()


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--db',required=True)
    parser.add_argument('action',choices=('init','import','claim','heartbeat','complete','fail','status','recover','rpc'))
    parser.add_argument('--payload-file',help='Read JSON from this file instead of stdin')
    args=parser.parse_args(argv);action=args.action
    try:
        raw=Path(args.payload_file).read_text(encoding='utf-8-sig') if args.payload_file else (sys.stdin.read() if not sys.stdin.isatty() else '')
        payload=json.loads(raw) if raw.strip() else {}
        if action=='rpc':
            _require(isinstance(payload,dict) and set(payload)=={'action','payload'},'INVALID_RPC','RPC requires action and payload')
            action=payload['action'];payload=payload['payload']
        data=run_pool_action(args.db,action,payload)
        print(_json(dict(ok=True,action=action,data=data)));return 0
    except (PoolError,ValueError,TypeError,OSError,sqlite3.Error) as exc:
        print(json.dumps(dict(ok=False,action=action,error=dict(code=getattr(exc,'code','POOL_ERROR'),message=str(exc))),ensure_ascii=False));return 2


if __name__=='__main__':raise SystemExit(main())
