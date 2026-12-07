"""Build a local, random-label listening worksheet; do not fabricate ratings."""

import argparse
import csv
import json
import random
from pathlib import Path

import numpy as np
from scipy.io import wavfile

from wde.codec import load,resample

RATE=44100
PEAK=10**(-18/20)
RMS=10**(-30/20)


def common(path):
    sr,x=load(path)
    y=resample(x,sr,RATE)
    return np.repeat(y,2,axis=1) if y.shape[1]==1 else y


def trial(source,directory,rng,seconds):
    directory.mkdir()
    arms={"hidden-reference":source/"reference-preview.wav",
          **{f"profile-{p}":source/f"profile-{p}-preview.wav" for p in range(3)}}
    control=source/"mp3-128k-preview.wav"
    if control.is_file():
        arms["mp3-128k-control"]=control
    values={name:common(path) for name,path in arms.items()}
    n=min(int(seconds*RATE),*(len(x) for x in values.values()))
    faded={}
    edge=min(int(.025*RATE),n//2)
    fade=np.sin(np.linspace(0,np.pi/2,edge))**2
    for name,x in values.items():
        y=x[:n].copy()
        if edge:
            y[:edge]*=fade[:,None]
            y[-edge:]*=fade[::-1,None]
        faded[name]=y
    levels={name:(float(np.sqrt(np.mean(y*y))),float(np.max(np.abs(y)))) for name,y in faded.items()}
    if any(r<=1e-12 for r,p in levels.values()):
        raise ValueError("silent arm is not a listening trial")
    # Only attenuation, never boosting a quiet arm to compensate for another.
    target=min(RMS,*(r for r,p in levels.values()),*(PEAK*r/max(p,1e-12) for r,p in levels.values()))
    matched={}
    for name,y in faded.items():
        matched[name]=np.rint(np.clip(y*(target/levels[name][0]),-PEAK,PEAK)*32767).astype(np.int16)
    wavfile.write(directory/"Reference.wav",RATE,matched["hidden-reference"])
    labels=list(matched)
    rng.shuffle(labels)
    key={}
    for i,name in enumerate(labels):
        label=chr(ord("A")+i)
        wavfile.write(directory/f"{label}.wav",RATE,matched[name])
        key[label]=name
    return {"assignment":key,"samples":n,"rate":RATE,"channels":2,
            "target_rms":target,"gain_policy":"downward-only digital RMS matching, common fade/rate/channels; not calibrated loudness"}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("audition_dir",type=Path)
    p.add_argument("out",type=Path)
    p.add_argument("--seed",type=int,default=37521)
    p.add_argument("--seconds",type=float,default=8,choices=(6.,8.,10.))
    a=p.parse_args()
    a.out.mkdir(parents=True,exist_ok=False)
    rng=random.Random(a.seed)
    key={}
    with (a.out/"ratings.csv").open("w",encoding="utf-8",newline="") as f:
        writer=csv.writer(f)
        writer.writerow(["participant_id","clip","label","fidelity_0_to_100","artistic_interest_0_to_100","comment_optional"])
        for src in sorted(p for p in a.audition_dir.iterdir() if p.is_dir()):
            result=trial(src,a.out/src.name,rng,a.seconds)
            key[src.name]=result
            for label in result["assignment"]:
                writer.writerow(["",src.name,label,"","",""])
    (a.out/"KEY_READ_AFTER_RATING.json").write_text(json.dumps({"seed":a.seed,"recordings":key},indent=2),encoding="utf-8")
    print("Created unfilled ratings sheet and randomized, low-level trial files. No participants or results.")


if __name__=="__main__":
    main()
