"""Exercise the built static app at root and project-subpath URLs in real browsers."""
import argparse
from contextlib import contextmanager
import functools
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import json
import math
from pathlib import Path
import shutil
import subprocess
import tempfile
import threading
import time
import wave

import numpy as np
from scipy.io import wavfile
from playwright.sync_api import sync_playwright
from wde.codec import verify
from wde.player_export import export_player
from smoke_browser import wait_status, wait_condition, actual_play, render_real_graph, probe_live_audio

ROOT=Path(__file__).resolve().parent.parent


@contextmanager
def server(directory, *, eo=False):
    headers=json.loads((ROOT/"edgeone.json").read_text())["headers"][0]["headers"] if eo else []
    class Handler(SimpleHTTPRequestHandler):
        def log_message(self,*a):
            pass
        def end_headers(self):
            for field in headers:self.send_header(field["key"],field["value"])
            super().end_headers()
    server=ThreadingHTTPServer(("127.0.0.1",0),functools.partial(Handler,directory=str(directory)))
    worker=threading.Thread(target=server.serve_forever,daemon=True)
    worker.start()
    try: yield f"http://127.0.0.1:{server.server_port}"
    finally: server.shutdown();server.server_close();worker.join()


def take_download(page, selector, path):
    with page.expect_download(timeout=60000) as event:
        page.locator(selector).click()
    result=event.value
    assert result.failure() is None,result.failure()
    result.save_as(str(path))
    assert path.stat().st_size>44
    return result.suggested_filename


def checks(browser, url, work, *, case, live=False, screenshots=None, full=False):
    context=browser.new_context(viewport={"width":1440,"height":900} if full else {"width":375,"height":812},
                                accept_downloads=True,reduced_motion="reduce")
    page=context.new_page()
    page.set_default_timeout(60000)
    origin="/".join(url.split("/")[:3]) if url.startswith("http") else ""
    requests=[]; page_errors=[]; csp=[]
    page.on("request",lambda r:requests.append((r.method,r.url)))
    page.on("pageerror",lambda e:page_errors.append(str(e)))
    page.on("console",lambda m:csp.append(m.text) if m.type=="error" and
            ("Content Security Policy" in m.text or "violates the following" in m.text) else None)
    page.goto(url)
    assert "Player & Encoder" in page.title(),page.title()
    assert page.locator("#encode").is_disabled() and page.locator("#downloadWav").is_disabled()
    assert "创意编码实验" not in page.locator("body").inner_text()
    assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
    assert page.evaluate("""async()=>{await document.fonts.ready; return (await Promise.all([
      document.fonts.load('400 24px Righteous','wd'),document.fonts.load('600 16px Poppins','Audio')
      ])).every(a=>a.length&&a.every(f=>f.status==='loaded'));}""")
    # Zero-input demo is made from local synth PCM and passes through the real encoder.
    start=time.perf_counter()
    page.locator("#demo").click()
    wait_status(page,"#encodeStatus","已编码")
    wait_status(page,"#status","已就绪")
    demo_seconds=round(time.perf_counter()-start,3)
    assert page.evaluate("typeof context==='undefined'"),"unexpected autoplay or audio init"
    assert page.locator("#profile").inner_text()=="2 / 2"
    assert page.locator("#duration").inner_text()=="4.000 s"
    assert page.locator("#waveBars>rect").count()==80
    page.locator("#reviewResult").click()
    assert page.evaluate("document.activeElement.id === 'play'")
    assert page.evaluate("typeof context==='undefined'")
    output=work/f"{case}-demo.wdε"
    name=take_download(page,"#downloadWde",output)
    assert name.endswith("-p2.wdε"),name
    info=verify(output)
    assert (info.profile,info.rate,info.channels,info.samples)==(2,44100,2,176400)
    pcm=work/f"{case}-preview.wav"
    name=take_download(page,"#downloadWav",pcm)
    assert name.endswith("-preview.wav"),name
    rate,x=wavfile.read(pcm)
    assert (rate,x.shape,x.dtype)==(44100,(176400,2),np.dtype("int16"))
    digital=x.astype(float)/32768
    assert 0<np.max(np.abs(digital))<=10**(-18/20)+1/32768
    assert np.sqrt(np.mean(digital*digital))<=10**(-30/20)+1/32768
    if live: actual_play(page,seek=True)
    graph=render_real_graph(page)
    if screenshots:
        screenshots.mkdir(parents=True,exist_ok=True)
        page.evaluate("window.scrollTo(0,0);document.activeElement.blur()")
        page.screenshot(path=str(screenshots/f"{case}.png"),full_page=True)
    profiles=[2]
    if full:
        # Re-open the generated stream; test a real uploaded WAV, the other
        # profiles, actual downloaded files, and cancellation during processing.
        page.locator("#file").set_input_files(str(output))
        wait_status(page,"#status","已就绪")
        assert page.locator("#downloadWde").is_disabled()
        ref=work/"原音 测试.wav"
        t=np.arange(48000*2)/48000
        wavfile.write(ref,48000,np.int16(800*np.sin(2*np.pi*220*t)))
        page.locator("#ref").set_input_files(str(ref))
        wait_status(page,"#refStatus","参考音频已就绪")
        for profile in [0,1]:
            page.locator("#profileChoice").select_option(str(profile))
            page.locator("#encode").click()
            wait_condition(page,"p=>document.querySelector('#encodeStatus').textContent.startsWith('已编码：档位 '+p)",profile)
            b=work/f"p{profile}.wdε"
            name=take_download(page,"#downloadWde",b)
            assert name.endswith(f"-p{profile}.wdε"),name
            i=verify(b)
            assert (i.profile,i.channels,i.duration)==(profile,1,2)
            profiles.append(profile)
        long=work/"长文件.wav"
        t=np.arange(44100*30)/44100
        wavfile.write(long,44100,np.int16(500*np.sin(2*np.pi*330*t)))
        page.locator("#profileChoice").select_option("2")
        page.locator("#ref").set_input_files(str(long))
        wait_status(page,"#refStatus","参考音频已就绪")
        page.locator("#encode").click()
        wait_condition(page,"!document.querySelector('#encodeProgress').hidden && document.querySelector('#encodeProgress').value>.18")
        page.locator("#encodeCancel").click()
        wait_status(page,"#encodeStatus","已取消编码")
        wait_condition(page,"!document.querySelector('#encode').disabled")
        # A new file selection after cancellation must not publish an obsolete result.
        page.locator("#clearCodec").click()
        page.locator("#clearRef").click()
        assert page.locator("#downloadWav").is_disabled()
        assert page.locator("#downloadWde").is_disabled()
        assert page.locator("#encode").is_disabled()
    assert not page_errors,page_errors
    assert not csp,csp
    if origin:
        assert all(m=="GET" and (u.startswith(origin+"/") or u==origin) for m,u in requests),requests
    else:
        assert all(u.startswith(("file:","data:","blob:")) and m=="GET" for m,u in requests),requests
    context.close()
    return dict(case=case,demo_seconds=demo_seconds,profiles=profiles,live_playback=live,
                digital_graph=graph,page_errors=0,csp_errors=0,external_requests=0,
                http_get_requests=sum(1 for m,u in requests if u.startswith(("http:","https:"))))


