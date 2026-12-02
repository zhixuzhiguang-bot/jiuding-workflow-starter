"""App-owned MSAL public-client login; Windows DPAPI encrypted cache. No token output."""
import argparse,json,os,uuid,datetime
from pathlib import Path
SCOPES=['https://graph.microsoft.com/Mail.Read']
def config(path):
    c=json.loads(Path(path).read_text(encoding='utf-8-sig'))
    if c.get('auth_backend','msal') not in ('msal','powershell'):raise ValueError('unknown auth_backend')
    if c.get('auth_backend','msal')=='msal':
        for field in ('client_id','tenant_id'):
            try:uuid.UUID(c.get(field,''))
            except ValueError:raise ValueError('Missing valid '+field+' for optional MSAL registration route')
    if '@' not in c.get('account','') or c['account'].endswith('@example.org'):raise ValueError('Configure your mailbox account')
    stamp=datetime.datetime.fromisoformat(c.get('baseline_utc','').replace('Z','+00:00'))
    if stamp.tzinfo is None:raise ValueError('baseline_utc must have a timezone')
    if c.get('auth_backend')=='powershell':
        for field in ('tenant_id','expected_account_id'):uuid.UUID(c.get(field,''))
    root=Path(c.get('state_dir','state'))
    c['state_dir']=str(root if root.is_absolute() else Path(path).resolve().parent/root)
    if int(c.get('interval_seconds',1800)) not in (1800,3600):raise ValueError('invalid poll interval')
    return c
def get_token(c,interactive=False):
    if os.name!='nt':raise RuntimeError('This deployment requires Windows DPAPI encrypted MSAL cache')
    import msal
    from msal_extensions import FilePersistenceWithDataProtection,PersistedTokenCache
    root=Path(c['state_dir']);root.mkdir(parents=True,exist_ok=True)
    persistence=FilePersistenceWithDataProtection(str(root/'msal_cache.dpapi'))
    cache=PersistedTokenCache(persistence)
    app=msal.PublicClientApplication(c['client_id'],authority='https://login.microsoftonline.com/'+c['tenant_id'],token_cache=cache)
    accounts=app.get_accounts(username=c['account'])
    result=app.acquire_token_silent(SCOPES,account=accounts[0]) if len(accounts)==1 else None
    if interactive and not result:
        result=app.acquire_token_interactive(scopes=SCOPES,login_hint=c['account'],prompt='select_account')
    if not result or 'access_token' not in result:
        # Return only machine error code, never token/result dictionary.
        raise RuntimeError('MSAL login required: '+str((result or {}).get('error','interaction_required')))
    username=result.get('id_token_claims',{}).get('preferred_username','')
    if username.lower()!=c['account'].lower():raise RuntimeError('signed-in account does not match required mailbox')
    return result['access_token']
def main():
    p=argparse.ArgumentParser();p.add_argument('--config',type=Path,required=True);p.add_argument('--check-config',action='store_true');a=p.parse_args()
    c=config(a.config)
    if a.check_config:print(json.dumps({'status':'config_valid','account':c['account'],'scopes':SCOPES}));return
    if c.get('auth_backend')=='powershell':raise RuntimeError('Run the documented one-time Connect-MgGraph login first')
    get_token(c,interactive=True)
    print(json.dumps({'status':'login_success','account':c['account'],'cache':'Windows DPAPI encrypted','scopes':SCOPES}))
if __name__=='__main__':
    try:main()
    except Exception as e:print(json.dumps({'status':'blocked','error':str(e)}));raise SystemExit(2)
