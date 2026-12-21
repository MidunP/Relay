import urllib.request as u,urllib.error as err,urllib.parse as url,threading,hashlib,os,sqlite3,random,hmac,base64
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path
from agent import *
model=dict(enumerate(json.loads(Path('model.json').read_text())))
key=os.getenv('TMS_KEY','')
password=os.getenv('OPS_PASSWORD','')
enabled=os.getenv('ENABLE_EVAL')=='1'
db=sqlite3.connect(os.getenv('DB','relay.db'),check_same_thread=False)
db.execute('create table if not exists chats(id primary key, scope, awb, data, unique(scope,awb))')
lock=threading.RLock()
locks=collections.defaultdict(threading.RLock)
secrets={}
last={}
def scope(k):return hashlib.sha256(k.encode()).hexdigest()
def request(k,path,data=None,idem=None):
    headers={'Authorization':'Bearer '+k,'Content-Type':'application/json'}
    if idem:headers['Idempotency-Key']=idem
    req=u.Request('https://d2fx6o52qv8n2b.cloudfront.net/v1/'+path,None if data is None else json.dumps(data).encode(),headers)
    for n in range(6):
        wait=2**n*.35+random.random()*.3
        with locks[k]:
            time.sleep(max(0,last.get(k,-10)+2.05-time.monotonic()))
            last[k]=time.monotonic()
            try:
                with u.urlopen(req,timeout=10) as res:return json.loads(res.read() or b'{}')
            except err.HTTPError as ex:
                if ex.code==429:wait=max(wait,float(ex.headers.get('Retry-After',5)))
                elif ex.code<500:raise
            except (OSError,ValueError):pass
        if n<5:time.sleep(wait)
    raise RuntimeError()
def save(c):
    with lock,db:db.execute('insert or replace into chats values(?,?,?,?)',(c['id'],c['scope'],c['awb'],json.dumps(c)))
def read(where='1',args=()):
    with lock:return [json.loads(r[0]) for r in db.execute('select data from chats where '+where,args)]
def create(e,k):
    with lock:
        sc=scope(k)
        secrets[sc]=k
        found=read('scope=? and awb=?',(sc,e['awb']))
        if found:return found[0]
        c=start(e)
        c.update(scope=sc,live=bool(k))
        save(c)
        return c
def adapter(c):
    def call(a,d):
        k=secrets[c['scope']]
        if a=='pin':return request(k,'pincodes/'+d)['serviceable'] if k else d[0]!='0'
        save(c)
        if k:
            route={'address_update':'address','opt_out':'opt-out','prepaid':'payment-mode'}.get(a,a)
            request(k,'shipments/'+url.quote(c['awb'],safe='')+'/'+route,d,c['id']+'-'+route)
    return call
def poll():
    while True:
        try:
            page=1
            while page:
                res=request(key,'ndr?status=open&per_page=50&page='+str(page))
                for e in res['data']:create(e,key)
                page=res['next_page']
        except Exception:print('Poll failed, retrying',flush=True)
        time.sleep(300)
def timer():
    while True:
        time.sleep(20)
        with lock:
            for c in read():
                if c['state']=='waiting':
                    n=len(c['events'])
                    tick(c,time.time()-c['events'][0][0])
                    if n!=len(c['events']):save(c)
def public(c):
    return {k:v for k,v in c.items() if k in ['id','awb','brand','state','reason','events','action','live']}