def full_length(browser,url,work):
    """Optional 300 s, stereo 44.1 kHz profile 2 at the browser cap."""
    path=work/"long-300.wav"
    t=np.arange(44100)/44100
    x=np.int16(600*np.sin(2*np.pi*440*t))
    block=np.column_stack((x,np.int16(x*.9))).astype("<i2").tobytes()
    with wave.open(str(path),"wb") as f:
        f.setnchannels(2);f.setsampwidth(2);f.setframerate(44100)
        for _ in range(300):f.writeframesraw(block)
    context=browser.new_context(accept_downloads=True)
    page=context.new_page();page.set_default_timeout(180000)
    errors=[];page.on("pageerror",lambda e:errors.append(str(e)))
    page.goto(url)
    start=time.perf_counter()
    page.locator("#ref").set_input_files(str(path))
    wait_condition(page,"document.querySelector('#refStatus').textContent.startsWith('参考音频已就绪')",timeout=180000)
    load=round(time.perf_counter()-start,3)
    start=time.perf_counter()
    page.locator("#encode").click()
    wait_condition(page,"document.querySelector('#encodeStatus').textContent.startsWith('已编码')",timeout=180000)
    seconds=round(time.perf_counter()-start,3)
    b=work/"long-300.wdε"
    take_download(page,"#downloadWde",b)
    info=verify(b)
    assert (info.profile,info.samples,info.channels,info.file_bytes)==(2,13230000,2,53334813),info
    start=time.perf_counter()
    w=work/"long-300-preview.wav";take_download(page,"#downloadWav",w)
    export=round(time.perf_counter()-start,3)
    with wave.open(str(w),"rb") as f:
        assert (f.getframerate(),f.getnchannels(),f.getnframes(),f.getsampwidth())==(44100,2,13230000,2)
    assert not errors,errors
    context.close()
    return dict(case="300-seconds",input_bytes=path.stat().st_size,wde_bytes=b.stat().st_size,
                wav_bytes=w.stat().st_size,load_seconds=load,encode_and_prepare_seconds=seconds,
                download_preview_seconds=export,page_errors=0)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--engine",choices=["chromium","firefox","webkit"],default="chromium")
    p.add_argument("--executable",type=Path)
    p.add_argument("--offline-audio-only",action="store_true")
    p.add_argument("--probe-live-audio",action="store_true",
                   help="probe real host output before allowing offline-only acceptance")
    p.add_argument("--screenshot-dir",type=Path)
    p.add_argument("--full-length",action="store_true")
    a=p.parse_args()
    if a.probe_live_audio and a.offline_audio_only:
        p.error("--probe-live-audio and --offline-audio-only are mutually exclusive")
    subprocess.run(["node",str(ROOT/"tools/build_web.mjs")],check=True,capture_output=True)
    dist=ROOT/"dist/web"
    cases=[]
    with tempfile.TemporaryDirectory() as tmp, sync_playwright() as playwright:
        work=Path(tmp)
        kw={"headless":True}
        if a.executable:kw["executable_path"]=str(a.executable.resolve())
        with getattr(playwright,a.engine).launch(**kw) as b:
            probe=probe_live_audio(b) if a.probe_live_audio else None
            live=not a.offline_audio_only and (probe is None or probe["available"])
            if probe is not None:
                print("Independent host audio probe: "+json.dumps(probe),flush=True)
            with server(dist,eo=True) as url:
                cases.append(checks(b,url+"/",work,case="desktop",full=True,
                    live=live,screenshots=a.screenshot_dir))
                if a.full_length:cases.append(full_length(b,url+"/",work))
            with server(dist.parent) as url:
                cases.append(checks(b,url+"/web/",work,case="mobile",live=live,screenshots=a.screenshot_dir))
            offline=work/"wdε-workbench.html"
            export_player(offline)
            cases.append(checks(b,offline.as_uri(),work,case="standalone",live=live))
            print(json.dumps(dict(engine=a.engine,browser_version=b.version,status="PASS" if live else "PASS_OFFLINE_ONLY",host_audio_probe=probe,cases=cases),ensure_ascii=False,indent=2))


if __name__=="__main__":main()
