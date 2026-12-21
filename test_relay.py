import os,unittest,threading,json,datetime
from unittest.mock import patch,MagicMock
os.environ.update(DB=':memory:',ENABLE_EVAL='1',TMS_KEY='',OPS_PASSWORD='')
import server as s
class Checks(unittest.TestCase):
    def setUp(self):
        self.e=dict(awb='TEST',brand='Pilot',customer={},address={'city':'Delhi'},reason_code='CUSTOMER_NOT_REACHABLE')
        self.c=s.start(self.e)
        self.api=MagicMock()
    def turn(self,t):s.turn(self.c,t,s.model,self.api)
    def test_stop(self):
        self.turn('STOP')
        self.turn('Yes')
        self.api.assert_called_once_with('opt_out',{})
        self.assertEqual(self.c['state'],'blocked')
    def test_desk(self):
        self.c['state']='human'
        self.turn('tomorrow morning')
        self.assertEqual(self.c['events'][-1][1],'customer')
    def test_reminder(self):
        for t in [1800,1805,3600,4200]:s.tick(self.c,t)
        self.assertEqual(len(self.c['events']),4)
        self.assertEqual(self.c['state'],'ops')
    @patch('agent.today',return_value=datetime.date(2026,12,26))
    def test_sunday(self,_):
        self.turn('Tomorrow morning')
        self.turn('yes')
        self.api.assert_not_called()
    def test_pin(self):
        self.api.return_value=False
        self.turn('Flat 7, Gandhi Road, near Bank, 110001')
        self.turn('yes')
        self.api.assert_called_once_with('pin','110001')
    @patch('server.time.sleep')
    @patch('server.u.urlopen')
    def test_lost_response(self,open_,sleep):
        seen=set()
        def transport(req,**kw):
            seen.add(req.get_header('Idempotency-key'))
            if open_.call_count==1:raise TimeoutError()
            res=MagicMock()
            res.__enter__.return_value.read.return_value=b'{}'
            return res
        open_.side_effect=transport
        s.request('test','shipments/TEST/reattempt',{},'stable')
        self.assertEqual(open_.call_count,2)
        self.assertEqual(seen,{'stable'})
    @patch('agent.today',return_value=datetime.date(2026,12,21))
    def test_http(self,_):
        with s.ThreadingHTTPServer(('127.0.0.1',0),s.Handler) as http,patch('server.request',return_value={'data':[self.e]}) as req:
            threading.Thread(target=http.serve_forever,daemon=True).start()
            root='http://127.0.0.1:%d'%http.server_port
            def post(path,b):
                return json.load(s.u.urlopen(s.u.Request(root+'/api/eval/conversations'+path,json.dumps(b).encode(),{'Content-Type':'application/json'})))
            try:
                self.assertIn(b'Relay',s.u.urlopen(root).read())
                cid=post('',dict(awb='TEST',tms_api_key='demo'))['conversation_id']
                for t in ['kal shaam','no','yes','tomorrow morning','yes','yes']:post('/'+cid+'/messages',dict(text=t))
                self.assertEqual(req.call_count,2)
                self.assertEqual(req.call_args.args[2]['slot'],'morning')
            finally:http.shutdown()
