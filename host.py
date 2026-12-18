"""InputBridge host: accepts an authenticated manual-input stream and emits HID.
Never executes commands, logs key contents, or sends automatic gameplay inputs."""
import datetime, hashlib, hmac, ipaddress, json, os, secrets, socket, ssl, threading, time
from pathlib import Path
import hid
from reports import *
from protocol import *
from winutil import *
from cryptography import x509
from cryptography.x509.oid import NameOID
from cryptography.hazmat.primitives import hashes,serialization
from cryptography.hazmat.primitives.asymmetric import ec

BASE=Path(__file__).resolve().parent
PORT=28760
CFG=BASE/"host-config.json"
PAIR=BASE/"pairing.json"
CERT=BASE/"host-cert.pem"
PRIV=BASE/"host-key.pem"
def configure():
    if CFG.exists() and PAIR.exists() and CERT.exists() and PRIV.exists():
        return json.loads(CFG.read_text()),json.loads(PAIR.read_text())
    print("Enter this gaming PC's ZeroTier IPv4 (or private LAN IPv4).")
    addr=input("Host IPv4: ").strip()
    ip=ipaddress.IPv4Address(addr)
    if not (ip.is_private or ip in ipaddress.ip_network("100.64.0.0/10")) or ip.is_loopback or ip.is_link_local or ip.is_unspecified:
        raise ValueError("Choose a reachable private/overlay IPv4; no public bind.")
    key=ec.generate_private_key(ec.SECP256R1())
    name=x509.Name([x509.NameAttribute(NameOID.COMMON_NAME,"InputBridge local host")])
    now=datetime.datetime.now(datetime.timezone.utc)
    cert=(x509.CertificateBuilder().subject_name(name).issuer_name(name)
        .public_key(key.public_key()).serial_number(x509.random_serial_number())
        .not_valid_before(now-datetime.timedelta(minutes=5))
        .not_valid_after(now+datetime.timedelta(days=365))
        .add_extension(x509.SubjectAlternativeName([x509.IPAddress(ip)]),critical=False)
        .sign(key,hashes.SHA256()))
    PRIV.write_bytes(key.private_bytes(serialization.Encoding.PEM,serialization.PrivateFormat.PKCS8,serialization.NoEncryption()))
    CERT.write_bytes(cert.public_bytes(serialization.Encoding.PEM))
    cfg={"bind":addr,"port":PORT,"target_executables":["aion2.exe"]}
    pair={"host":addr,"port":PORT,"token":secrets.token_hex(32),
          "fingerprint":cert.fingerprint(hashes.SHA256()).hex(),
          "client_executables":["parsecd.exe","parsec.exe"]}
    CFG.write_text(json.dumps(cfg,indent=2),encoding="utf-8")
    PAIR.write_text(json.dumps(pair,indent=2),encoding="utf-8")
    return cfg,pair

class Driver:
    def __init__(self):
        found=[d for d in hid.enumerate(VID,PID)
               if d.get("usage_page")==USAGE_PAGE and d.get("usage")==CONTROL_USAGE]
        if len(found)!=1: raise RuntimeError(f"FakerInput control devices found: {len(found)}")
        self.dev=hid.device()
        self.dev.open_path(found[0]["path"])
    def send(self,data):
        n=self.dev.write(envelope(data))
        if n!=CONTROL_SIZE: raise OSError("FakerInput write failed")
    def close(self): self.dev.close()

