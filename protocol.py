"""Small bounded protocol inside an authenticated, certificate-pinned TLS connection.
Only real events received by the foreground capture are sent; no input logging."""
import struct
FRAME = struct.Struct("<Biiii")
HEARTBEAT, KEY, MOUSE, RESET, ABS_MOUSE = range(5)
def encode(kind=HEARTBEAT,a=0,b=0,c=0,d=0):
    return FRAME.pack(kind,a,b,c,d)
def read_exact(sock,size):
    data=bytearray()
    while len(data)<size:
        chunk=sock.recv(size-len(data))
        if not chunk: raise EOFError("Peer disconnected")
        data.extend(chunk)
    return bytes(data)
def decode(sock):
    return FRAME.unpack(read_exact(sock,FRAME.size))
