"""Relay only manually generated raw input while the official remote client is foreground."""
import hashlib,hmac,json,queue,socket,ssl,threading,time
from pathlib import Path
from protocol import *
from winutil import *

BASE=Path(__file__).resolve().parent
cfg=json.loads((BASE/"pairing.json").read_text(encoding="utf-8"))
allowed={n.lower() for n in cfg.get("client_executables",["parsecd.exe","parsec.exe"])}
stop=threading.Event()
packets=queue.Queue(maxsize=1024)
state={"hwnd":None,"active":False,"armed":True,"connected":False}
state_lock=threading.Lock()

class HEADER(C.Structure):
    _fields_=[("type",W.DWORD),("size",W.DWORD),("device",W.HANDLE),("param",W.WPARAM)]
class RAWKEY(C.Structure):
    _fields_=[("scan",W.USHORT),("flags",W.USHORT),("reserved",W.USHORT),
              ("vk",W.USHORT),("message",W.UINT),("extra",W.ULONG)]
class BTNS(C.Structure):
    _fields_=[("flags",W.USHORT),("data",W.USHORT)]
class BUTTONUNION(C.Union):
    _anonymous_=("fields",)
    _fields_=[("all",W.ULONG),("fields",BTNS)]
class RAWMOUSE(C.Structure):
    _anonymous_=("buttons",)
    _fields_=[("flags1",W.USHORT),("buttons",BUTTONUNION),("rawbuttons",W.ULONG),
              ("x",W.LONG),("y",W.LONG),("extra",W.ULONG)]
class RAWDEV(C.Structure):
    _fields_=[("page",W.USHORT),("usage",W.USHORT),("flags",W.DWORD),("target",W.HWND)]
WNDPROC=C.WINFUNCTYPE(LRESULT,W.HWND,W.UINT,W.WPARAM,W.LPARAM)
class WNDCLASS(C.Structure):
    _fields_=[("style",W.UINT),("proc",WNDPROC),("clsExtra",C.c_int),("wndExtra",C.c_int),
             ("instance",W.HINSTANCE),("icon",W.HANDLE),("cursor",W.HANDLE),
             ("background",W.HANDLE),("menu",W.LPCWSTR),("name",W.LPCWSTR)]
getraw=bind(u,"GetRawInputData",[W.HANDLE,W.UINT,C.c_void_p,C.POINTER(W.UINT),W.UINT],W.UINT)
register_raw=bind(u,"RegisterRawInputDevices",[C.POINTER(RAWDEV),W.UINT,W.UINT],W.BOOL)
register_class=bind(u,"RegisterClassW",[C.POINTER(WNDCLASS)],W.ATOM)
create_window=bind(u,"CreateWindowExW",[W.DWORD,W.LPCWSTR,W.LPCWSTR,W.DWORD,C.c_int,C.c_int,
                   C.c_int,C.c_int,W.HWND,W.HMENU,W.HINSTANCE,C.c_void_p],W.HWND)
default=bind(u,"DefWindowProcW",[W.HWND,W.UINT,W.WPARAM,W.LPARAM],LRESULT)
getmsg=bind(u,"GetMessageW",[C.POINTER(W.MSG),W.HWND,W.UINT,W.UINT],C.c_int)
dispatch=bind(u,"DispatchMessageW",[C.POINTER(W.MSG)],LRESULT)
translate=bind(u,"TranslateMessage",[C.POINTER(W.MSG)],W.BOOL)
destroy=bind(u,"DestroyWindow",[W.HWND],W.BOOL)
module=bind(k,"GetModuleHandleW",[W.LPCWSTR],W.HMODULE)
post=bind(u,"PostMessageW",[W.HWND,W.UINT,W.WPARAM,W.LPARAM],W.BOOL)

def clear_queue():
    try:
        while True:packets.get_nowait()
    except queue.Empty:pass

def reset_queue():
    clear_queue()
    try:packets.put_nowait(encode(RESET))
    except queue.Full:pass

def send_event(data):
    with state_lock:
        if not state["active"] or not state["armed"] or not state["connected"]:return
        try:packets.put_nowait(data)
        except queue.Full:
            state["active"]=False
            state["armed"]=False
            reset_queue()
            print("Input queue full; relay disabled. Restart to re-arm.",flush=True)

@WNDPROC
def proc(hwnd,msg,wp,lp):
    if msg==0xff: # WM_INPUT
        # Avoid reading event payloads unless our selected foreground window is active.
        if state["active"] and state["armed"] and state["connected"] and foreground()==state["hwnd"]:
            try:
                size=W.UINT(0)
                if getraw(C.c_void_p(lp),0x10000003,None,C.byref(size),C.sizeof(HEADER))==0xffffffff:
                    return default(hwnd,msg,wp,lp)
                if 0<size.value<=4096:
                    b=C.create_string_buffer(size.value)
                    got=getraw(C.c_void_p(lp),0x10000003,b,C.byref(size),C.sizeof(HEADER))
                    if got!=0xffffffff and got>=C.sizeof(HEADER):
                        head=HEADER.from_buffer_copy(b)
                        off=C.sizeof(HEADER)
                        if head.type==1 and got>=off+C.sizeof(RAWKEY):
                            e=RAWKEY.from_buffer_copy(b,off)
                            if e.vk==0x7b and not e.flags&1:
                                with state_lock:
                                    state["armed"]=False; state["active"]=False; reset_queue()
                                print("F12: relay disabled; restart client to re-arm.",flush=True)
                            elif e.vk!=255 and e.vk!=0x7b:
                                send_event(encode(KEY,e.scan,e.flags&7,e.vk,0 if e.flags&1 else 1))
                        elif head.type==0 and got>=off+C.sizeof(RAWMOUSE):
                            e=RAWMOUSE.from_buffer_copy(b,off)
                            if e.x or e.y or e.flags:
                                send_event(encode(ABS_MOUSE if e.flags1&1 else MOUSE,e.x,e.y,e.flags&0xfff,C.c_short(e.data).value))
            except Exception:
                with state_lock:
                    state["armed"]=False; state["active"]=False; reset_queue()
                print("Capture error; relay disabled.",flush=True)
    return default(hwnd,msg,wp,lp)

