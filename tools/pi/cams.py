"""Runs on the Raspberry Pi of the cart: the newest picture of each camera over HTTP, on this machine only
(reach it through  ssh -L 8790:127.0.0.1:8790 pi). The cameras' own JPEGs are passed on, not re-encoded.

    cams.py                  all three        cams.py other_wrist      the rest comes from arm_server.py
    /                 live page        /frame/head, /frame/wrist, /frame/other_wrist    newest JPEG
"""
import subprocess, sys, threading, time, urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

P = "/dev/v4l/by-path/platform-xhci-hcd."              # by USB socket: /dev/videoN changes when a plug is moved
CAMS = {"head": P + "0-usb-0:1:1.4-video-index0", "wrist": P + "0-usb-0:2:1.0-video-index0",
        "other_wrist": P + "1-usb-0:2:1.0-video-index0"}
NEW = {}                                               # name -> (jpeg, time)


def read(name, dev):
    while True:
        p = subprocess.Popen(["ffmpeg", "-loglevel", "error", "-f", "v4l2", "-input_format", "mjpeg", "-video_size", "1280x720",
                              "-framerate", "30", "-i", dev, "-c", "copy", "-f", "mjpeg", "-"], stdout=subprocess.PIPE)
        b = b""
        while True:
            d = p.stdout.read1(65536)
            if not d:
                break
            b += d
            while True:
                e = b.find(b"\xff\xd9")
                if e < 0:
                    break
                s = b.find(b"\xff\xd8")
                if 0 <= s < e:
                    NEW[name] = (b[s:e + 2], time.time())
                b = b[e + 2:]
        p.wait(); time.sleep(3)


PAGE = """<!doctype html><meta charset=utf-8><title>小车相机</title><style>body{margin:12px;background:#111;color:#eee;font:18px sans-serif}
img{width:100%%;display:block;border-radius:8px}.r{display:grid;grid-template-columns:2fr 1fr;gap:12px}.b{position:relative}
.b:after{content:"";position:absolute;left:0;right:0;top:50%%;border-top:2px dashed #fc0}</style>
<div class=r><div>主相机（黄线是画面正中） <span id=s_head></span><div class=b><img id=head></div></div>
<div>旧手臂的手腕相机 <span id=s_wrist></span><img id=wrist><br>新手臂的手腕相机 <span id=s_other_wrist></span><img id=other_wrist>
<button onclick="for(const k in best)best[k]=0" style="font-size:18px;margin-top:12px">最高分清零</button>
<p>对焦：东西和手臂都别动，慢慢转镜头，让分数尽量高。换了画面就先清零。</p></div></div>
<script>const best={},cv=document.createElement('canvas');cv.width=640;cv.height=360;const cx=cv.getContext('2d',{willReadFrequently:true});
function score(im){ // variance of the Laplacian over the middle of the picture, pixels 1:1; only comparable for the same scene
 cx.drawImage(im,320,120,640,360,0,0,640,360);const d=cx.getImageData(0,0,640,360).data,g=new Float32Array(230400);
 for(let i=0;i<230400;i++)g[i]=.3*d[4*i]+.59*d[4*i+1]+.11*d[4*i+2];let n=0,a=0,q=0;
 for(let y=1;y<359;y++)for(let x=1;x<639;x++){const i=y*640+x,l=4*g[i]-g[i-1]-g[i+1]-g[i-640]-g[i+640];n++;a+=l;q+=l*l}return q/n-(a/n)**2}
for(const n of ['head','wrist','other_wrist']){const e=document.getElementById(n);const go=()=>{const i=new Image();
i.onload=()=>{e.src=i.src;const v=score(i);best[n]=Math.max(best[n]||0,v);const o=document.getElementById('s_'+n);
o.innerHTML='清晰度 <b style="font-size:30px;color:'+(v>.95*best[n]?'#5f5':'#fc0')+'">'+v.toFixed(0)+'</b>，最高 '+best[n].toFixed(0);
setTimeout(go,n=='head'?60:150)};i.onerror=()=>setTimeout(go,1500);i.src='/frame/'+n+'?'+Date.now()};go()}</script>""".replace("%%", "%")


class H(BaseHTTPRequestHandler):
    def do_GET(self):
        n = self.path.split("?")[0].replace("/frame/", ""); f = NEW.get(n)
        if self.path.startswith("/frame/") and not f:      # a camera has one owner: the arm server, when it runs
            try:
                f = (urllib.request.urlopen("http://127.0.0.1:8765/frame/" + n, timeout=1).read(), time.time())
            except OSError:
                pass
        if self.path.startswith("/frame/"):
            ok = f and time.time() - f[1] < 2; body, kind = (f[0], "image/jpeg") if ok else (b"no picture", "text/plain")
        else:
            ok, body, kind = True, PAGE.encode(), "text/html"
        self.send_response(200 if ok else 503); self.send_header("Content-Type", kind); self.send_header("Cache-Control", "no-store")
        if ok and f:
            self.send_header("X-Time", str(f[1]))
        self.send_header("Content-Length", str(len(body))); self.end_headers(); self.wfile.write(body)

    def log_message(self, *a):
        pass


if __name__ == "__main__":
    for c in [(n, d) for n, d in CAMS.items() if n in (sys.argv[1:] or CAMS)]:
        threading.Thread(target=read, args=c, daemon=True).start()
    ThreadingHTTPServer(("127.0.0.1", 8790), H).serve_forever()
