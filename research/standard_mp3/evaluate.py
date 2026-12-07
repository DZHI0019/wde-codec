"""Reproducible, bounded-level comparison. Supply local permitted WAVs."""
from pathlib import Path
import argparse,json,os,subprocess,math,hashlib
import numpy as np
from scipy.io import wavfile
from scipy.signal import resample_poly, correlate
from mp3_domain import accounting,edit

def run(cmd,**kw):
    return subprocess.run(list(map(str,cmd)),check=True,stdout=subprocess.PIPE,stderr=subprocess.PIPE,**kw).stdout

def load(p,target=44100,mono=False):
    if p.stat().st_size>256*1024*1024:raise ValueError("input too large")
    sr,x=wavfile.read(p);x=np.asarray(x)
    if x.ndim==1:x=x[:,None]
    if not (8000<=sr<=192000 and x.ndim==2 and x.shape[1] in (1,2) and 0<len(x)<=sr*300):
        raise ValueError("unsupported input dimensions")
    if x.dtype.kind=="i":x=x.astype(float)/(np.iinfo(x.dtype).max+1)
    elif x.dtype == np.dtype("uint8"):x=(x.astype(float)-128)/128
    elif x.dtype.kind=="f":x=x.astype(float)
    else:raise ValueError("unsupported PCM sample format")
    if not np.isfinite(x).all() or np.max(np.abs(x))>1.01:raise ValueError("invalid PCM samples")
    if sr!=target:
        g=math.gcd(sr,target);x=resample_poly(x,target//g,sr//g,axis=0)
    if mono:x=x.mean(axis=1,keepdims=True)
    elif x.shape[1]==1:x=np.repeat(x,2,axis=1)
    # Downward-only common level, independent of mode/rate.
    gain=min(1,.12/max(np.abs(x).max(),1e-15),.0316/max(np.sqrt(np.mean(x*x)),1e-15))
    return np.rint(x*gain*32767).astype(np.int16)

def decode(p,codec,ch,rate):
    raw=run(["ffmpeg","-v","error","-xerror","-c:a",codec,"-i",p,"-ac",ch,"-ar",rate,"-f","f32le","-"])
    return np.frombuffer(raw,dtype="<f4").reshape(-1,ch).astype(float)

def measure(ref,y):
    # For gapless and non-gapless decoders align using bounded cross-correlation,
    # then compare actual amplitudes (no per-output gain matching).
    n=min(len(ref),len(y),44100*3)
    c=correlate(y[:n,0],ref[:n,0],method="fft")
    lag=min(2304,n-1)
    off=int(np.argmax(c[n-1-lag:n+lag]) - lag)
    a=ref[max(0,-off):];b=y[max(0,off):]
    count=min(len(a),len(b));a=a[:count];b=b[:count]
    err=np.mean((a-b)**2);sig=np.mean(a*a)
    return dict(samples=len(y),alignment=off,compared=count,rmse=float(np.sqrt(err)),
                snr_db=float(10*np.log10(sig/max(err,1e-30))) if sig>1e-30 else None,
                peak=float(np.max(np.abs(y))),rms=float(np.sqrt(np.mean(y*y))))

def main():
    p=argparse.ArgumentParser();p.add_argument("--lame",type=Path,required=True);p.add_argument("--output",type=Path,required=True);p.add_argument("wav",type=Path,nargs="+")
    p.add_argument("--include-extreme", action="store_true", help="also evaluate the opt-in extreme mode")
    args=p.parse_args()
    keys=[path.stem.casefold() for path in args.wav]
    if len(set(keys)) != len(keys):p.error("input basenames must be distinct")
    out=args.output;out.mkdir(parents=True,exist_ok=False);lame=args.lame.resolve()
    modes=("stock","mask","cap","extreme") if args.include_extreme else ("stock","mask","cap")
    records=[]
    for path in args.wav:
        key=path.stem;wav=out/(key+"-reference.wav");pcm=load(path)
        wavfile.write(wav,44100,pcm);ref=pcm.astype(float)/32768
        for mode in modes:
            for kb in (128,192,320):
                mp3=out/f"{key}-{mode}-{kb}.mp3"
                run([lame,"--silent","--cbr","-b",kb,"-q","2","-m","s",wav,mp3],env={**os.environ,"WDE_MODE":mode})
                a=accounting(mp3.read_bytes());y=decode(mp3,"mp3float",2,44100)
                pcm2=out/"lame-check.wav";run([lame,"--silent","--decode",mp3,pcm2],env={**os.environ,"WDE_MODE":"stock"})
                sr,z=wavfile.read(pcm2);assert sr==44100 and z.ndim==2
                z=z.astype(float)/32768
                m=measure(ref,y);m2=measure(ref,z)
                assert np.isfinite(y).all() and m["peak"]<.3 and m["rms"]<.06,(key,mode,kb,m)
                assert abs(len(y)-len(ref))<2304 and abs(len(z)-len(ref))<2304
                records.append(dict(clip=key,mode=mode,target_kbps=kb,**a,ffmpeg=m,lame_decoder=m2))
        for kb in (128,192,320):
            op=out/f"{key}-opus-{kb}.opus"
            run(["ffmpeg","-v","error","-y","-i",wav,"-c:a","libopus","-application","audio","-vbr","off","-b:a",str(kb)+"k",op])
            y=decode(op,"opus",2,44100);m=measure(ref,y)
            packets=json.loads(run(["ffprobe","-v","error","-select_streams","a","-show_packets","-show_entries","packet=size","-of","json",op]))["packets"]
            sec=len(ref)/44100
            records.append(dict(clip=key,mode="opus-stock",target_kbps=kb,file_kbps=op.stat().st_size*8/sec/1000,
                                packet_kbps=sum(int(x["size"])*8 for x in packets)/sec/1000,ffmpeg=m))
        mono=out/f"{key}-mono.wav";wavfile.write(mono,44100,load(path,mono=True).ravel())
        orig=out/f"{key}-nores.mp3";dest=out/f"{key}-edited.mp3"
        run([lame,"--silent","--nores","--cbr","-b","128","-m","m",mono,orig],env={**os.environ,"WDE_MODE":"stock"})
        b,stats=edit(orig.read_bytes());dest.write_bytes(b)
        x=decode(orig,"mp3float",1,44100);y=decode(dest,"mp3float",1,44100)
        assert len(x)==len(y) and np.max(np.abs(y))<.3
        records.append(dict(clip=key,mode="compressed-edit",**stats,**accounting(b),change=measure(x,y)))
        print(key,flush=True)
    (out/"results.json").write_text(json.dumps(records,indent=2,ensure_ascii=False))
if __name__=="__main__":main()
