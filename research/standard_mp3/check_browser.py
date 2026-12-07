"""Actual standard HTML audio compatibility; muted transport, no physical playback."""
import argparse,json,math
from pathlib import Path
from playwright.sync_api import sync_playwright
from http.server import ThreadingHTTPServer,SimpleHTTPRequestHandler
import threading,functools
def main():
 p=argparse.ArgumentParser();p.add_argument("directory",type=Path);p.add_argument("--executable",type=Path);p.add_argument("names",nargs="+");a=p.parse_args()
 class Handler(SimpleHTTPRequestHandler):
  def log_message(self,*x):pass
  def do_GET(self):
   if self.path=="/":
    b=b'<!DOCTYPE html><html><body><audio id="player" controls muted></audio></body></html>'
    self.send_response(200);self.send_header("Content-Type","text/html");self.send_header("Content-Length",str(len(b)));self.end_headers();self.wfile.write(b)
   else:super().do_GET()
 server=ThreadingHTTPServer(("127.0.0.1",0),functools.partial(Handler,directory=str(a.directory.resolve())))
 worker=threading.Thread(target=server.serve_forever,daemon=True);worker.start()
 try:
  with sync_playwright() as pw:
   with pw.chromium.launch(headless=True,**({"executable_path":str(a.executable.resolve())} if a.executable else {})) as browser:
    page=browser.new_page();page.goto(f"http://127.0.0.1:{server.server_port}/")
    rows=[]
    for name in a.names:
     result=page.evaluate("""async name=>{
       const a=document.querySelector('#player');
       a.src=encodeURIComponent(name);
       await new Promise((res,rej)=>{a.onloadedmetadata=res;a.onerror=()=>rej(Error(a.error?.message));a.load();});
       await a.play();
       await new Promise(res=>setTimeout(res,250));
       const x={duration:a.duration,currentTime:a.currentTime,paused:a.paused,readyState:a.readyState};
       a.pause();return x;
     }""",name)
     assert result["duration"]>0 and result["currentTime"]>0 and not result["paused"],result
     if not math.isfinite(result["duration"]):result["duration"]=None
     rows.append(dict(file=name,**result))
    print(json.dumps(dict(browser=browser.version,cases=rows,status="PASS"),indent=2,allow_nan=False))
 finally:server.shutdown();server.server_close()
if __name__=="__main__":main()