def focus_monitor():
    previous=None
    while not stop.wait(.025):
        h=foreground()
        permit=h if executable(h) in allowed else None
        with state_lock:
            if permit!=previous:
                state["hwnd"]=permit
                state["active"]=bool(permit and state["armed"])
                reset_queue()
                previous=permit

def network():
    # Server identity is pinned before sending any pairing secret or input.
    context=ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    context.minimum_version=ssl.TLSVersion.TLSv1_2
    context.check_hostname=False
    context.verify_mode=ssl.CERT_NONE
    token=bytes.fromhex(cfg["token"])
    fingerprint=cfg["fingerprint"].lower()
    while not stop.is_set():
        try:
            print("Connecting to InputBridge host...",flush=True)
            with socket.create_connection((cfg["host"],int(cfg["port"])),timeout=3) as raw:
                raw.setsockopt(socket.IPPROTO_TCP,socket.TCP_NODELAY,1)
                with context.wrap_socket(raw,server_hostname=cfg["host"]) as conn:
                    actual=hashlib.sha256(conn.getpeercert(binary_form=True)).hexdigest()
                    if not hmac.compare_digest(actual,fingerprint):
                        raise ValueError("Host certificate mismatch")
                    conn.sendall(token)
                    if read_exact(conn,2)!=b"OK":raise ValueError("Pairing rejected")
                    conn.settimeout(1.5)
                    with state_lock:
                        reset_queue();state["connected"]=True
                    print("Paired and connected. Focus Parsec to forward input. F12 stops forwarding.",flush=True)
                    while not stop.is_set():
                        try: packet=packets.get(timeout=.20)
                        except queue.Empty: packet=encode(HEARTBEAT)
                        # Batch already pending frames to avoid unnecessary overhead.
                        batch=[packet]
                        # Give high-rate mouse reports a brief batching window.
                        if packet[0]==MOUSE: time.sleep(.003)
                        for _ in range(63):
                            try:batch.append(packets.get_nowait())
                            except queue.Empty:break
                        # Coalesce only contiguous move-only relative events; never
                        # move across a key, button, wheel, or reset boundary.
                        compact=[]
                        for frame in batch:
                            kind,x,y,flags,data=FRAME.unpack(frame)
                            if kind==MOUSE and flags==0 and data==0 and compact:
                                pk,px,py,pf,pd=FRAME.unpack(compact[-1])
                                if pk==MOUSE and not pf and not pd and abs(px+x)<=32767 and abs(py+y)<=32767:
                                    compact[-1]=encode(MOUSE,px+x,py+y,0,0)
                                    continue
                            compact.append(frame)
                        conn.sendall(b"".join(compact))
                    conn.sendall(encode(RESET))
        except (OSError,EOFError,ValueError) as e:
            print(f"Host unavailable: {e}",flush=True)
        finally:
            with state_lock:
                state["connected"]=False; reset_queue()
        stop.wait(2)

def run():
    instance=module(None)
    cls=WNDCLASS();cls.proc=proc;cls.instance=instance;cls.name="InputBridgeRawWindow"
    if not register_class(C.byref(cls)):raise C.WinError(C.get_last_error())
    hwnd=create_window(0,cls.name,"InputBridge Raw Input",0,0,0,0,0,C.c_void_p(-3),None,instance,None)
    if not hwnd:raise C.WinError(C.get_last_error())
    devices=(RAWDEV*2)(RAWDEV(1,6,0x100,hwnd),RAWDEV(1,2,0x100,hwnd))
    if not register_raw(devices,2,C.sizeof(RAWDEV)):raise C.WinError(C.get_last_error())
    print("InputBridge client: capture is restricted to foreground Parsec, never logged.",flush=True)
    threading.Thread(target=focus_monitor,daemon=True).start()
    threading.Thread(target=network,daemon=True).start()
    # Timer messages ensure the Python loop can respond to Ctrl+C even when idle.
    set_timer=bind(u,"SetTimer",[W.HWND,C.c_size_t,W.UINT,C.c_void_p],C.c_size_t)
    set_timer(hwnd,1,100,None)
    msg=W.MSG()
    try:
        while getmsg(C.byref(msg),None,0,0)>0:
            translate(C.byref(msg));dispatch(C.byref(msg))
    finally:
        stop.set();destroy(hwnd)
        time.sleep(.25)
if __name__=="__main__":
    try:run()
    except KeyboardInterrupt:print("\nStopped.")
    except Exception as e:
        print(f"Client could not continue: {type(e).__name__}: {e}")
        input("Press Enter to close.")
