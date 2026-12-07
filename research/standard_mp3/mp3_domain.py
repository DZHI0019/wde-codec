"""Parse normal MPEG-1 Layer III accounting; limited valid scalefactor editor.
No entropy rewriting, no PCM decoding or amplification. Only no-reservoir mono.
"""
from pathlib import Path
import argparse
RATES=(44100,48000,32000)
BR=(0,32,40,48,56,64,80,96,112,128,160,192,224,256,320)
SL1=(0,0,0,0,3,1,1,1,2,2,2,3,3,3,4,4)
SL2=(0,1,2,3,0,1,2,3,1,2,3,1,2,3,2,3)

def get(a,p,n):
    if p<0 or p+n>len(a)*8:raise ValueError("bit outside file")
    return sum(((a[(p+i)//8]>>(7-(p+i)%8))&1)<<(n-1-i) for i in range(n))

def put(a,p,n,v):
    if not 0<=v<1<<n:raise ValueError("invalid value")
    for i in range(n):
        b=1<<(7-(p+i)%8);j=(p+i)//8
        a[j]=(a[j]&~b)|(b if v&(1<<(n-1-i)) else 0)

def frames(a):
    p=0
    if a[:3]==b"ID3":
        if len(a)<10 or any(x&128 for x in a[6:10]):raise ValueError("invalid tag")
        p=10+sum(x<<(7*(3-i)) for i,x in enumerate(a[6:10]))+(10 if a[5]&16 else 0)
    while p<len(a):
        if len(a)-p==128 and a[p:p+3]==b"TAG":break
        if len(a)-p<4:raise ValueError("truncated header")
        v=int.from_bytes(a[p:p+4],"big")
        if (v>>21)!=0x7ff or (v>>19&3)!=3 or (v>>17&3)!=1:raise ValueError("MPEG-1 Layer III only")
        bi=v>>12&15;ri=v>>10&3
        if bi not in range(1,15) or ri>2:raise ValueError("unsupported rate")
        rate=RATES[ri];br=BR[bi];pad=v>>9&1;length=144000*br//rate+pad
        channels=1 if v>>6&3==3 else 2;crc=0 if v>>16&1 else 2
        side=17 if channels==1 else 32
        if p+length>len(a) or length<4+crc+side:raise ValueError("invalid frame length")
        start=(p+4+crc)*8;reservoir=get(a,start,9)
        q=start+9+(5 if channels==1 else 3)
        scfsi=[[get(a,q+4*c+i,1) for i in range(4)] for c in range(channels)];q+=4*channels
        parts=[]
        for g in range(2):
            for c in range(channels):
                size=get(a,q,12);gain=q+21;compress=get(a,q+29,4)
                switch=get(a,q+33,1);block=get(a,q+34,2) if switch else 0
                parts.append(dict(g=g,c=c,size=size,gain=gain,compress=compress,block=block,
                                  scale=get(a,q+57,1),scfsi=scfsi[c]))
                q+=59
        assert q==start+side*8
        yield dict(offset=p,bytes=length,rate=rate,bitrate=br,channels=channels,crc=crc,
                   pad=pad,reservoir=reservoir,side=side,main=q,parts=parts)
        p+=length

def accounting(a):
    fs=list(frames(a))
    if not fs:raise ValueError("empty MP3")
    sec=sum(1152/f["rate"] for f in fs)
    cap=sum((f["bytes"]-4-f["crc"]-f["side"])*8 for f in fs)
    declared=sum(p["size"] for f in fs for p in f["parts"])
    if declared>cap:raise ValueError("invalid main data budget")
    return dict(frames=len(fs),frame_seconds=sec,file_bytes=len(a),file_kbps=len(a)*8/sec/1000,
                frame_kbps=sum(f["bytes"]*8 for f in fs)/sec/1000,
                declared_main_bits=declared,declared_main_kbps=declared/sec/1000,
                capacity_main_bits=cap,unclaimed_main_bits=cap-declared,
                unclaimed_main_kbps=(cap-declared)/sec/1000,
                padding_slots=sum(f["pad"] for f in fs),
                reservoir_frames=sum(f["reservoir"]!=0 for f in fs))

def edit(a):
    out=bytearray(a);changed=0;eligible=0
    fs=list(frames(a))
    if not fs or any(f["channels"]!=1 or f["crc"] or f["reservoir"] for f in fs):
        raise ValueError("editor requires MPEG-1 mono, no CRC, no bit reservoir")
    for f in fs:
        q=f["main"];end=(f["offset"]+f["bytes"])*8
        for p in f["parts"]:
            stop=q+p["size"]
            if stop>end:raise ValueError("main data exceeds frame")
            if p["block"]==0 and p["size"]:
                pos=q;slen1=SL1[p["compress"]];slen2=SL2[p["compress"]]
                for group,(lo,hi) in enumerate(((0,6),(6,11),(11,16),(16,21))):
                    if p["g"] and p["scfsi"][group]:continue
                    for b in range(lo,hi):
                        n=slen1 if b<11 else slen2
                        if pos+n>stop:raise ValueError("bad scalefactor extent")
                        # Only modest downward gain adjustment to the mid bands.
                        if 4<=b<=7 and n:
                            eligible+=1;v=get(a,pos,n)
                            if v<(1<<n)-1:put(out,pos,n,v+1);changed+=1
                        pos+=n
            q=stop
    if accounting(a)!=accounting(out):raise ValueError("unexpected length change")
    return bytes(out),dict(changed_scalefactors=changed,eligible_scalefactors=eligible)

if __name__=="__main__":
    ap=argparse.ArgumentParser();ap.add_argument("input",type=Path);ap.add_argument("output",type=Path,nargs="?")
    p=ap.parse_args();a=p.input.read_bytes()
    if p.output:
        if p.output.exists():raise FileExistsError(p.output)
        b,stats=edit(a);p.output.write_bytes(b);print(stats)
    print(accounting(a))
