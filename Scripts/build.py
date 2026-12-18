import sys, struct, zlib, hashlib, json, os
sys.argv=['x']
exec(open('t.py',encoding='utf-8').read())
from lr import parse

def wstr(s):
    if s=='':
        return struct.pack('<i',0)
    b=(s+'\0').encode('utf-16le')
    return struct.pack('<i',-(len(b)//2))+b

def wstr2(s):
    if s=='':
        return struct.pack('<i',0)
    try:
        b=s.encode('ascii')+b'\0'
        return struct.pack('<i',len(b))+b
    except UnicodeEncodeError:
        return wstr(s)

def wlocres(path_guid_src,ents,arr,out=None):
    head=open(path_guid_src,'rb').read()[:17]
    ns={}
    for n,k,h,i in ents:
        ns.setdefault(n,[]).append((k,h,i))
    body=struct.pack('<i',len(ns))
    for n,l in ns.items():
        body+=wstr(n)+struct.pack('<i',len(l))
        for k,h,i in l:
            body+=wstr(k)+struct.pack('<Ii',h,i)
    off=17+8+len(body)
    a=struct.pack('<i',len(arr))+b''.join(wstr2(s) for s in arr)
    return head+struct.pack('<q',off)+body+a

def readpak(path):
    f=open(path,'rb')
    f.seek(-44,2)
    magic,v,io_,isz=struct.unpack('<IIQQ',f.read(24))
    f.seek(io_)
    mp=rs(f)
    n=struct.unpack('<i',f.read(4))[0]
    ents=[]
    for _ in range(n):
        k=rs(f)
        e=entry(f,v)
        ents.append((k,e))
    res={}
    for k,e in ents:
        f.seek(e['off'])
        entry(f,v)
        assert e['cm']==0, f'Compressed entry is not supported: {k}'
        res[k]=f.read(e['usz'])
    return mp,res

def writepak(path,mp,files):
    out=bytearray()
    idx=[]
    for k,data in files.items():
        off=len(out)
        sha=hashlib.sha1(data).digest()
        hdr=struct.pack('<QQQI',0,len(data),len(data),0)+sha+b'\0'+struct.pack('<I',0)
        out+=hdr
        out+=data
        idx.append((k,struct.pack('<QQQI',off,len(data),len(data),0)+sha+b'\0'+struct.pack('<I',0)))
    ib=wstr(mp)+struct.pack('<i',len(idx))
    for k,r in idx:
        ib+=wstr(k)+r
    io_=len(out)
    out+=ib
    out+=struct.pack('<IIQQ',0x5A6F12E1,5,io_,len(ib))+hashlib.sha1(ib).digest()
    with open(path,'wb') as f:
        f.write(out)
