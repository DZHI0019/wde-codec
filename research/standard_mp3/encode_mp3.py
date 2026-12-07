"""Local single-standard-encode research entry point; WAV -> ordinary MP3."""
import argparse,os,tempfile
from pathlib import Path
import numpy as np
from scipy.io import wavfile
from evaluate import load,run,decode,measure
from mp3_domain import accounting

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("input",type=Path);p.add_argument("output",type=Path)
    p.add_argument("--bitrate",type=int,choices=[128,192,320],default=320)
    p.add_argument("--mode",choices=["extreme","cap","mask","stock"],default="cap")
    p.add_argument("--lame",type=Path,default=Path(__file__).resolve().parent/"build/lame-3.100/frontend/lame")
    a=p.parse_args()
    if a.output.suffix.lower()!=".mp3":p.error("output extension must be .mp3")
    if a.output.exists() or a.input.resolve()==a.output.resolve():p.error("output already exists or equals input")
    if a.input.stat().st_size>256*1024*1024:p.error("input exceeds 256 MiB")
    pcm=load(a.input)
    if len(pcm)>44100*300:p.error("input exceeds 300 seconds")
    with tempfile.TemporaryDirectory(dir=a.output.resolve().parent) as t:
        source=Path(t)/"reference.wav";dest=Path(t)/"audio.mp3"
        wavfile.write(source,44100,pcm)
        run([a.lame.resolve(),"--silent","--cbr","-b",a.bitrate,"-q","2","-m","s",source,dest],
            env={**os.environ,"WDE_MODE":a.mode})
        meta=accounting(dest.read_bytes())
        x=decode(dest,"mp3float",2,44100)
        if not np.isfinite(x).all() or np.max(np.abs(x))>.3 or np.sqrt(np.mean(x*x))>.06:
            raise ValueError("decoded output exceeded the prototype digital level limits")
        if abs(len(x)-len(pcm))>2304:raise ValueError("unexpected decoded length")
        # Atomic no-clobber on the same filesystem (Linux research build).
        os.link(dest,a.output)
    print(meta)

if __name__=="__main__":main()
