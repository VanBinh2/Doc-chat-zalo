import json, urllib.request, hashlib, time, re
from pathlib import Path
P=Path(__file__).parent

def http(url,data=None,method=None,token=None):
    headers={'Content-Type':'application/json'}
    if token: headers['Authorization']='Bearer '+token
    req=urllib.request.Request(url,data=None if data is None else json.dumps(data).encode(),headers=headers,method=method)
    with urllib.request.urlopen(req,timeout=15) as r: return json.load(r)

def request(path,data=None):
    c=json.loads((P/'config.json').read_text(encoding='utf-8'))
    project=c['firebase_project']; key=c['firebase_key']
    if not re.fullmatch('[a-z0-9-]+',project) or not key: raise ValueError('Chưa cấu hình Firebase')
    auth=http('https://identitytoolkit.googleapis.com/v1/accounts:signInWithPassword?key='+key,{'email':c['firebase_email'],'password':c['firebase_password'],'returnSecureToken':True})
    base='https://firestore.googleapis.com/v1/projects/'+project+'/databases/(default)/documents/users/'+auth['localId']; token=auth['idToken']
    def put(url,obj): return http(url,{'fields':{'payload':{'stringValue':json.dumps(obj,ensure_ascii=False)}}},'PATCH',token)
    def unpack(obj): return json.loads(obj['fields']['payload']['stringValue'])
    if path=='/settings':
        url=base+'/settings/main'
        return put(url,data) if data is not None else unpack(http(url,token=token))
    if path=='/deals':
        if data is not None:
            ident=hashlib.sha256((data['group']+'\n'+data['message']).encode()).hexdigest()
            return put(base+'/deals/'+ident,data)
        return [unpack(x) for x in http(base+'/deals?pageSize=100',token=token).get('documents',[])]
    raise ValueError('Unknown path')
