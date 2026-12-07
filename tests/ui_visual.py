"""Verify the skill-generated interface in an actual browser at varied viewports."""

import argparse
import json
from pathlib import Path

from playwright.sync_api import sync_playwright
from wde.player_export import player_index

ROOT=Path(__file__).resolve().parent.parent


def luminance(color):
    c=[int(color[i:i+2],16)/255 for i in (1,3,5)]
    lin=[x/12.92 if x<=.04045 else ((x+.055)/1.055)**2.4 for x in c]
    return sum(a*b for a,b in zip(lin,(.2126,.7152,.0722)))


def contrast(a,b):
    hi,lo=sorted((luminance(a),luminance(b)),reverse=True)
    return (hi+.05)/(lo+.05)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--executable",type=Path)
    parser.add_argument("--screenshot-dir",type=Path)
    args=parser.parse_args()
    sizes=[(375,812),(768,1024),(1024,768),(1440,900),(844,390)]
    report=[]
    with sync_playwright() as p:
        kw={"headless":True}
        if args.executable:kw["executable_path"]=str(args.executable.resolve())
        with p.chromium.launch(**kw) as b:
            for width,height in sizes:
                page=b.new_page(viewport={"width":width,"height":height},reduced_motion="reduce")
                requests=[]
                page.on("request",lambda r: requests.append(r.url) if r.url.startswith(("http:","https:")) else None)
                page.goto(player_index().as_uri())
                fonts=page.evaluate("""async()=>Promise.all([
                  document.fonts.load('400 24px Righteous','wd'),
                  document.fonts.load('400 16px Poppins','Audio'),
                  document.fonts.load('600 16px Poppins','Audio')
                ]).then(v=>v.map(f=>f.length>0&&f.every(x=>x.status==='loaded')))""")
                assert all(fonts),fonts
                page.locator("#file").set_input_files(str(ROOT/"examples/demo.wdε"))
                page.wait_for_function("document.querySelector('#status').textContent.startsWith('已就绪')")
                assert page.locator("#waveform").is_visible()
                assert page.locator("#waveBars>rect").count()==80
                assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
                bounds=page.evaluate("""()=>Array.from(document.querySelectorAll('.picker,button,select,input[type=range]')).map(e=>({
                    label:e.id||e.textContent.trim(),width:e.getBoundingClientRect().width,height:e.getBoundingClientRect().height}))""")
                assert all(x["width"]>=43.9 and x["height"]>=43.9 for x in bounds),bounds
                roles=page.evaluate("""()=>Object.fromEntries(['foreground','background','card','card-foreground','muted','muted-foreground','primary','on-primary','accent','on-accent','ring'].map(k=>[k,getComputedStyle(document.documentElement).getPropertyValue('--color-'+k).trim()]))""")
                pairs=[("foreground","background",4.5),("card-foreground","card",4.5),
                       ("muted-foreground","card",4.5),("muted-foreground","muted",4.5),
                       ("muted-foreground","primary",4.5),("on-accent","accent",4.5),
                       ("on-primary","primary",4.5),("accent","primary",4.5),
                       ("ring","background",3)]
                ratios={f"{a}/{z}":round(contrast(roles[a],roles[z]),3) for a,z,limit in pairs}
                for a,z,limit in pairs:assert contrast(roles[a],roles[z])>=limit,(a,z,ratios)
                page.evaluate("document.activeElement.blur(); window.scrollTo(0,0)")
                focus=[]
                for _ in range(9):
                    page.keyboard.press("Tab")
                    f=page.evaluate("""()=>{const e=document.activeElement;
                      const t=e.type==='file'?e.closest('.picker'):e;
                      const s=getComputedStyle(t),r=t.getBoundingClientRect();
                      return {id:e.id||e.className,outline:parseFloat(s.outlineWidth),
                        visible:r.bottom>0&&r.top<innerHeight&&r.right>0&&r.left<innerWidth};}""")
                    focus.append(f)
                assert all(x["outline"]>=2 and x["visible"] for x in focus),focus
                assert page.evaluate("parseFloat(getComputedStyle(document.querySelector('#play')).transitionDuration)<=0.01")
                if args.screenshot_dir and width in (375,1440):
                    args.screenshot_dir.mkdir(parents=True,exist_ok=True)
                    page.evaluate("document.activeElement.blur(); window.scrollTo(0,0)")
                    page.screenshot(path=str(args.screenshot_dir/f"player-{width}.png"),full_page=True)
                if width==375:
                    page.evaluate("document.documentElement.style.fontSize='200%'")
                    assert page.evaluate("document.documentElement.scrollWidth<=innerWidth"),"200% root text scaling overflow"
                assert not requests,requests
                report.append(dict(viewport=[width,height],loaded_fonts=fonts,min_control_height=round(min(x["height"] for x in bounds),2),
                                   min_control_width=round(min(x["width"] for x in bounds),2),contrast_ratios=ratios,
                                   keyboard_focus=focus,reduced_motion=True,external_requests=0,
                                   text_scale_200=(width==375)))
                page.close()
            print(json.dumps({"engine":"chromium","browser_version":b.version,"status":"PASS","cases":report},indent=2,ensure_ascii=False))


if __name__=="__main__":
    main()
