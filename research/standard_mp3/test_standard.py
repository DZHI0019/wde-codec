"""Small reproducible smoke tests using only an original generated PCM fixture."""
import json,os,subprocess,sys,tempfile,unittest
from pathlib import Path
import numpy as np
from scipy.io import wavfile
from evaluate import run,decode,measure
from mp3_domain import accounting,edit
ROOT=Path(__file__).resolve().parent
LAME=Path(os.environ.get("WDE_LAME",ROOT/"build/lame-3.100/frontend/lame")).resolve()
class TestStandard(unittest.TestCase):
 def test_standard(self):
  with tempfile.TemporaryDirectory() as tmp:
   t=Path(tmp); x=np.arange(44100*2)/44100
   a=.023*np.sin(2*np.pi*220*x)+.008*np.sin(2*np.pi*330*x)
   wav=t/"input.wav";wavfile.write(wav,44100,np.rint(a*32767).astype(np.int16))
   rates=[]
   for kb in (128,192,320):
    dst=t/f"p{kb}.mp3"
    run([sys.executable,ROOT/"encode_mp3.py",wav,dst,"--bitrate",kb,"--lame",LAME])
    y=decode(dst,"mp3float",2,44100)
    self.assertEqual(y.shape,(88200,2))
    self.assertLess(np.max(np.abs(y)),.3)
    m=accounting(dst.read_bytes());rates.append(m["declared_main_kbps"])
    bad=subprocess.run([sys.executable,str(ROOT/"encode_mp3.py"),str(wav),str(dst),"--lame",str(LAME)],capture_output=True)
    self.assertNotEqual(bad.returncode,0)
   self.assertTrue(rates[0]<rates[1]<rates[2],rates)
   src=t/"nores.mp3"
   run([LAME,"--silent","--nores","--cbr","-b","128","-m","m",wav,src],env={**os.environ,"WDE_MODE":"stock"})
   original=src.read_bytes();edited,stats=edit(original)
   self.assertEqual(accounting(original),accounting(edited))
   self.assertGreater(stats["changed_scalefactors"],0)
   dest=t/"edited.mp3";dest.write_bytes(edited)
   z=decode(dest,"mp3float",1,44100)
   self.assertEqual(z.shape,(88200,1))
   raw=t/"decoded.wav";run([LAME,"--silent","--decode",dest,raw],env={**os.environ,"WDE_MODE":"stock"})
   self.assertEqual(wavfile.read(raw)[0],44100)
 def test_extreme(self):
  with tempfile.TemporaryDirectory() as tmp:
   t=Path(tmp);x=np.arange(44100*2)/44100
   a=.02*np.sin(2*np.pi*180*x)+.01*np.sin(2*np.pi*509*x)+.006*np.sin(2*np.pi*1210*x)
   wav=t/"fixture.wav";wavfile.write(wav,44100,np.rint(a*32767).astype(np.int16))
   rates=[]
   for kb in (128,192,320):
    dst=t/f"x{kb}.mp3"
    run([sys.executable,ROOT/"encode_mp3.py",wav,dst,"--bitrate",kb,"--mode","extreme","--lame",LAME])
    y=decode(dst,"mp3float",2,44100)
    self.assertEqual(y.shape,(88200,2))
    self.assertTrue(np.isfinite(y).all())
    self.assertLess(np.max(np.abs(y)),.3)
    rates.append(accounting(dst.read_bytes())["declared_main_kbps"])
   self.assertTrue(rates[0]<rates[1]<rates[2],rates)
if __name__=="__main__":unittest.main()
