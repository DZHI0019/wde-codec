"""Real browser acceptance. Run with installed Playwright and the requested engine.

This checks file:// in the actual browser, including Web Audio transport, not
physical speaker/headphone output or listener judgments. Missing engines fail.
"""

import argparse
import json
import os
import shutil
import tempfile
import time
import wave
from pathlib import Path

from playwright.sync_api import sync_playwright
from wde.player_export import export_player, player_index

ROOT = Path(__file__).resolve().parent.parent


def wait_condition(page, script, arg=None, timeout=60000):
    deadline=time.monotonic()+timeout/1000
    while time.monotonic()<deadline:
        if page.evaluate(script,arg):
            return
        page.wait_for_timeout(25)
    raise TimeoutError(f"browser condition timed out: {script}")


def wait_status(page, selector, prefix):
    wait_condition(page,
        "([selector,prefix]) => document.querySelector(selector).textContent.startsWith(prefix)",
        [selector,prefix])


def wait_button(page, value):
    wait_condition(page,
        "value => document.querySelector('#play').textContent === value",
        value,timeout=15000)


def probe_live_audio(browser):
    """Probe the real host audio clock independently of the wdε application.

    Only an explicit unavailable output device permits offline acceptance.
    A running but stalled clock or unexpected error remains a failure.
    """
    page = browser.new_page()
    try:
        page.set_content('<button id="probe">Start silent audio probe</button>')
        page.evaluate("""() => {
          window.probeResult = null;
          document.querySelector('#probe').onclick = async () => {
            let ctx, timer;
            try {
              const Audio = globalThis.AudioContext || globalThis.webkitAudioContext;
              if (!Audio) throw Error('Web Audio unavailable');
              ctx = new Audio();
              const source = ctx.createOscillator(), gain = ctx.createGain();
              gain.gain.value = 0;
              source.connect(gain); gain.connect(ctx.destination); source.start();
              const resumed = await Promise.race([
                ctx.resume().then(() => true, err => ({error: err.name, message: err.message})),
                new Promise(resolve => { timer = setTimeout(() => resolve(false), 8000); })
              ]);
              if (resumed === false || (resumed === true && ctx.state !== 'running')) {
                window.probeResult = {available: false, state: ctx.state, reason: 'resume did not enter running'};
              } else if (resumed !== true) {
                const deviceErrors = ['NotSupportedError', 'AbortError', 'OperationError'];
                window.probeResult = {available: false, state: ctx.state,
                  reason: resumed.message, error: resumed.error, unexpected: !deviceErrors.includes(resumed.error)};
              } else {
                const initial = ctx.currentTime;
                await new Promise(resolve => setTimeout(resolve, 350));
                window.probeResult = {available: ctx.currentTime > initial, state: ctx.state,
                  advance: ctx.currentTime - initial, unexpected: ctx.currentTime <= initial};
              }
            } catch (err) {
              window.probeResult = {available: false, unexpected: true, reason: String(err)};
            } finally {
              clearTimeout(timer);
              if (ctx) void ctx.close().catch(() => {});
            }
          };
        }""")
        page.locator("#probe").click()
        wait_condition(page, "window.probeResult !== null", timeout=15000)
        probe = page.evaluate("window.probeResult")
        if probe.get("unexpected"):
            raise RuntimeError(f"unexpected host audio probe failure: {probe}")
        return probe
    finally:
        page.close()


def actual_play(page, *, seek=False):
    page.locator("#play").click()
    try:
        wait_button(page, "暂停")
    except TimeoutError as exc:
        raise TimeoutError(f"playback start failed: {page.locator('#playStatus').inner_text()}") from exc
    wait_condition(page,"Number(document.querySelector('#seek').value) > 0", timeout=15000)
    # Explicit Web Audio state, not just a changed button.
    assert page.evaluate("context.state") == "running"
    assert page.evaluate("context.currentTime") > 0
    if seek:
        page.locator("#seek").evaluate(
            "el => { el.value = Math.min(0.8, Number(el.max) * .4); el.dispatchEvent(new Event('input',{bubbles:true})); }"
        )
        wait_button(page, "暂停")
        wait_condition(page,"Number(document.querySelector('#seek').value) >= .3", timeout=15000)
    page.locator("#play").click()
    wait_button(page, "播放")
    page.locator("#stop").click()
    assert float(page.locator("#seek").input_value()) == 0



