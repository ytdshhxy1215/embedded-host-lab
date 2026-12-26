"""短时合成提示音。设备不可用时保留视觉提示。"""
import math
import io
import random
import wave
from array import array
try:
    import winsound
except ImportError:
    winsound = None


def sound(name):
    rate = 22050
    rng = random.Random(136)
    samples = array("h")
    noise = 0.0
    span = {"alarm": .52, "motor": .85, "wind": 1.1, "pad": .42}[name]
    for j in range(int(span*rate)):
        t = j / rate
        u = t / span
        noise = .88*noise + .12*rng.uniform(-1,1)
        if name == "alarm":
            value = math.sin(2*math.pi*890*t) * (math.sin(u*2*math.pi)**4)
        elif name == "motor":
            value = noise + .36*math.sin(2*math.pi*(125*t+55*t*t))
        elif name == "wind":
            value = noise*2.2
        else:
            value = math.sin(2*math.pi*(170*t-140*t*t))*math.exp(-u*4)
        envelope = min(1, u*20, (1-u)*15)
        samples.append(round(value*9000*envelope))
    data = io.BytesIO()
    with wave.open(data, "wb") as out:
        out.setparams((1,2,rate,len(samples),"NONE","NONE"))
        out.writeframes(samples.tobytes())
    return data.getvalue()


class SoundFX:
    def __init__(self, parent):
        self.muted = False
        self.available = False
        self.temp = None
        if winsound:
            from tempfile import TemporaryDirectory
            from pathlib import Path
            try:
                self.temp = TemporaryDirectory()
                # 启动时一次性生成四个短音效，播放时直接取临时文件，避免在绘制过程中合成。
                self.files = {}
                for name in ("alarm","motor","wind","pad"):
                    path = Path(self.temp.name) / (name+".wav")
                    path.write_bytes(sound(name))
                    self.files[name] = str(path)
                self.available = True
            except OSError:
                pass

    def set_muted(self, muted):
        self.muted = muted
        if muted:
            self.stop()

    def play(self, name):
        if self.available and not self.muted:
            try:
                # 异步播放不阻塞界面。设备失败时暂停后续声音，报警文字和演出时间轴仍可工作。
                winsound.PlaySound(self.files[name], winsound.SND_FILENAME |
                                   winsound.SND_ASYNC | winsound.SND_NODEFAULT)
            except (RuntimeError, OSError):
                self.available = False

    def stop(self):
        if winsound:
            try:
                winsound.PlaySound(None,0)
            except RuntimeError:
                self.available = False

    def close(self):
        self.stop()
        if self.temp:
            self.temp.cleanup()
            self.temp = None
        self.available = False
