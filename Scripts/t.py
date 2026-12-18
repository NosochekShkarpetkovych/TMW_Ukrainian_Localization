"""Допоміжні функції читання індексу PAK (Unreal Engine, pak v5)."""
import struct, zlib, sys, os

def rs(f):
    n=struct.unpack('<i',f.read(4))[0]
    if n==0: return ''
    if n<0: return f.read(-n*2)[:-2].decode('utf-16le')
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