def render_real_graph(page, *, require_audible_data=True):
    """Actual engine OfflineAudioContext; not physical output."""
    result = page.evaluate("""async () => {
      const record = current(), b = record.audioBuffer;
      const channels = b ? Array.from({length:b.numberOfChannels},(_,i)=>b.getChannelData(i)) : record.channels;
      const rate = record.rate;
      const length = Math.min(channels[0].length, Math.round(rate * .75));
      const Offline = globalThis.OfflineAudioContext || globalThis.webkitOfflineAudioContext;
      const ctx = new Offline(channels.length, length, rate);
      const source = ctx.createBufferSource(), gain = ctx.createGain();
      const buffer = ctx.createBuffer(channels.length,length,rate);
      let inputPeak=0,inputEnergy=0,inputCount=0;
      for(let i=0;i<channels.length;i++){
        const ch=channels[i];
        buffer.getChannelData(i).set(ch.subarray(0,length));
        for(const x of ch){
          if(!Number.isFinite(x)) throw Error("nonfinite preview");
          inputPeak=Math.max(inputPeak,Math.abs(x));inputEnergy+=x*x;inputCount++;
        }
      }
      source.buffer = buffer; gain.gain.value = .15;
      source.connect(gain); gain.connect(ctx.destination); source.start();
      const rendered = await ctx.startRendering();
      let peak=0, sum=0, count=0;
      for(let ch=0; ch<rendered.numberOfChannels;ch++){
        for(const x of rendered.getChannelData(ch)){
          if(!Number.isFinite(x)) throw Error("nonfinite rendered audio");
          peak=Math.max(peak,Math.abs(x)); sum+=x*x; count++;
        }
      }
      return {peak,rms:Math.sqrt(sum/count),frames:rendered.length,rate,
              input_peak:inputPeak,input_rms:Math.sqrt(inputEnergy/inputCount)};
    }""")
    assert result["input_peak"] <= 10 ** (-18 / 20) + 1e-6, result
    assert result["input_rms"] <= 10 ** (-30 / 20) + 1e-6, result
    assert result["peak"] <= .15 * 10 ** (-18 / 20) + 1e-6, result
    if require_audible_data:
        assert result["peak"] > 0, result
    return result