class Forwarder:
    def __init__(self,drv):
        self.drv=drv; self.mod=0; self.keys=set(); self.buttons=0
        self.mode="relative"; self.dirty=False; self.wheel=[0,0]
    def reset(self):
        if self.dirty:
            self.drv.send(keyboard())
            self.drv.send(relative())
            if self.mode=="absolute":
                x,y=point()
                self.drv.send(absolute(0,coordinate(x,metrics(0)),coordinate(y,metrics(1))))
        self.mod=0; self.keys.clear(); self.buttons=0; self.dirty=False
        self.wheel=[0,0]
    def key(self,a,b,c,d):
        h=usage(a,bool(b&2),c)
        if not h: return
        before=keyboard(self.mod,self.keys)
        if 0xe0<=h<=0xe7:
            bit=1<<(h-0xe0)
            self.mod=self.mod|bit if d else self.mod&~bit
        elif d: self.keys.add(h)
        else: self.keys.discard(h)
        after=keyboard(self.mod,self.keys)
        if after!=before:
            self.dirty=True; self.drv.send(after)
    def mouse(self,kind,x,y,flags,data):
        mode="absolute" if kind==ABS_MOUSE else "relative"
        if mode!=self.mode and self.dirty:
            self.reset()
        self.mode=mode
        for down,up,mask in ((1,2,1),(4,8,2),(16,32,4),(64,128,8),(256,512,16)):
            if flags&down:self.buttons|=mask
            if flags&up:self.buttons&=~mask
        for i,flag in enumerate((0x400,0x800)):
            if flags&flag:self.wheel[i]+=data
        steps=[int(v/120) for v in self.wheel]
        for i in range(2):self.wheel[i]-=steps[i]*120
        self.dirty=True
        if mode=="relative":
            self.drv.send(relative(self.buttons,x,y,steps[0],steps[1]))
        else:
            self.drv.send(absolute(self.buttons,round(clamp(x,0,65535)*32767/65535),
                                  round(clamp(y,0,65535)*32767/65535),steps[0]))
            if steps[1]: self.drv.send(relative(horizontal=steps[1]))

def serve():
    cfg,pair=configure()
    targets={n.lower() for n in cfg["target_executables"]}
    context=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.minimum_version=ssl.TLSVersion.TLSv1_2
    context.load_cert_chain(str(CERT),str(PRIV))
    print("Copy pairing.json to the client PC; keep it private. Do NOT copy host-key.pem.")
    drv=Driver()
    state=Forwarder(drv)
    print("FakerInput control device opened.")
    status={"allow":False,"hwnd":None,"stop":False}
    def watch():
        while not status["stop"]:
            h=foreground()
            status["allow"]=executable(h) in targets
            status["hwnd"]=h
            time.sleep(.045)
    threading.Thread(target=watch,daemon=True).start()
    try:
        with socket.socket() as listener:
            listener.bind((cfg["bind"],int(cfg["port"])))
            listener.listen(1)
            listener.settimeout(.5)
            print(f"Listening on {cfg['bind']}:{cfg['port']}; game foreground only.",flush=True)
            print("Close this window or Ctrl+C to stop.")
            while True:
                try: raw,peer=listener.accept()
                except socket.timeout: continue
                try:
                    raw.settimeout(3)
                    raw.setsockopt(socket.IPPROTO_TCP,socket.TCP_NODELAY,1)
                    with context.wrap_socket(raw,server_side=True) as conn:
                        supplied=read_exact(conn,32)
                        if not hmac.compare_digest(supplied,bytes.fromhex(pair["token"])):
                            print("Unauthenticated connection rejected.",flush=True)
                            continue
                        conn.sendall(b"OK")
                        conn.settimeout(1.5)
                        print("Authenticated client connected.",flush=True)
                        while True:
                            kind,a,b,c,d=decode(conn)
                            permitted=status["allow"] and foreground()==status["hwnd"]
                            if not permitted or kind==RESET:
                                state.reset()
                                continue
                            if kind==HEARTBEAT:continue
                            if kind==KEY:
                                if not(0<=a<=0xffff and 0<=b<=7 and 0<=c<=255 and d in (0,1)):
                                    raise ValueError("Bad event")
                                state.key(a,b,c,d)
                            elif kind in (MOUSE,ABS_MOUSE):
                                if not(0<=c<=0xfff and -32768<=d<=32767):
                                    raise ValueError("Bad mouse event")
                                state.mouse(kind,a,b,c,d)
                            else: raise ValueError("Bad event type")
                except (OSError,ValueError,EOFError) as e:
                    # Do not log event payloads, key codes, or coordinates.
                    print(f"Connection ended ({type(e).__name__}).",flush=True)
                finally:
                    raw.close()
                    state.reset()
    finally:
        status["stop"]=True
        try: state.reset()
        finally: drv.close()

if __name__=="__main__":
    try: serve()
    except KeyboardInterrupt: print("\nStopped.")
    except Exception as e:
        print(f"Host could not continue: {type(e).__name__}: {e}")
        input("Press Enter to close.")
