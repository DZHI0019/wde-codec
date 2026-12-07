"""Evaluate multiple licensed/original clips; metrics are NOT listener scores."""

import argparse
import hashlib
import json
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

import numpy as np
from scipy.io import wavfile

from wde.codec import (
    PROFILES, encode, decode_raw, verify, load, resample, safe_preview,
)

ROOT = Path(__file__).resolve().parent.parent


def sha(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1024 * 1024), b""):
            h.update(b)
    return h.hexdigest()


def channel_count(x, count):
    if x.shape[1] == count:
        return x
    return x.mean(axis=1, keepdims=True) if count == 1 else np.repeat(x, 2, axis=1)


def original_fixtures(directory):
    rate = 44100
    t = np.arange(rate * 4) / rate
    env = np.sin(np.pi * (t % .5) / .5) ** 2
    melody = np.zeros_like(t)
    for i, note in enumerate((60,64,67,72,69,65,62,67)):
        seg = slice(i * rate // 2, (i+1) * rate // 2)
        phase = t[seg] - i / 2
        f = 440 * 2 ** ((note-69)/12)
        melody[seg] = .022 * env[seg] * (np.sin(2*np.pi*f*phase) + .2*np.sin(4*np.pi*f*phase))
    chord = np.column_stack((
        env * sum(.007*np.sin(2*np.pi*f*t) for f in (220,277.18,329.63,440,554.37)),
        env * sum(.006*np.sin(2*np.pi*f*t) for f in (246.94,311.13,369.99,493.88,622.25)),
    ))
    tone = .02 * np.sin(2*np.pi*330*t[:rate])
    clips = {
        "original-melody": np.column_stack((melody, melody*.85)),
        "original-chords": chord,
        "edge-silence": np.zeros((rate,2)),
        "edge-antiphase": np.column_stack((tone,-tone)),
        "edge-tail257": np.column_stack((tone[:257],tone[:257]*.75)),
    }
    for name, x in clips.items():
        p = directory / f"{name}.wav"
        wavfile.write(p, rate, np.rint(x*32767).astype(np.int16))
        yield name, p


def metrics(reference, output):
    n = min(len(reference),len(output))
    r, y = reference[:n].astype(np.float64), output[:n].astype(np.float64)
    assert r.shape == y.shape
    nr, ny = np.linalg.norm(r), np.linalg.norm(y)
    diff = y-r
    return {
        "samples_compared": n,
        "rmse": float(np.sqrt(np.mean(diff*diff))),
        "relative_l2": float(np.linalg.norm(diff)/nr) if nr > 1e-12 else None,
        "cosine": float(np.clip(np.sum(r*y)/(nr*ny),-1,1)) if min(nr,ny)>1e-12 else None,
    }


def common(x, source_rate, destination_rate):
    return channel_count(resample(x, source_rate, destination_rate), 2)


def compare_js(container, raw, binary):
    path = container.with_suffix(".f64")
    subprocess.run([binary,str(ROOT/"tests/node_raw.cjs"),str(container),str(path)],check=True)
    try:
        got = np.fromfile(path,dtype="<f8").reshape(raw.shape[1],raw.shape[0]).T
        error = float(np.max(np.abs(got-raw)))
        if error >= 1e-10:
            raise AssertionError(f"independent JS mismatch: {error}")
        return error
    finally:
        path.unlink()


def make_control(source, reference_rate, directory):
    """Optional conventional codec control, never claimed as a subjective result."""
    exe=shutil.which("ffmpeg")
    if not exe:
        return False
    mp3=directory/"control.mp3"
    wav=directory/"control-raw.wav"
    subprocess.run([exe,"-hide_banner","-loglevel","error","-i",str(source),
                    "-c:a","libmp3lame","-b:a","128k",str(mp3)],check=True)
    subprocess.run([exe,"-hide_banner","-loglevel","error","-i",str(mp3),
                    "-ar",str(reference_rate),"-c:a","pcm_s16le",str(wav)],check=True)
    sr,x=load(wav)
    wavfile.write(directory/"mp3-128k-preview.wav",sr,safe_preview(x,sr))
    mp3.unlink()
    wav.unlink()
    return True


def evaluate(name, source, scratch, audition_dir, node, add_control):
    sr,x=load(source)
    root=scratch/name
    root.mkdir()
    audience=None
    if audition_dir:
        audience=audition_dir/name
        audience.mkdir()
    ref_preview=safe_preview(x,sr)
    if audience:
        wavfile.write(audience/"reference-preview.wav",sr,ref_preview)
        if add_control:
            make_control(source,sr,audience)
    records=[]
    raw_ref=channel_count(x,2)
    preview_ref=channel_count(ref_preview.astype(np.float64)/32767,2)
    for profile,(rate,ch) in PROFILES.items():
        container=root/f"profile-{profile}.wdε"
        encode(source,container,profile,overwrite=False)
        info=verify(container)
        _,raw=decode_raw(container)
        native=channel_count(resample(x,sr,rate),ch)
        preview=safe_preview(raw,rate)
        output=common(raw,rate,sr)
        preview_output=common(preview.astype(np.float64)/32767,rate,sr)
        record={
            "profile":profile, "file_bytes":info.file_bytes, "actual_kbps":info.bitrate_kbps,
            "stream_sha256":sha(container), "native_rate":rate, "native_channels":ch,
            "native_raw":metrics(native,raw),
            "common_stereo_raw":metrics(raw_ref,output),
            "common_stereo_preview":metrics(preview_ref,preview_output),
            "python_js_max_abs":compare_js(container,raw,node),
            "preview_peak":float(np.max(np.abs(preview.astype(np.float64)/32767))),
            "preview_rms":float(np.sqrt(np.mean((preview.astype(np.float64)/32767)**2))),
        }
        records.append(record)
        if audience:
            shutil.copyfile(container,audience/container.name)
            wavfile.write(audience/f"profile-{profile}-preview.wav",rate,preview)
    return {"name":name,"source_sha256":sha(source),"source_rate":sr,
            "source_channels":x.shape[1],"source_samples":len(x),"source_duration_s":len(x)/sr,
            "profiles":records}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--clip",action="append",default=[],metavar="NAME=PATH")
    parser.add_argument("--audition-dir",type=Path,help="save labeled previews/streams for external clips")
    parser.add_argument("--mp3-control",action="store_true",help="include a conventional MP3 control in audition pack")
    a=parser.parse_args()
    node=shutil.which("node")
    if not node:
        parser.error("Node.js is required for the independent decoder checks")
    if a.audition_dir:
        a.audition_dir.mkdir(parents=True,exist_ok=False)
    with tempfile.TemporaryDirectory() as d:
        root=Path(d)
        cases=[(name,p,None) for name,p in original_fixtures(root)]
        for supplied in a.clip:
            name,sep,path=supplied.partition("=")
            if not sep or not re.fullmatch(r"[a-z0-9-]+",name) or any(c[0]==name for c in cases):
                parser.error("clip names must be distinct lower-case ASCII slugs")
            cases.append((name,Path(path),a.audition_dir))
        items=[evaluate(name,p,root,out,node,a.mp3_control) for name,p,out in cases]
    report={"metric_scope":"native converted source, common stereo source-rate before preview, and common stereo after conservative preview; no listener judgments; null when denominator is zero",
            "clip_count":len(items),"profile_count":sum(len(c["profiles"]) for c in items),
            "clips":items}
    print(json.dumps(report,indent=2,allow_nan=False))


if __name__=="__main__":
    main()