def acceptance(browser, html, demo, ref, bad, work, label, *, long_file=None,
               vocal=None, vocal_ref=None, live=True, expect_device_error=False):
    viewport = {"width": 390, "height": 844} if label == "standalone-mobile" else {"width": 1024, "height": 900}
    context = browser.new_context(viewport=viewport)
    page = context.new_page()
    page.set_default_timeout(30000)
    errors, network = [], []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("request", lambda r: network.append(r.url) if r.url.startswith(("http:", "https:")) else None)
    started = time.perf_counter()
    page.goto(html.resolve().as_uri())
    assert "wdε Player" in page.title()
    assert page.locator("#play").is_disabled()
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    assert page.evaluate("async () => { await document.fonts.ready; const f=await Promise.all([document.fonts.load('400 16px Righteous','wd'),document.fonts.load('400 16px Poppins','Audio')]); return f.every(x=>x.length && x.every(y=>y.status==='loaded')); }")
    # Reference alone is a valid entry, and loading must not start audio.
    page.locator("#ref").set_input_files(str(ref))
    wait_status(page, "#refStatus", "参考音频已就绪")
    assert page.locator("#source").input_value() == "ref"
    assert page.locator("#play").is_enabled()
    assert page.evaluate("typeof context === 'undefined'")
    device_error = False
    if live:
        actual_play(page)
    elif expect_device_error and label == "packaged-desktop":
        page.locator("#play").click()
        wait_status(page, "#playStatus", "播放失败")
        wait_button(page,"播放")
        assert float(page.locator("#seek").input_value()) == 0
        device_error = True
    page.locator("#file").set_input_files(str(demo))
    wait_status(page, "#status", "已就绪")
    assert page.locator("#source").input_value() == "codec"
    assert "测试 样本.wdε" in page.locator("#status").inner_text()
    assert page.locator("#bitrate").inner_text().endswith("kb/s")
    assert page.locator("#waveform").is_visible()
    assert page.locator("#waveBars > rect").count() > 0
    assert page.locator("#rate").inner_text() == "44100 Hz"
    assert page.locator("#channels").inner_text() == "2"
    assert page.locator("#duration").inner_text() == "4.000 s"
    wait_button(page, "播放")
    if live:
        actual_play(page, seek=True)
    rendered = render_real_graph(page)
    page.locator("#source").select_option("ref")
    if live:
        actual_play(page)
    page.locator("#source").select_option("codec")
    page.locator("#file").set_input_files(str(bad))
    wait_status(page, "#status", "解码失败")
    assert page.locator("#source").input_value() == "ref"
    assert page.locator("#play").is_enabled()
    page.locator("#clearRef").click()
    assert page.locator("#play").is_disabled()
    assert page.locator("#source").is_disabled()
    page.locator("#ref").set_input_files(str(bad))
    wait_status(page, "#refStatus", "参考音频失败")
    assert page.locator("#play").is_disabled()
    extra = {}
    if vocal and vocal_ref:
        t = time.perf_counter()
        page.locator("#ref").set_input_files(str(vocal_ref))
        wait_status(page, "#refStatus", "参考音频已就绪")
        page.locator("#file").set_input_files(str(vocal))
        wait_status(page, "#status", "已就绪")
        extra["vocal_load_seconds"] = round(time.perf_counter() - t, 3)
        assert page.locator("#duration").inner_text() == "24.000 s"
        assert page.locator("#bitrate").inner_text() == "1422.8 kb/s"
        if live:
            actual_play(page, seek=True)
        extra["vocal_graph"] = render_real_graph(page,require_audible_data=False)
        page.locator("#source").select_option("ref")
        if live:
            actual_play(page)
        extra["reference_graph"] = render_real_graph(page,require_audible_data=False)
        page.locator("#clearRef").click()
        page.locator("#clearCodec").click()
    if long_file:
        page.locator("#file").set_input_files(str(long_file))
        page.wait_for_function("!document.querySelector('#progress').hidden && document.querySelector('#progress').value > 0.015")
        page.locator("#clearCodec").click()
        wait_status(page, "#status", "已取消读取")
        page.locator("#file").set_input_files(str(demo))
        wait_status(page, "#status", "已就绪")
        assert "测试 样本.wdε" in page.locator("#status").inner_text()
        page.locator("#clearCodec").click()
        t = time.perf_counter()
        page.locator("#file").set_input_files(str(long_file))
        wait_status(page, "#status", "已就绪")
        extra["long_load_seconds"] = round(time.perf_counter() - t, 3)
        assert page.locator("#duration").inner_text() == "300.000 s"
        if live:
            actual_play(page, seek=True)
        extra["long_graph"] = render_real_graph(page)
        page.locator("#clearCodec").click()
        assert page.locator("#play").is_disabled()
    assert not errors, errors
    assert not network, network
    result = dict(case=label, seconds=round(time.perf_counter() - started, 3),
                  page_errors=len(errors), external_requests=len(network), digital_graph=rendered,
                  live_playback=live, device_error_verified=device_error, **extra)
    if label == "packaged-desktop":
        page.locator("#file").set_input_files(str(demo))
        wait_status(page, "#status", "已就绪")
        # Visual evidence can be requested without exposing or uploading the file.
        if work:
            page.screenshot(path=str(work / "player-desktop.png"), full_page=True)
    context.close()
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--engine", choices=("chromium", "firefox", "webkit"), default="chromium")
    parser.add_argument("--executable", type=Path, help="optional compatible engine executable")
    parser.add_argument("--long-file", type=Path, help="optional 300-second profile 2 stream")
    parser.add_argument("--vocal-wde", type=Path)
    parser.add_argument("--vocal-reference", type=Path)
    parser.add_argument("--screenshot-dir", type=Path)
    parser.add_argument("--probe-live-audio", action="store_true",
                        help="test the independent real audio clock before accepting offline-only on an unavailable host")
    parser.add_argument("--offline-audio-only", action="store_true",
                        help="actual OfflineAudioContext and UI checks, not live playback acceptance")
    parser.add_argument("--expect-device-error", action="store_true",
                        help="in offline-only mode verify the missing-device timeout")
    parser.add_argument("--audio-backend-label", default="headless engine default",
                        help="record the actual test device/backend (not evidence of physical listening)")
    args = parser.parse_args()
    executable = args.executable or os.getenv(args.engine.upper() + "_PATH")
    if args.probe_live_audio and args.offline_audio_only:
        parser.error("--probe-live-audio and --offline-audio-only are mutually exclusive")
    if args.expect_device_error and not args.offline_audio_only:
        parser.error("--expect-device-error requires --offline-audio-only")
    if bool(args.vocal_wde) != bool(args.vocal_reference):
        parser.error("supply both vocal files or neither")
    with tempfile.TemporaryDirectory() as directory, sync_playwright() as p:
        work = Path(directory)
        demo = work / "测试 样本.wdε"
        shutil.copyfile(ROOT / "examples/demo.wdε", demo)
        ref = work / "参考 音频.wav"
        with wave.open(str(ref), "wb") as f:
            f.setparams((1, 2, 8000, 16000, "NONE", "not compressed"))
            # Quiet, original fixture; tests transport without external media.
            f.writeframes(bytes(32000))
        bad = work / "invalid.wdε"
        bad.write_bytes(b"not a WDE2 or WAV file")
        standalone = export_player(work / "便携 播放器.html")
        kwargs = {"headless": True}
        if executable:
            kwargs["executable_path"] = str(Path(executable).resolve())
        with getattr(p, args.engine).launch(**kwargs) as browser:
            ua_page = browser.new_page()
            ua = ua_page.evaluate("navigator.userAgent")
            ua_page.close()
            probe = probe_live_audio(browser) if args.probe_live_audio else None
            live = not args.offline_audio_only and (probe is None or probe["available"])
            device_error = args.expect_device_error or (probe is not None and not probe["available"])
            if probe is not None:
                print("Independent host audio probe: " + json.dumps(probe), flush=True)
            screenshots = args.screenshot_dir
            if screenshots:
                screenshots.mkdir(parents=True, exist_ok=True)
            cases = [
                acceptance(browser, player_index(), demo, ref, bad, screenshots,
                           "packaged-desktop", long_file=args.long_file,
                           vocal=args.vocal_wde, vocal_ref=args.vocal_reference,
                           live=live, expect_device_error=device_error),
                acceptance(browser, standalone, demo, ref, bad, None, "standalone-mobile",
                           live=live),
            ]
            print(json.dumps({"engine": args.engine, "version": browser.version,
                              "user_agent": ua, "audio_backend": args.audio_backend_label,
                              "status": "PASS" if live else "PASS_OFFLINE_ONLY",
                              "host_audio_probe": probe,
                              "cases": cases},
                             ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
