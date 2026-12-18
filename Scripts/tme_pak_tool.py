"""Індексування та вибіркове витягування файлів з UE4 PAK v5.
Використання:
  python tme_pak_tool.py E1-Cooked.pak
  python tme_pak_tool.py E1-Cooked.pak font textstyle
Великий файл повністю в пам'ять не читається."""
import struct, zlib, sys, os

def rs(f):
    n=struct.unpack('<i',f.read(4))[0]
    if n==0:
        return ''
    if n<0:
        return f.read(-n*2)[:-2].decode('utf-16le')
    return f.read(n)[:-1].decode('utf-8','replace')

def entry(f,v):
    off,csz,usz,cm=struct.unpack('<QQQI',f.read(28))
    f.read(20)
    blocks=[]
    if cm:
        n=struct.unpack('<I',f.read(4))[0]
        blocks=[struct.unpack('<QQ',f.read(16)) for _ in range(n)]
    f.read(5)
    return dict(off=off,csz=csz,usz=usz,cm=cm,blocks=blocks)

def main():
    if len(sys.argv)<2:
        sys.exit('Використання: python tme_pak_tool.py FILE.pak [слово ...]')
    path=sys.argv[1]
    pats=[a.lower() for a in sys.argv[2:]]
    with open(path,'rb') as f:
        f.seek(-44,2)
        magic,v,io_,isz=struct.unpack('<IIQQ',f.read(24))
        if magic!=0x5A6F12E1 or v!=5:
            sys.exit(f'Неочікуваний формат: magic={magic:#x}, версія={v}')
        f.seek(io_)
        mp=rs(f)
        n=struct.unpack('<i',f.read(4))[0]
        ents={}
        for _ in range(n):
            k=rs(f)
            ents[k]=entry(f,v)
        base=os.path.splitext(os.path.basename(path))[0]
        with open(base+'_index.txt','w',encoding='utf-8') as o:
            o.write(f'mount={mp} files={n}\n')
            for k,e in ents.items():
                o.write(f"{k}\t{e['usz']}\n")
        print('Список записано:',base+'_index.txt','файлів:',n)
        if not pats:
            return
        out=base+'_extract'
        c=0
        for k,e in ents.items():
            if not any(p in k.lower() for p in pats):
                continue
            f.seek(e['off'])
            entry(f,v)
            if e['cm']==0:
                data=f.read(e['usz'])
            else:
                data=b''
                for s,en in e['blocks']:
                    f.seek(e['off']+s)
                    data+=zlib.decompress(f.read(en-s))
            d=os.path.join(out,k)
            os.makedirs(os.path.dirname(d),exist_ok=True)
            with open(d,'wb') as o:
                o.write(data)
            c+=1
        print('Витягнуто файлів:',c,'у папку',out)

if __name__=='__main__':
    main()
