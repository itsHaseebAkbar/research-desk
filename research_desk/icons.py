"""Vector-style Research Desk search icon, rasterized with the standard library."""
from functools import lru_cache
import base64
import struct
import tkinter as tk
import zlib
from .theme import ACCENT, SELECT

STROKES = {
 'search': [[(14,14),(20,20)],[(16,10),(15,6),(12,4),(8,4),(5,6),(4,10),(5,14),(8,16),(12,16),(15,14),(16,10)]],
}

def _dist2(x,y,a,b):
    dx,dy=b[0]-a[0],b[1]-a[1]
    u=min(1,max(0,((x-a[0])*dx+(y-a[1])*dy)/(dx*dx+dy*dy or 1)))
    return (x-a[0]-u*dx)**2+(y-a[1]-u*dy)**2

def _chunk(tag,payload):
    return struct.pack('>I',len(payload))+tag+payload+struct.pack('>I',zlib.crc32(tag+payload))

@lru_cache(maxsize=120)
def png(key,size,color='#F2F0E8'):
    paths=STROKES.get(key,STROKES['search'])
    seg=[(a,b) for p in paths for a,b in zip(p,p[1:])]
    fg=tuple(bytes.fromhex(color.strip('#')))
    mark=False
    background=tuple(bytes.fromhex(SELECT[1:]))
    threshold=(1.37 if mark else .89)**2
    rows=[]
    for row in range(size):
        line=bytearray([0])
        for col in range(size):
            covered=0
            bgcount=0
            for oy in (.25,.75):
                for ox in (.25,.75):
                    x,y=(col+ox)*24/size,(row+oy)*24/size
                    if any(_dist2(x,y,a,b)<=threshold for a,b in seg):
                        covered+=1
                    elif mark and (x-max(5,min(19,x)))**2+(y-max(5,min(19,y)))**2<=16:
                        bgcount+=1
            total=covered+bgcount
            rgb=tuple((a*covered+b*bgcount)//total for a,b in zip(fg,background)) if total else (0,0,0)
            line.extend((*rgb,total*255//4))
        rows.append(line)
    return b'\x89PNG\r\n\x1a\n'+_chunk(b'IHDR',struct.pack('>IIBBBBB',size,size,8,6,0,0,0))+_chunk(b'IDAT',zlib.compress(b''.join(rows)))+_chunk(b'IEND',b'')

def bitmap(widget,key,size=17,color='#F2F0E8'):
    root=widget.winfo_toplevel()
    images=getattr(root,'_research_icons',None)
    if images is None: images=root._research_icons={}
    token=key,size,color
    if token not in images:
        images[token]=tk.PhotoImage(master=root,data=base64.b64encode(png(key,size,color)),format='png')
    return images[token]

def windows_icon():
    sizes=(16,24,32,48,64,128)
    blobs=[png('search',s,ACCENT) for s in sizes]
    idx=[]
    offset=6+16*len(sizes)
    for size,blob in zip(sizes,blobs):
        idx.append(struct.pack('<BBBBHHII',size,size,0,0,1,32,len(blob),offset))
        offset+=len(blob)
    return struct.pack('<HHH',0,1,len(sizes))+b''.join(idx)+b''.join(blobs)