class Handler(BaseHTTPRequestHandler):
    def log_message(self,*args):pass
    def send(self,x,status=200,html=False):
        body=x if html else json.dumps(x).encode()
        self.send_response(status)
        if status==401:self.send_header('WWW-Authenticate','Basic realm="Relay"')
        self.send_header('Content-Type',('text/html' if html else 'application/json')+'; charset=utf-8')
        self.send_header('Cache-Control','no-store')
        self.end_headers()
        self.wfile.write(body)
    def do_GET(self):self.handle_api(False)
    def do_POST(self):self.handle_api(True)
    def handle_api(self,post):
        try:
            path=self.path.split('?')[0]
            ev=path.startswith('/api/eval/')
            if ev and not enabled:return self.send({},404)
            chat=re.fullmatch('/chat/([a-f0-9]{32})(/feed|/messages)?',path)
            if chat:
                cid,route=chat.groups()
                records=read('id=? and scope=?',(cid,scope(key)))
                if not records:return self.send({},404)
                if not post and not route:return self.send(Path('chat.html').read_bytes(),html=True)
                if not post and route=='/feed':return self.send([e for e in records[0]['events'] if e[1]!='system'])
                if not post or route!='/messages':return self.send({},404)
                path='/api/conversations/'+cid+'/messages'
            if not chat and not ev and password and not hmac.compare_digest(self.headers.get('Authorization',''),'Basic '+base64.b64encode(('ops:'+password).encode()).decode()):return self.send({},401)
            if not post:
                if path=='/':return self.send(Path('index.html').read_bytes(),html=True)
                if path=='/api/list':return self.send([public(c) for c in read('scope=?',(scope(key),))])
                return self.send({},404)
            size=int(self.headers.get('Content-Length',0))
            if not 0<size<=8192 or self.headers.get_content_type()!='application/json':return self.send({},400)
            b=json.loads(self.rfile.read(size))
            if path=='/api/eval/conversations':
                k=b['tms_api_key']
                awb=b['awb']
                if not k or not re.fullmatch('[A-Za-z0-9_-]+',awb):raise ValueError()
                e=next(e for e in request(k,'ndr?awb='+awb)['data'] if e['awb']==awb)
                c=create(e,k)
                return self.send(dict(conversation_id=c['id'],messages=[] if c['state']=='blocked' else [dict(text=c['events'][1][2])]))
            match=re.fullmatch('/api/(eval/)?conversations/([a-f0-9]{32})/(messages|takeover|desk)',path)
            if not match:return self.send({},404)
            _,cid,op=match.groups()
            with locks[cid]:
                with lock:
                    c=read('id=?',(cid,))[0]
                    if (ev and op!='messages') or (not ev and c['scope']!=scope(key)):return self.send({},403)
                    n=len(c['events'])
                    if op=='takeover' and c['state'] in ['waiting','active','ops']:
                        c['state']='human'
                        log(c,'system','Desk took over')
                    elif op=='desk' and c['state']=='human':
                        reply={'slot':'reattempt','address':'address_update','review':'ops'}[b['text']]
                        log(c,'desk',say(c,reply))
                    elif op=='messages':
                        t=b['text'].strip()
                        if not t:raise ValueError()
                        if c['state']=='waiting':
                            c['state']='active'
                            save(c)
                if op=='messages':
                    try:turn(c,t,model,adapter(c))
                    except Exception:
                        log(c,'system','TMS unavailable · verify before retry')
                        if c['state']!='blocked':
                            c['state']='review'
                            log(c,'agent',say(c,'ops'))
                        save(c)
                        return self.send(dict(error='Review required'),503)
                save(c)
                self.send(dict(messages=[dict(text=e[2]) for e in c['events'][n:] if e[1]=='agent']))
        except (ValueError,KeyError,IndexError,StopIteration,AttributeError):self.send({},400)
        except Exception:self.send({},502)
if __name__=='__main__':
    secrets[scope(key)]=key
    if key:threading.Thread(target=poll,daemon=True).start()
    else:
        for i,(brand,reason,l) in enumerate(zip(['Wakefit','Plum','boAt','Snitch','Bewakoof'],['CUSTOMER_NOT_REACHABLE','ADDRESS_ISSUE','COD_NOT_READY','CUSTOMER_REFUSED','FUTURE_DELIVERY_REQUESTED'],['en','hi','ta','en','hinglish'])):
            create(dict(awb='DEMO100'+str(i),brand=brand,reason_code=reason,address=dict(city='Mumbai'),customer=dict(preferred_language=l)),key)
    threading.Thread(target=timer,daemon=True).start()
    ThreadingHTTPServer(('0.0.0.0' if password else '127.0.0.1',int(os.getenv('PORT',8080))),Handler).serve_forever()
