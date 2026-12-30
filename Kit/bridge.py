"""Local read-only Board A observer. Does not write to either serial port."""
import argparse, datetime, json, pathlib, threading, time, uuid
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer

def parse(s):
    f=s.split()
    if len(f)!=8 or f[0]!='B' or not f[1].replace('_','').isalpha():return
    try: wet,k,mv,ma,pwm,t=map(int,f[2:])
    except ValueError:return
    if wet not in (0,1) or not 0<=k<=100 or not 0<=pwm<=100 or t<0:return
    return dict(state=f[1],float_raw=wet,knob_pct=k,bus_mV=mv,current_mA=ma,pwm_pct=pwm,pulses_total=t,litres=None)

class Handler(BaseHTTPRequestHandler):
    def log_message(self,*args):pass
    def do_GET(self):
        if self.path=='/':
            body=pathlib.Path(__file__).with_name('monitor.html').read_bytes()
            mime='text/html; charset=utf-8'
        elif self.path=='/latest':
            ts,row=latest
            body=json.dumps(dict(source=mode,stale=time.monotonic()-ts>1.2 or row is None,sample=row)).encode()
            mime='application/json'
        else:return self.send_error(404)
        self.send_response(200)
        self.send_header('Content-Type',mime)
        self.send_header('Cache-Control','no-store')
        self.send_header('Content-Length',str(len(body)))
        self.end_headers();self.wfile.write(body)

def replay():
    for s in pathlib.Path(__file__).with_name('sample.txt').read_text().splitlines():
        time.sleep(.5);yield s

def live(port):
    import serial
    with serial.Serial(port,115200,timeout=1) as dev:
        while True:yield dev.readline().decode('ascii','replace').strip()

if __name__=='__main__':
    p=argparse.ArgumentParser()
    m=p.add_mutually_exclusive_group(required=True)
    m.add_argument('--port');m.add_argument('--replay',action='store_true')
    p.add_argument('--booking',required=True)
    args=p.parse_args()
    mode='REPLAY' if args.replay else 'USB_A'
    latest=(0,None)
    session=uuid.uuid4().hex
    server=ThreadingHTTPServer(('127.0.0.1',8765),Handler)
    threading.Thread(target=server.serve_forever,daemon=True).start()
    print('http://127.0.0.1:8765/  |  '+mode+'  |  '+session+'.jsonl',flush=True)
    with open(session+'.jsonl','x',encoding='utf8') as log:
        for seq,line in enumerate(replay() if args.replay else live(args.port)):
            row=parse(line)
            if not row:continue
            row.update(session=session,seq=seq,booking_ref=args.booking,source=mode,
                       received_at=datetime.datetime.now(datetime.timezone.utc).isoformat())
            print(json.dumps(row),file=log,flush=True)
            latest=(time.monotonic(),row)
        print('Replay ended. Monitor will show STALE. Ctrl+C to quit.',flush=True)
        threading.Event().wait()
