import ctypes as C
from ctypes import wintypes as W
import sys
from pathlib import Path
if sys.platform!="win32": raise SystemExit("Windows required")
u=C.WinDLL("user32",use_last_error=True)
k=C.WinDLL("kernel32",use_last_error=True)
P=C.c_size_t
LRESULT=C.c_ssize_t
def bind(dll,name,args,ret):
    f=getattr(dll,name); f.argtypes=args; f.restype=ret; return f
foreground=bind(u,"GetForegroundWindow",[],W.HWND)
pidfn=bind(u,"GetWindowThreadProcessId",[W.HWND,C.POINTER(W.DWORD)],W.DWORD)
openprocess=bind(k,"OpenProcess",[W.DWORD,W.BOOL,W.DWORD],W.HANDLE)
image=bind(k,"QueryFullProcessImageNameW",[W.HANDLE,W.DWORD,W.LPWSTR,C.POINTER(W.DWORD)],W.BOOL)
close=bind(k,"CloseHandle",[W.HANDLE],W.BOOL)
cursorpos=bind(u,"GetCursorPos",[C.POINTER(W.POINT)],W.BOOL)
metrics=bind(u,"GetSystemMetrics",[C.c_int],C.c_int)
def executable(hwnd):
    if not hwnd: return ""
    pid=W.DWORD()
    pidfn(hwnd,C.byref(pid))
    handle=openprocess(0x1000,False,pid.value)
    if not handle: return ""
    try:
        cap=W.DWORD(32768); b=C.create_unicode_buffer(cap.value)
        if image(handle,0,b,C.byref(cap)): return Path(b.value).name.lower()
        return ""
    finally: close(handle)
def point():
    p=W.POINT(); cursorpos(C.byref(p)); return p.x,p.y
