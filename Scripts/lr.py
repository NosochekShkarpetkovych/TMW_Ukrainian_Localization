import struct, json, sys

def rstr(b,p):
    n=struct.unpack_from('<i',b,p)[0]
    p+=4
    if n==0:
        return '',p
    if n<0:
        s=b[p:p+(-n)*2-2].decode('utf-16le')
        return s,p+(-n)*2
    return b[p:p+n-1].decode('utf-8'),p+n

def parse(path):
    b=open(path,'rb').read()
    p=17
    off=struct.unpack_from('<q',b,p)[0]
    p+=8
    q=off
    cnt=struct.unpack_from('<i',b,q)[0]
    q+=4
    arr=[]
    for _ in range(cnt):
        s,q=rstr(b,q)
        arr.append(s)
    nns=struct.unpack_from('<i',b,p)[0]
    p+=4
    out=[]
    for _ in range(nns):
        ns,p=rstr(b,p)
        kc=struct.unpack_from('<i',b,p)[0]
        p+=4
        for _ in range(kc):
            k,p=rstr(b,p)
            h,i=struct.unpack_from('<Ii',b,p)
            p+=8
            out.append((ns,k,h,i))
    return out,arr,p,off

if __name__=='__main__':
    o,a,p,off=parse(sys.argv[1])
    print(len(o),len(a),p,off)
    for x in o[:3]:
        print(x,repr(a[x[3]])[:100])
