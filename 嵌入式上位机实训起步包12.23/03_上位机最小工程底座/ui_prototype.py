"""ICU-404 · 课程静态原型。仅依赖 PyQt6，所有读数和操作均为本地示例。"""
import sys
from math import exp, sin

from PyQt6 import QtCore as C, QtGui as G, QtWidgets as W
from PyQt6.QtCore import Qt

GREEN, CYAN, GOLD = "#53ed91", "#47d8f5", "#ffca60"
INK, SUB, EDGE = "#e4eef6", "#9bafc2", "#2b4052"
FONT, NUM = "Microsoft YaHei UI", "Arial"
STYLE = """
QWidget { font-family: 'Microsoft YaHei UI', sans-serif; font-size: 14px; color: #e4eef6; }
QMainWindow, QDialog, #base { background: #09131e; }
QLabel { background: transparent; color: #e4eef6; }
#panel { background: #122233; border: 1px solid #2b4052; border-radius: 7px; }
#monitor { background: #040a10; border: 1px solid #284154; border-radius: 7px; }
#bar { background: #132538; }
QPushButton,QSpinBox,QComboBox,QLineEdit {
 background: #1b3044; border: 1px solid #395369; border-radius: 4px;
 padding: 5px 10px; min-height: 20px;
}
QPushButton:hover { background: #284961; }
QPushButton:pressed, QPushButton:checked { background:#134655; color:#83ecff; border-color:#338498; }
QPushButton:disabled,QSpinBox:disabled,QComboBox:disabled {color:#718598; border-color:#293d4e; background:#142436;}
QPushButton:focus,QSpinBox:focus,QLineEdit:focus,QComboBox:focus {border-color: #6cd9f4;}
QSlider::groove:horizontal { height: 4px; background: #354c5f; border-radius: 2px; }
QSlider::sub-page:horizontal {background: #3badd0; border-radius: 2px;}
QSlider::handle:horizontal {background: #c3ebff; width: 13px; margin: -5px 0; border-radius: 6px;}
QComboBox QAbstractItemView, QTableWidget { background: #112131; color: #dce9f3; selection-background-color:#25556a; }
QHeaderView::section {background: #1d354b;color:#c6d9e6;padding:8px;border:none;}
QPushButton#navigation {border:none; border-radius:0; font-size:16px; padding:0 17px; color:#c1cfdf; background:transparent; border-bottom:3px solid transparent;}
QPushButton#navigation:hover { background:#19354c; }
QPushButton#navigation:checked { color:#e5faff; background:#1a3c50; border-bottom:3px solid #49cee2; font-weight:bold; }
QPushButton#stop {background:#af2839;border:1px solid #f3485d;font-weight:bold;color:white;min-height:30px;}
QPushButton#stop:hover {background:#d6384a;}
QPushButton#stop:disabled {background:#561825; color:#ffacaf;}
QPushButton#primary {background:#14677e;border-color:#348da0;}
QPushButton#primary:hover {background:#197e92;}
QPushButton#primary:disabled {background:#253649;}
#tile {background:#1a3145;border-radius:5px;}
QProgressBar {border:none; background:#293f54;border-radius:3px;}
QProgressBar::chunk {background:#54c7dc; border-radius:3px;}
QPlainTextEdit {background:transparent; border:0; color:#c3d4df; font:14px 'Consolas','Microsoft YaHei UI';}
"""


def box(vertical=False, kind="", margin=0, gap=8):
    widget = W.QFrame()
    widget.setObjectName(kind)
    layout = (W.QVBoxLayout if vertical else W.QHBoxLayout)(widget)
    layout.setContentsMargins(margin, margin, margin, margin)
    layout.setSpacing(gap)
    return widget, layout


def label(text, size=14, color=INK, bold=False, family=FONT):
    item = W.QLabel(text)
    item.setStyleSheet(f"color:{color};font:{'bold' if bold else 'normal'} {size}px '{family}';")
    return item


def btn(text, slot=None):
    item = W.QPushButton(text)
    item.setCursor(Qt.CursorShape.PointingHandCursor)
    if slot:
        item.clicked.connect(slot)
    return item


def rule():
    item = W.QFrame()
    item.setFixedHeight(1)
    item.setStyleSheet("background:" + EDGE)
    return item


def write(p, x, y, text, size, color, family=FONT, bold=False):
    font = G.QFont(family)
    font.setPixelSize(size)
    font.setBold(bold)
    p.setFont(font)
    p.setPen(G.QColor(color))
    p.drawText(C.QPointF(x, y), text)


class Trace(W.QWidget):
    """示意波形与读数共享一行，尺寸根据布局分配的绘图区计算。"""

    def __init__(self, channel):
        super().__init__()
        self.channel = channel
        self.alarm = False
        self.online = True
        self.setMinimumSize(510, 92)

    @staticmethod
    def ecg(t):
        def wave(center, width):
            return exp(-((t - center) / width)**2)
        return (.105*wave(.16, .038) - .12*wave(.284, .012)
                + .98*wave(.307, .010) - .26*wave(.333, .014)
                + .22*wave(.57, .078))

    def paintEvent(self, event):
        p = G.QPainter(self)
        i, w, h = self.channel, self.width(), self.height()
        right = w - max(232, min(350, int(.26*w)))
        color = (GREEN, CYAN, GOLD)[i]
        alert = self.alarm and i != 2
        if alert:
            color = "#ff737e"
            p.fillRect(right, 0, w-right, h, G.QColor("#39151d"))
        p.fillRect(right, 0, 1, h, G.QColor("#203849"))
        gap = 20
        end = right - gap
        top, base = 30, h - (26 if i == 2 else 13)
        height = base-top
        for x in range(end, gap, -16):
            strong = (end-x) % 80 == 0
            p.fillRect(x, top, 1, height, G.QColor("#142530" if strong else "#0b1821"))
        for y in range(base, top, -16):
            p.fillRect(gap, y, end-gap, 1, G.QColor("#101f29"))
        p.setRenderHint(G.QPainter.RenderHint.Antialiasing)
        write(p, gap, 20, ["ECG   II", "PLETH", "TEMP"][i], 15, color, NUM, True)
        write(p, gap+70, 20, ["心电  ·  II 导联", "脉搏波  ·  示意", "体温趋势  ·  示意"][i], 13, color)
        if i == 0:
            write(p, end-151, 20, "6 s / 屏     ·     合成示意", 13, SUB, NUM)
        elif i == 1:
            write(p, end-56, 20, "6 s / 屏", 13, SUB)
        else:
            for j, text in enumerate(["14:11", "14:16", "14:21", "14:26"]):
                write(p, gap+(end-gap-35)*j/3, h-6, text, 12, SUB, NUM)
        if not self.online:
            write(p, gap, h*.65, "监护仪已断开", 15, SUB)
            write(p, right+32, h*.65, "—", 35, SUB)
            return
        trace = G.QPainterPath()
        bpm = 126 if self.alarm else 78
        trend = [36.5,36.5,36.6,36.5,36.6,36.6,36.6,36.7,36.7,
                 36.6,36.7,36.7,36.7,36.8,36.7,36.7]
        if self.alarm:
            trend[-4:] = [36.9,37.2,37.6,38.1]
        if i == 0:
            x, y = gap, base-height*.27
            cal = G.QPainterPath(C.QPointF(x, y))
            for dx, dy in [(5,0),(5,-.47),(18,-.47),(18,0),(23,0)]:
                cal.lineTo(x+dx, y+height*dy)
            p.setPen(G.QPen(G.QColor(color), 1.3))
            p.drawPath(cal)
            gap += 31
        count = 2*(end-gap) if i < 2 else 15
        for k in range(count+1):
            u = k/count
            x = gap+(end-gap)*u
            t = (u*bpm/10 + .09*sin(u*8) + .17 - i*.36) % 1
            if i == 0:
                v = self.ecg(t) + .010*sin(x*.73) + .007*sin(1.91*x) + .024*sin(x*.045)
                y = top+height*(.73-.67*v)
            elif i == 1:
                v = (t/.143)**2*exp(2-2*t/.143) + .225*exp(-((t-.445)/.094)**2)
                y = top+height*(.9-.76*v*(.97+.05*sin(u*17)))
            else:
                y = top+height*(.77-(trend[k]-36.5)*(.38 if self.alarm else 1.75))
            if k:
                trace.lineTo(x, y)
            else:
                trace.moveTo(x, y)
        if i:
            fill = G.QPainterPath(trace)
            fill.lineTo(end, base)
            fill.lineTo(gap, base)
            gradient = G.QLinearGradient(0, top, 0, base)
            gradient.setColorAt(0, G.QColor("#32"+color[1:]))
            gradient.setColorAt(1, G.QColor("#02"+color[1:]))
            p.fillPath(fill, gradient)
        p.setPen(G.QPen(G.QColor(color), 1.8, Qt.PenStyle.SolidLine,
                        Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        p.drawPath(trace)
        if i == 2:
            p.setBrush(G.QColor(color))
            for j in range(16):
                p.drawEllipse(trace.pointAtPercent(0) if not j else
                              C.QPointF(trace.elementAt(j).x, trace.elementAt(j).y), 2.25, 2.25)

        write(p, right+17, 22, ["HR   心率", "SpO₂   血氧饱和度", "TEMP   体温"][i], 14, color, bold=True)
        write(p, w-(48 if i==0 else 34), 22, ["bpm", "%", "°C"][i], 14, color, NUM)
        value = (["126", "91", "38.1"] if self.alarm else ["78", "98", "36.7"])[i]
        size = min(int((h-18)*.87), 128 if i<2 else 99, int((w-right-74)/(len(value)*.59)))
        font = G.QFont(NUM)
        font.setPixelSize(size)
        font.setBold(True)
        p.setFont(font)
        p.setPen(G.QColor(color))
        p.drawText(C.QRectF(right+10, 22, w-right-(64 if i<2 else 20), h-24),
                   Qt.AlignmentFlag.AlignCenter, value)
        if i < 2:
            write(p, w-59, h*.51, ["上限","下限"][i], 12, SUB)
            write(p, w-59, h*.51+23, ["115", "93"][i], 19, color, NUM, True)


class WardIllustration(W.QWidget):
    shot = 0
    seconds = None
    vitals = (78, 98, 36.7)
    ecg_points = None
    hover = -1
    selected = C.pyqtSignal(int)
    screen = C.QRectF(-35, 27, 216, 130)
    joint = C.QRectF(276, 4, 194, 135)

    def __init__(self):
        super().__init__()
        self.setMouseTracking(True)
        self.setAccessibleName("病房。点击监护仪或机械臂打开详情。")

    def scale_factor(self):
        return min(self.width()/788, self.height()/280)

    def locate(self, pos):
        # 把鼠标位置从窗口像素换回病房绘图坐标，缩放后仍能点中屏幕和机械臂。
        point = ((pos - C.QPointF(self.width()/2, self.height()/2))
                 / self.scale_factor() + C.QPointF(350,140))
        if self.screen.contains(point):
            return 0
        if self.joint.contains(point):
            return 1
        return -1

    def mouseMoveEvent(self, event):
        self.hover = self.locate(event.position())
        self.setCursor(Qt.CursorShape.PointingHandCursor if self.hover >= 0 else Qt.CursorShape.ArrowCursor)
        self.update()

    def leaveEvent(self, event):
        self.hover = -1
        self.update()

    def mousePressEvent(self, event):
        target = self.locate(event.position())
        if event.button() == Qt.MouseButton.LeftButton and target >= 0:
            # 这里只发出页面编号。外层窗口统一处理切页，正式版还可以先停止演出。
            self.selected.emit(target)

    def draw_monitor(self, p):
        p.save()
        p.translate(self.screen.topLeft())
        # 原型传入示例值，正式窗口在 on_packet 中填入 A 路读数。离线时用空值清屏。
        hr, oxygen, temp = self.vitals or (None,None,None)
        high, low = hr is not None and hr>115, oxygen is not None and oxygen<93
        red = "#ff6671"
        border = "#91edf9" if self.hover == 0 else red if high or low else "#789fb4"
        p.setPen(G.QPen(G.QColor(border), 2))
        p.setBrush(G.QColor("#162e40"))
        p.drawRoundedRect(C.QRectF(0,0,216,130), 7,7)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(G.QColor("#030d16"))
        p.drawRoundedRect(C.QRectF(4,4,208,122), 5,5)
        p.fillRect(C.QRectF(5,5,206,17),G.QColor("#582536" if high or low else "#142c40"))
        write(p, 11, 17, "06  /  "+("超限" if high or low else "床旁监护" if hr else "已断开"),9,INK,bold=True)
        write(p, 150, 17, "点击放大  ↗", 9, "#9edff0", bold=True)
        col = red if high else GREEN
        write(p, 11, 34, "ECG   II", 8,col,NUM,True)
        write(p, 146, 34, "HR     bpm",8,col,NUM,True)
        if hr:
            data = self.ecg_points
            if data is None:
                data = [Trace.ecg((x/325*hr/20)%1) for x in range(326)]
            wave = G.QPainterPath()
            p.setClipRect(C.QRectF(9,35,132,39))
            for i, v in enumerate(data):
                x = 10 + 129*i/max(len(data)-1,1)
                y = 62 - v*25
                if i: wave.lineTo(x,y)
                else: wave.moveTo(x,y)
            p.setPen(G.QPen(G.QColor(col),1.05))
            p.drawPath(wave)
            p.setClipping(False)
        write(p, 145, 66, str(hr) if hr else "—", 31, col, NUM, True)
        p.fillRect(C.QRectF(10,75,195,.65),G.QColor("#2a4250"))
        p.fillRect(C.QRectF(102,81,.65,39),G.QColor("#2a4250"))
        for x,tag,value,c in [(12,"SpO₂   %",str(oxygen) if hr else "—",red if low else CYAN),
                              (113,"TEMP   °C",f"{temp:.1f}" if hr else "—",GOLD)]:
            write(p,x,88,tag,9,c,NUM,True)
            write(p,x,118,value,28,c,NUM,True)
        p.restore()

    def paintEvent(self, event):
        p = G.QPainter(self)
        p.setRenderHint(G.QPainter.RenderHint.Antialiasing)
        p.fillRect(self.rect(), G.QColor("#102334"))
        s = self.scale_factor()
        p.translate(self.width()/2, self.height()/2)
        p.scale(s,s)
        p.translate(-350,-140)
        def color(c):
            return G.QColor("#"+c) if isinstance(c,str) else c
        def grad(y,h,*cs):
            g=G.QLinearGradient(0,y,0,y+h)
            for i,c in enumerate(cs):
                g.setColorAt(i/(len(cs)-1),color(c))
            return g
        def style(c,stroke=None,w=1):
            p.setBrush(G.QBrush(color(c)) if c else C.Qt.BrushStyle.NoBrush)
            p.setPen(G.QPen(color(stroke),w,C.Qt.PenStyle.SolidLine,C.Qt.PenCapStyle.RoundCap,C.Qt.PenJoinStyle.RoundJoin) if stroke else C.Qt.PenStyle.NoPen)
        def rect(x,y,w,h,c,r=0,stroke=None,t=1):
            style(c,stroke,t)
            p.drawRoundedRect(C.QRectF(x,y,w,h),r,r)
        def dot(x,y,r,c,stroke=None,t=1):
            style(c,stroke,t)
            p.drawEllipse(C.QPointF(x,y),r,r)
        def path(c,*pts,stroke=None,w=1):
            style(c,stroke,w)
            a=G.QPainterPath(C.QPointF(*pts[0]))
            for v in pts[1:]:
                if len(v)==2: a.lineTo(*v)
                else: a.cubicTo(*v)
            p.drawPath(a)
        def line(c,w,*pts):
            path(None,*pts,stroke=c,w=w)
        wall=grad(0,225,"14293e","385b73","243e55","193047")
        rect(-600,-300,1900,600,wall)
        for x in range(-540,1300,110):
            rect(x,0,2,222,"50203249")
            rect(x+2,0,1,222,"234e849b")
        rect(-600,213,1900,8,"132638")
        rect(-600,221,1900,300,grad(221,68,"2b4658","112336"))
        for x in range(-500,1300,90):
            line("30203949",1,(x,221),(x+(x-350)*.55,320))
        for y in (237,267): rect(-600,y,1900,1,"40365061")
        rect(-600,-40,1900,54,"112335")
        rect(-600,14,1900,4,"4e778d")
        for x in (30,250,520):
            rect(x,6,146,6,"72b6ce",3)
            rect(x+3,6,140,4,"dcfafe",2)
            path(grad(10,127,"325ce9ff","0064dbff"),(x,11),(x+146,11),(x+207,137),(x-61,137))
        # Window and distant skyline
        rect(492,28,194,132,"102537",6,"47687d",2)
        rect(498,34,182,120,grad(34,120,"21415f","5796af","a0c9ca"),2)
        for i in range(14):
            x=498+i*13
            y=75+(i*37)%42
            rect(x,y,13,154-y,"456b80")
        for i in range(9):
            x=498+i*20
            y=86+(i*27)%43
            rect(x,y,18,154-y,"233e56")
            rect(x+4,y-4,10,4,"233e56")
            for j in range(2):
                for k in range(int((151-y)/8)):
                    rect(x+4+j*7,y+5+k*8,4,3,"81bfce" if (k+i+j)%3 else "385771")
        for x in (521,610):
            path("145ef8fc",(x,34),(x+28,34),(x-14,154),(x-42,154))
        for x in (553,615): rect(x,32,6,124,"172f43")
        rect(493,154,192,6,"67899b",2)
        # Wall service rail
        rect(-500,101,978,23,"162e42",3)
        rect(-500,101,978,3,"7395a4")
        rect(-500,118,978,2,"405e71")
        for x in (30,204,233,262,400,429):
            rect(x,106,21,10,"59778a",2)
            for i in (5,15): dot(x+i,111,3,"192f45")
        # Storage
        for x in (13,601):
            rect(x+4,172,83,52,"132b3f",4)
            rect(x,164,89,54,"36546b",3)
            rect(x-3,160,95,6,"89a6b1",2)
            for y in (169,185,201):
                rect(x+3,y,82,14,"527184",2)
                rect(x+33,y+2,22,3,"213d50",1)
        for x,h in ((612,18),(627,27),(642,14)):
            rect(x,160-h,11,h,"8ab7c1",2)
            rect(x+2,156-h,7,5,"275968",1)
            rect(x,164-h,11,6,"bed5da")
        # Monitor
        rect(66,116,11,44,"658b9d")
        rect(49,156,46,4,"93adba",2)
        line("102b3b",3,(115,133),(120,205,189,218,286,157))
        # Overhead arm
        steel=grad(28,97,"d3e6ec","87a9ba","60859c")
        rect(383,-12,70,35,"445e73",6)
        rect(392,17,52,15,"9dbac8",4)
        rect(402,27,31,24,"203b51",4)
        # 原型用固定时间展示分镜，正式版传入连续的病房时间。下面用平滑函数衔接伸臂、提起和出窗。
        t = self.seconds if self.seconds is not None else (0,6,8.7)[self.shot]
        def smooth(t):
            u = max(0.,min(1.,t))
            return u*u*(3-2*u)
        reach = smooth((t-3)/1.4)
        lift = smooth((t-4.4)/2)
        fly = smooth((t-7.15)/1.65)
        swing = smooth((t-6.5)/1.2)
        x2, y2 = 323+6*reach + 83*swing, 88+12*reach-50*lift
        x1, y1 = 358-18*reach+33*swing,41+12*reach-18*lift
        j1,j2,j3 = getattr(self, "feedback", (0,0,0))
        # 开始时沿用 B 路姿态，随伸臂进度逐渐过渡到漫画轨迹。这里的坐标只用于画图。
        blend = 1-reach
        x1 += blend*j1*.07
        y1 += blend*j2*.1
        x2 += blend*(j1*.13+j2*.16)
        y2 += blend*j2*.14
        line("142d41",7,(423,40),(408,86,369,43,x1,y1),(328,61,332,100,x2,y2))
        for a,b in (((418,51),(x1,y1)),((x1,y1),(x2,y2))):
            for c,thick in (("142f44",24),("7597ab",20),("bdd3dd",14)):
                line(c,thick,a,b)
            line("486c82",3,a,b)
        for x,y,r in ((418,51,17),(x1,y1,15),(x2,y2,12)):
            dot(x,y,r,"b4cbd6","153147",2)
            dot(x,y,r*.69,"28475c")
            dot(x,y,r*.4,"486b80","61d9d8",2)
        p.save()
        p.translate(x2,y2)
        p.rotate((27+j3*.4)*(1-reach)-32*swing)
        rect(-8,10,16,10,"16394b")
        rect(-14,17,28,17,"b7cdd6",5)
        rect(-12,30,24,7,"1e4053",2)
        rect(-9,34,18,3,"6effed",1)
        for i in (-1,1):
            gap = 4 if getattr(self,"gripped",False) and t<3 else 13
            line("87b2c4",4,(i*10,37),(i*gap,44),(i*(gap-4),50))
        p.restore()
        # Infusion stand
        for x in (204,573):
            rect(x-2,53,4,179,"799baa",2)
            line("97b7c6",3,(x-18,61),(x-18,54),(x+17,54),(x+17,61))
            line("658a9d",5,(x-17,234),(x,226),(x+17,234))
            for i in (-17,17): dot(x+i,236,4,"102335")
            rect(x-23,63,15,33,"bed9dd",4,"ddf8fa")
            rect(x-21,76,11,16,"49bccc",2)
            rect(x-18,96,5,7,"97b9c7",1)
            line("92d9df",1.5,(x-16,103),(x-16,128,x+6,116,x,147))
        rect(557,118,33,42,"94afbf",4)
        rect(561,123,25,17,"122e41",2)
        rect(564,129,16,3,"58ebc8",1)
        for x in (565,573,581): dot(x,149,2,"38596c")
        # Bed chassis
        p.save()
        p.translate(359,252)
        p.scale(1,.059)
        dot(0,0,243,"86102132")
        p.restore()
        for x in (222,489):
            dot(x,245,12,"0e1e30")
            dot(x,245,7,"6b899a")
            dot(x,245,3,"2b4658")
            rect(x-6,228,12,14,"97b2bd",3)
        rect(209,222,296,13,"57768a",5)
        rect(210,222,293,5,"adc5cf",2)
        for x in (278,403):
            rect(x,203,31,21,"456072",3)
            rect(x+3,206,20,14,"92acbb",2)
        rect(176,193,370,17,"597788",6)
        rect(176,190,370,10,"bfd2d8",4)
        rect(179,174,360,20,"789eaf",8)
        rect(180,171,356,13,"d0e6e8",6)
        # Pillow, patient and oxygen mask
        path("aac8d6",(185,172),(174,162,192,128,207,129),(228,130),(245,170),(237,175))
        path("deeeef",(185,164),(186,146,192,127,204,132),(225,146),(241,174),(210,172))
        p.save()
        p.translate(329 + 106*swing + 215*fly, 156 - 50*lift - 18*swing - 16*sin(fly*3.14))
        p.scale(1-.59*fly,1-.59*fly)
        p.rotate(-6*lift - 10*fly)
        p.translate(-329,-156)
        if fly:
            for y in (146,166,186):
                line("b7e9ef",3,(-5,y),(181,y))
        path("cf977e",(209,157),(211,146,217,140,228,141),(235,143),(241,139),(242,145),(249,149),(248,155),(268,157),(263,171),(222,170))
        path("edb99b",(211,151),(222,139),(235,144),(241,140),(242,146),(248,149),(245,155),(224,160))
        path("253348",(221,141),(208,128,191,146,202,160),(206,167,216,170,225,166),(224,159),(215,158),(214,153),(221,146))
        dot(219,158,4,"e2ae94")
        line("624943",1.5,(225,147),(229,148))
        line("5c98a4",2,(206,153),(237,148))
        path("a2dce1",(234,141),(240,135,252,142,252,149),(245,155),(236,148),stroke="4996a6",w=1.5)
        if lift < .05:
            line("78cdce",4,(247,141),(237,116,177,128,163,148))
        # Bed linen
        path(grad(144,56,"d7eced","8dbbc9","557e96"),(236,177),(248,149,274,139,303,147),(342,157,382,151,405,154),(451,161,470,163,490,153),(506,147,524,164,525,179),(527,193),(249,193))
        path("719eb0",(252,179),(289,149,310,186,365,161),(343,185,293,175,284,189))
        path("709bad",(366,177),(417,152,452,182,493,160),(467,181,421,166,397,184))
        path("b9d9e0",(237,178),(242,159,259,146,273,144),(282,145),(263,152,255,164,248,181))
        p.restore()
        for x in (174,528):
            rect(x,147,15,60,"7894a7",5)
            rect(x,145,11,51,"c4dbe0",4)
        for x in (250,397):
            rect(x,176,113,27,"5a8297",6)
            rect(x,174,113,25,"abc7d3",6)
            rect(x+8,179,97,9,"35566b",4)
            rect(x+11,191,26,4,"258593",2)
            for i in (91,98,105): dot(x+i,193,2,"54768a")
        self.draw_monitor(p)
        if t < 3:
            rect(364,85,101,20,"132b40",5,"87e1f6" if self.hover==1 else "518698",1)
            write(p,373,99,"机械臂设置   ↗",10,"#b5eeff",bold=True)
        p.end()


class ExteriorIllustration(W.QWidget):
    landed = False

    def paintEvent(self, event):
        p = G.QPainter(self)
        p.setRenderHint(G.QPainter.RenderHint.Antialiasing)
        s = min(self.width()/700, self.height()/286)
        p.translate(self.width()/2,self.height()/2)
        p.scale(s,s)
        p.translate(-350,-143)
        def col(c):
            return G.QColor("#"+c) if isinstance(c,str) else c
        def fade(y,h,*colors):
            g=G.QLinearGradient(0,y,0,y+h)
            for i,c in enumerate(colors):
                g.setColorAt(i/(len(colors)-1),col(c))
            return g
        def style(c,k=None,t=1):
            p.setBrush(G.QBrush(col(c)) if c else C.Qt.BrushStyle.NoBrush)
            p.setPen(G.QPen(col(k),t,C.Qt.PenStyle.SolidLine,C.Qt.PenCapStyle.RoundCap,C.Qt.PenJoinStyle.RoundJoin) if k else C.Qt.PenStyle.NoPen)
        def box(x,y,w,h,c,r=0,k=None,t=1):
            style(c,k,t)
            p.drawRoundedRect(C.QRectF(x,y,w,h),r,r)
        def oval(x,y,a,b,c,k=None,t=1):
            style(c,k,t)
            p.drawEllipse(C.QRectF(x-a,y-b,2*a,2*b))
        def shape(c,*pts,k=None,t=1):
            style(c,k,t)
            q=G.QPainterPath(C.QPointF(*pts[0]))
            for v in pts[1:]:
                if len(v)==2: q.lineTo(*v)
                else: q.cubicTo(*v)
            p.drawPath(q)
        def line(c,t,*pts):
            shape(None,*pts,k=c,t=t)
        box(-2000,-2000,4700,4600,fade(0,210,"183552","47829c","94c7c9"))
        oval(585,46,27,27,"21cdf8f9")
        oval(585,46,19,19,"d1eeeb")
        for j in range(46):
            oval((j*127)%700,(j*j*17)%106,1,1,"8be9ffff")
        for i in range(-12,35):
            x=i*29
            y=81+(i*43)%60
            box(x,y,28,210-y,"527e92")
            box(x+5,y-8,14,8,"527e92")
        for i in range(-8,25):
            x=i*46
            y=107+(i*69)%74
            box(x,y,44,210-y,"294963")
            box(x+32,y,12,210-y,"203951")
            for j in range(3):
                for h in range((210-y)//12):
                    box(x+5+j*9,y+5+12*h,5,6,("78bfc8","446983","c3d8ba","456d87")[(j+h*i+i)%4])
        box(-2000,203,4700,1900,fade(203,98,"476477","142d42"))
        for i in range(-5,11):
            line("314c60",1,(i*80,203),(i*122-190,326))
        for y in (220,255,302): box(-2000,y,4700,1,"294257")
        for x in range(246,840,56):
            box(x,210,32,3,"79929f")
        # Hospital facade
        box(-2000,-900,2172,1126,"7599af")
        shape("3c617b",(168,-900),(238,-900),(238,201),(168,226))
        for y in (-55,10,75,140):
            box(-2000,y,2168,5,"b0cbd5")
            box(-2000,y+5,2168,4,"52778f")
            shape("28485e",(168,y),(238,y-7),(238,y+1),(168,y+9))
            for x in (-52,12,76):
                box(x,y+15,55,41,"29485f",2)
                for z in (x+3,x+29):
                    box(z,y+18,23,34,fade(y+18,34,"9ddad9","5693ad") if y==10 else "416984")
                    shape("254de7ef",(z+9,y+18),(z+19,y+18),(z+6,y+52),(z,y+52))
                box(x-2,y+54,59,4,"c2d6de")
            for x in (177,207):
                box(x,y+12,21,33,"173349")
                box(x+3,y+14,16,28,"5ac6d4" if y==10 else "33546a")
        box(24,67,134,51,"17344c",6,"b5d4dd",2)
        box(36,86,33,12,"ff6866",1)
        box(46,76,13,32,"ff6866",1)
        p.setPen(col("e1fcfa"))
        font=G.QFont("Arial")
        font.setBold(True)
        font.setPixelSize(32)
        p.setFont(font)
        p.drawText(C.QRectF(75,67,77,51),C.Qt.AlignmentFlag.AlignCenter,"ICU")
        for x in (270,596,638,690):
            box(x,176,6,32,"1d3548")
            oval(x+3,175,16,22,"1a5260")
            oval(x-1,168,12,17,"327580")
        # Inflatable safety cushion
        oval(421,254,179,24,"86142536")
        box(264,221,316,43,fade(221,43,"fa9739","c45129"),18,"623931",2)
        for x in range(285,566,34):
            box(x,236,14,26,"db652c",6)
            box(x+2,240,10,16,"ffc25f",3)
        box(264,200,316,43,"ff9b3c",20,"ffe4a7",2)
        box(282,205,280,32,"ffd17a",16)
        oval(422,221,104,15,"f89236")
        oval(422,221,69,11,"ffdc97")
        oval(422,221,34,6,"f79439")
        for x in (290,539):
            box(x,211,13,17,"fff0be",5)
        ink="193447"
        if self.landed:
            oval(422,222,80,11,"954c3a2e")
            for x,d in ((338,-1),(505,1)):
                for j in range(3):
                    line("ffdd88",4,(x,196+j*10),(x+d*(18+j*3),173+j*15))
            p.translate(420,186)
            p.rotate(-10)
        else:
            for x,y in ((351,48),(379,21),(435,6),(477,19),(495,64)):
                line("9ad3ffff",3,(x,y),(x-2,y+34))
                line("9ad3ffff",2,(x-2,y+41),(x-2,y+46))
            oval(422,222,42,5,"663e3029")
            p.translate(416,104)
            p.rotate(-24)
        # Pajamas and slippers
        for d in (-1,1):
            p.save()
            p.scale(d,1)
            knee=(30,21) if self.landed else (29,28)
            foot=(56,20) if self.landed else (41,11)
            for c,t in ((ink,22),("7bc5cf",17)):
                line(c,t,(8,11),knee,foot)
            line("d2f2ef",3,(29,15),(29,27))
            oval(*foot,10,13,"386883",ink,2)
            line("92b9c9",3,(foot[0]+1,foot[1]-7),(foot[0]+4,foot[1]+5))
            hand=(51,-32) if not self.landed else (54,-19)
            for c,t in ((ink,18),("98d7db",14)):
                line(c,t,(13,-8),(35,-8),hand)
            oval(*hand,8,8,"ffcb9d",ink,2)
            line(ink,6,(hand[0]-5,hand[1]),(hand[0]-9,hand[1]-6))
            line("ffcb9d",3,(hand[0]-4,hand[1]),(hand[0]-9,hand[1]-6))
            p.restore()
        box(-21,-17,42,39,"a3e2e1",11,ink,2)
        for x in (-13,-4,5,14): box(x,-9,4,28,"67b8c3",2)
        line("337584",2,(-12,-14),(0,-2),(12,-14))
        for y in (4,12): oval(0,y,2,2,ink)
        for x in (-25,25): oval(x,-29,6,7,"f7ae85",ink,2)
        oval(0,-32,26,24,"ffce9d",ink,2)
        for x in (-11,11):
            if self.landed:
                line(ink,3,(x-4,-29),(x,-35),(x+4,-29))
            else:
                oval(x,-31,5,6,"f8ffff",ink,1.5)
                oval(x,-29,2,3,ink)
            oval(x*1.4,-23,4,2,"f09575")
        if self.landed:
            shape(ink,(-8,-23),(8,-23),(6,-12,-6,-12,-8,-23))
        else:
            oval(0,-20,5,6,ink)
            oval(0,-17,3,2,"ef8980")
        shape("9cdbdd",(-27,-42),(-34,-56,-14,-68,2,-63),(17,-65,34,-55,27,-42),k=ink,t=2)
        box(-28,-48,56,10,"e1f5ef",5,ink,2)
        for x in (-13,0,13): line("5ea4b0",2,(x,-57),(x*.8,-51))
        p.end()


def symbol(name, color="#a8c8dc"):
    """绘制本地线性图标，避免依赖系统图标字体或外部资源。"""
    shapes = {
        "pulse": [[(1,12),(6,12),(9,4),(13,21),(16,9),(18,12),(23,12)]],
        "bed": [[(2,5),(2,20)],[(2,15),(22,15),(22,20)],[(4,12),(4,9),(8,9),(8,12),(4,12)],
                [(11,12),(11,8),(19,8),(22,11),(22,12),(11,12)]],
        "screen": [[(2,4),(22,4),(22,18),(2,18),(2,4)],[(8,21),(16,21)],[(12,18),(12,21)],
                   [(5,11),(8,11),(10,8),(13,14),(15,11),(19,11)]],
        "history": [[(2,4),(2,10),(8,10)],[(12,7),(12,12),(16,14)]],
        "arm": [[(3,21),(17,21)],[(6,20),(9,11),(15,6),(20,11)],
                [(12,20),(12,13),(16,9)],[(17,13),(17,17)],[(22,13),(22,17)],[(17,13),(22,13)]],
        "link": [[(3,5),(3,17),(19,17),(19,5)],[(3,10),(19,10)],[(11,17),(11,21)]],
        "mute": [[(3,9),(7,9),(12,5),(12,19),(7,15),(3,15),(3,9)],[(16,10),(21,15)],[(21,10),(16,15)]],
        "cancel": [[(6,6),(18,6),(18,18),(6,18),(6,6)]],
        "stop": [[(8,2),(16,2),(22,8),(22,16),(16,22),(8,22),(2,16),(2,8),(8,2)],
                 [(12,7),(12,13)],[(12,16),(12,16.5)]],
        "log": [[(4,5),(20,5)],[(4,12),(14,12)],[(4,19),(17,19)]],
    }
    pix = G.QPixmap(72,72)
    pix.fill(Qt.GlobalColor.transparent)
    p = G.QPainter(pix)
    p.scale(3,3)
    p.setRenderHint(G.QPainter.RenderHint.Antialiasing)
    p.setPen(G.QPen(G.QColor(color), 1.8, Qt.PenStyle.SolidLine,
                    Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
    for line in shapes[name]:
        p.drawPolyline(G.QPolygonF([C.QPointF(x,y) for x,y in line]))
    if name == "arm":
        p.setBrush(G.QColor("#173042"))
        for x,y in [(10,12),(15,6)]:
            p.drawEllipse(C.QPointF(x,y),2.6,2.6)
    if name == "history":
        p.drawArc(C.QRectF(3,3,18,18), 203*16,305*16)
    p.end()
    return G.QIcon(pix)


def glyph(name, size=20, color="#82c9e3"):
    item = W.QLabel()
    item.setPixmap(symbol(name, color).pixmap(size*2, size*2))
    item.setScaledContents(True)
    item.setFixedSize(size, size)
    return item


class ArmDrawing(W.QWidget):
    """本地关节姿态示意图。实线为样例反馈，虚线为编辑中的目标。"""
    def __init__(self):
        super().__init__()
        self.setMinimumSize(360, 230)
        self.actual = self.target = (0,0,0)
        self.closed = self.locked = False

    def paintEvent(self, event):
        p = G.QPainter(self)
        p.fillRect(self.rect(), G.QColor("#07131f"))
        p.setRenderHint(G.QPainter.RenderHint.Antialiasing)
        p.translate(self.width()/2,self.height()/2)
        scale = min(self.width()/520,self.height()/370)
        p.scale(scale,scale)
        if not self.isEnabled():
            write(p,-65,0,"机械臂已断开",18,SUB)
            return
        for j in range(-10,11):
            p.setPen(G.QPen(G.QColor("#142838"), .8))
            p.drawLine(-400,j*22,400,j*22)
            p.drawLine(j*22,-240,j*22,240)
        p.setPen(G.QPen(G.QColor("#285065"),1,Qt.PenStyle.DashLine))
        for radius in (58,118,178):
            p.drawEllipse(C.QPointF(),radius,radius)
        p.setPen(G.QPen(G.QColor("#366178"),1))
        p.drawLine(-250,0,250,0)
        p.drawLine(0,-182,0,182)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(G.QColor("#3d5e74"))
        p.drawRoundedRect(C.QRectF(-42, -18,84,36),6,6)
        for preview, angles in [(True,self.target),(False,self.actual)]:
            if preview and tuple(self.actual)==tuple(self.target):
                continue
            p.save()
            accent = "#ff7379" if self.locked else "#61dfed"
            points = []
            for i, (deg,length) in enumerate(zip(angles,(78,64,26))):
                p.rotate(deg+(-45,70,9)[i])
                points.append(p.worldTransform().map(C.QPointF()))
                if preview:
                    p.setPen(G.QPen(G.QColor(GOLD),2,Qt.PenStyle.DashLine))
                    p.drawLine(0,0,length,0)
                else:
                    for thickness,tint in [(26,"#061420"),(22,"#7596ab"),(15,"#c7e3ec"),(4,"#496779")]:
                        p.setPen(G.QPen(G.QColor(tint),thickness,Qt.PenStyle.SolidLine,Qt.PenCapStyle.RoundCap))
                        p.drawLine(0,0,length,0)
                    p.setPen(G.QPen(G.QColor("#abc9dc"),3))
                    p.setBrush(G.QColor("#223c52"))
                    p.drawEllipse(C.QPointF(),16,16)
                    p.setPen(G.QPen(G.QColor(accent),2))
                    p.drawEllipse(C.QPointF(),8,8)
                p.translate(length,0)
            if not preview:
                p.setPen(G.QPen(G.QColor(accent),4))
                for side in (-1,1):
                    a = side*(5 if self.closed else 15)
                    p.drawPolyline(G.QPolygonF([C.QPointF(0,side*6),C.QPointF(10,a),C.QPointF(23,a)]))
            p.restore()
        p.resetTransform()
        for i,point in enumerate(points):
            write(p,point.x()-11,point.y()+18*scale+17,"J"+str(i+1),14,INK,NUM,True)


class AngleInput(W.QSpinBox):
    rejected = C.pyqtSignal()

    def validate(self, text, position):
        result = super().validate(text, position)
        raw = text.strip().rstrip("°")
        if result[0] == G.QValidator.State.Invalid and raw.lstrip("-+").isdigit():
            self.rejected.emit()
        return result


class MainWindow(W.QMainWindow):
    """所有按钮只切换本地样例。时钟、读数和历史记录均为固定示例。"""

    def __init__(self):
        super().__init__()
        self.setWindowTitle("ICU-404    /    重症监护工作站    ·    教学仿真")
        self.setWindowIcon(symbol("pulse", CYAN))
        self.setStyleSheet(STYLE)
        space = W.QApplication.primaryScreen().availableGeometry()
        self.resize(min(1440,space.width()-40),min(900,space.height()-75))
        self.connected = [True, True]
        self.locked = False
        self.current = [15, -20, 35]
        self.closed = False
        self.samples = [
            ("14:26:08", "监护", "生命体征在示例范围内"),
            ("14:26:03", "控制", "机械臂处于待机状态"),
            ("14:26:01", "采集", "心电采样率设为 10 Hz"),
            ("14:26:00", "系统", "双路仿真样例已载入"),
        ]
        self._init_ui()
        self.refresh()

    def _init_ui(self):
        base, root = box(True, "base", 0, 0)
        self.setCentralWidget(base)
        root.addWidget(self.header())
        # 小屏由滚动区承接，底部通信状态和急停键固定可见。
        self.pages = W.QStackedWidget()
        for page in (self.monitor(), self.robot(), self.stage()):
            scroll = W.QScrollArea()
            scroll.setWidgetResizable(True)
            scroll.setFrameShape(W.QFrame.Shape.NoFrame)
            scroll.setWidget(page)
            self.pages.addWidget(scroll)
        root.addWidget(self.pages, 1)
        root.addWidget(self.connections())
        self.setMinimumSize(960, 590)
        # 页面编号与堆叠顺序一致，0 为监护仪，1 为机械臂，2 为病房首页。
        self.ward.selected.connect(self.navigate)
        self.pages.currentChanged.connect(self.show_title)
        for key, index in (("Escape",2), ("Alt+1",0), ("Alt+2",1)):
            shortcut = G.QShortcut(G.QKeySequence(key), self)
            shortcut.activated.connect(lambda i=index: self.navigate(i))
        self.navigate(2)

    def show_title(self, index):
        self.section.setText(["监护仪", "机械臂设置与检测", "06 床   /   重症监护室"][index])
        self.back.setVisible(index != 2)

    def navigate(self, index):
        self.pages.setCurrentIndex(index)
        self.show_title(index)

    def header(self):
        header, row = box(False, "bar", 0, 12)
        row.setContentsMargins(18, 9, 18, 9)
        row.addWidget(glyph("pulse", 34, "#55edcd"))
        row.addWidget(label("ICU-404", 21, "#f2fbff", True, NUM))
        self.back = btn("←   返回病房",lambda:self.navigate(2))
        self.back.setToolTip("返回演出主画面  Esc")
        row.addWidget(self.back)
        self.section = label("",16, INK, True)
        row.addWidget(self.section)
        row.addStretch()
        self.banner = label("")
        row.addWidget(self.banner)
        row.addSpacing(6)
        self.mode = label("教学仿真  /  静态样例", 13, "#afc6d7")
        row.addWidget(self.mode)
        self.clock = label("14:26:08", 21, INK, True, "Consolas")
        row.addWidget(self.clock)
        return header

    trace_class = Trace

    def monitor(self):
        page, stack = box(True,"base",12,10)
        top, row = box(False, gap=10)
        row.setContentsMargins(8, 0, 7, 0)
        row.addWidget(glyph("bed", 23))
        row.addWidget(label("06 床", 19, INK, True))
        row.addWidget(label("成人   /   多参数监护", 14, SUB))
        row.addStretch()
        row.addWidget(label("采样率", 13, SUB))
        self.rate = W.QSpinBox()
        self.rate.setRange(1, 50)
        self.rate.setValue(10)
        self.rate.setSuffix(" Hz")
        self.rate.setAccessibleName("采样率")
        self.rate.setFixedWidth(96)
        row.addWidget(self.rate)
        self.set_rate = btn("应用", self.apply_rate)
        row.addWidget(self.set_rate)
        row.addSpacing(5)
        self.alarm = btn("超限预览", self.change_alarm)
        self.alarm.setCheckable(True)
        row.addWidget(self.alarm)
        self.mute = btn("静音", self.change_mute)
        self.mute.setIcon(symbol("mute"))
        self.mute.setCheckable(True)
        row.addWidget(self.mute)
        stack.addWidget(top)
        panel, vital = box(True, "monitor", 8, 3)
        self.channels = []
        for i, weight in enumerate([12,11,9]):
            if i:
                vital.addWidget(rule())
            # 静态版创建示意曲线。正式窗口继承此布局并把 trace_class 替换成 LiveTrace。
            self.channels.append(self.trace_class(i))
            vital.addWidget(self.channels[-1], weight)
        stack.addWidget(panel,1)
        info, line = box(False, "panel", 9, 12)
        line.addWidget(glyph("log"))
        line.addWidget(label("最新事件", 14, INK, True))
        self.latest = label("", 14, SUB)
        self.latest.setMinimumWidth(120)
        self.latest.setSizePolicy(W.QSizePolicy.Policy.Ignored,W.QSizePolicy.Policy.Preferred)
        line.addWidget(self.latest,1)
        self.raw = btn("原始报文", self.show_raw)
        self.history = btn("历史查询", self.show_history)
        self.history.setIcon(symbol("history"))
        line.addWidget(self.raw)
        line.addWidget(self.history)
        stack.addWidget(info)
        return page

    def robot(self):
        page, line = box(False,"base",12,12)
        left, diagram = box(True,"panel",16,12)
        title, row = box()
        row.addWidget(glyph("arm",24))
        row.addWidget(label("机械臂姿态检测",17,INK,True))
        row.addStretch()
        self.state = label("待机")
        row.addWidget(self.state)
        diagram.addWidget(title)
        self.arm = ArmDrawing()
        diagram.addWidget(self.arm,1)
        legend, row = box()
        row.addWidget(label("━   反馈姿态",13,CYAN))
        row.addSpacing(8)
        row.addWidget(label("┄   目标预览",13,GOLD))
        row.addStretch()
        row.addWidget(label("三轴投影示意",13,SUB))
        diagram.addWidget(legend)
        line.addWidget(left, 6)
        right, layout = box(True, "panel", 20, 12)
        right.setMinimumWidth(400)
        layout.addWidget(label("关节设置",17,INK,True))
        layout.addWidget(rule())
        grid = W.QGridLayout()
        grid.setVerticalSpacing(8)
        grid.setHorizontalSpacing(10)
        grid.setColumnStretch(2, 1)
        for j, name in enumerate(["关节", "反馈", "角度调节", "目标"]):
            grid.addWidget(label(name, 13, SUB), 0,j, Qt.AlignmentFlag.AlignCenter)
        self.targets, self.actual = [], []
        for i, limit in enumerate([180, 90, 135]):
            axis = f"J{i+1}"
            grid.addWidget(label(axis, 15, INK, True, NUM), i+1,0, Qt.AlignmentFlag.AlignCenter)
            self.actual.append(label("", 16, "#91ddfb", True, "Consolas"))
            self.actual[i].setMinimumWidth(72)
            grid.addWidget(self.actual[i], i+1,1, Qt.AlignmentFlag.AlignCenter)
            slider = W.QSlider(Qt.Orientation.Horizontal)
            angle = AngleInput()
            angle.rejected.connect(lambda i=i, limit=limit: self.invalid_angle(i, limit))
            angle.setSuffix("°")
            angle.setFixedWidth(83)
            for control in (slider,angle):
                control.setAccessibleName(axis+" 目标角度")
                control.setRange(-limit,limit)
                control.setValue(self.current[i])
                control.setToolTip(f"{axis} 允许范围  −{limit}° 至 +{limit}°")
            slider.valueChanged.connect(angle.setValue)
            angle.valueChanged.connect(slider.setValue)
            grid.addWidget(slider, i+1,2)
            grid.addWidget(angle, i+1,3)
            self.targets.append((slider,angle))
            angle.valueChanged.connect(self.preview_pose)
        layout.addLayout(grid)
        hand, row = box()
        self.grip = W.QComboBox()
        self.grip.addItems(["夹爪张开", "夹爪闭合"])
        self.grip.setAccessibleName("夹爪目标")
        row.addWidget(self.grip, 1)
        self.apply = btn("应用目标", self.apply_pose)
        self.apply.setObjectName("primary")
        row.addWidget(self.apply, 1)
        layout.addWidget(hand)
        layout.addStretch(1)
        layout.addWidget(rule())
        info, row = box()
        row.addWidget(label("姿态与触觉反馈",15,INK,True))
        row.addStretch()
        self.grip_feedback = label("", 13, SUB)
        row.addWidget(self.grip_feedback)
        layout.addWidget(info)
        pose, row = box()
        self.imu = []
        for title, value in [("俯仰角", "+1.2°"), ("横滚角", "−0.8°")]:
            cell, axis = box(False, "tile", 9)
            axis.addWidget(label(title, 13, SUB))
            axis.addStretch()
            self.imu.append(label(value, 18, INK, True, 'Consolas'))
            axis.addWidget(self.imu[-1])
            row.addWidget(cell,1)
        layout.addWidget(pose)
        self.bars = []
        for i in range(3):
            force, row = box(False, gap=10)
            row.addWidget(label(f"F{i+1}",14,SUB,True,NUM))
            bar = W.QProgressBar()
            bar.setTextVisible(False)
            bar.setFixedHeight(7)
            val = label("", 14, INK, False, "Consolas")
            val.setMinimumWidth(62)
            row.addWidget(bar,1)
            row.addWidget(val)
            self.bars.append((bar,val))
            layout.addWidget(force)
        layout.addStretch(1)
        layout.addWidget(rule())
        self.robot_note = label("调整目标后点击应用，仅更改本地样例。",13,SUB)
        self.robot_note.setWordWrap(True)
        self.robot_note.setMinimumHeight(30)
        layout.addWidget(self.robot_note)
        line.addWidget(right, 4)
        return page

    def stage(self):
        page, layout = box(True,"base",12,10)
        top, row = box(False, gap=10)
        row.setContentsMargins(8, 0, 7, 0)
        row.addWidget(glyph("bed"))
        self.instruction = label("点击监护仪放大读数，点击机械臂进入设置",14,INK)
        row.addWidget(self.instruction)
        row.addStretch()
        self.arm_state = label("", 13, SUB)
        row.addWidget(self.arm_state)
        self.enable = btn("启用联动",self.toggle_arm)
        self.enable.setCheckable(True)
        self.cancel = btn("取消演出",self.cancel_arm)
        row.addWidget(self.enable)
        row.addWidget(self.cancel)
        layout.addWidget(top)
        self.stage_tools = row
        self.story = W.QStackedWidget()
        self.ward = WardIllustration()
        self.outdoor = self.create_outdoor()
        self.story.addWidget(self.ward)
        self.story.addWidget(self.outdoor)
        self.story.setMinimumHeight(210)
        layout.addWidget(self.story,1)
        timeline, buttons = box(False, gap=6)
        self.shots = W.QButtonGroup(self)
        for i, name in enumerate(["00 s   病房","03 s   提起","07 s   出窗","09 s   外景","15 s   落垫"]):
            key = btn(name)
            key.setCheckable(True)
            key.setChecked(i==0)
            self.shots.addButton(key,i)
            buttons.addWidget(key,1)
        self.shots.idClicked.connect(self.set_shot)
        self.timeline = timeline
        layout.addWidget(timeline)
        stats, row = box(False, "panel", 13, 12)
        self.caption = label("接收生命体征，机械臂待机。",15)
        self.caption.setWordWrap(True)
        row.addWidget(self.caption, 1)
        row.addWidget(label("60 s 内异常", 13, SUB))
        self.episodes = label("0 / 3",16,INK,True,NUM)
        row.addWidget(self.episodes)
        row.addSpacing(9)
        row.addWidget(label("持续",13,SUB))
        self.duration = label("0.0 / 3.0 s",16,INK,True,NUM)
        row.addWidget(self.duration)
        layout.addWidget(stats)
        return page

    def create_outdoor(self):
        return ExteriorIllustration()

    def set_shot(self,i):
        self.story.setCurrentIndex(int(i >= 3))
        self.ward.shot = i
        self.ward.update()
        self.outdoor.landed = i == 4
        self.outdoor.update()
        self.shots.button(i).setChecked(True)
        self.caption.setText(["待机画面  ·  病房全景","机械臂展开  ·  正在评估住院必要性…",
                              "出院手续办理成功！","您对本次医疗服务满意吗？","已抵达自动出院接收处。"][i])

    def connections(self):
        bottom, row = box(False, "bar", 0, 12)
        row.setContentsMargins(16, 10, 16, 10)
        self.links = []
        for i, name in enumerate(["A  监护", "B  机械臂"]):
            status = label(name, 14, INK, True)
            row.addWidget(status)
            row.addWidget(label("127.0.0.1:"+str(9001+i), 14, SUB, False, "Consolas"))
            switch = btn("断开", lambda _, i=i:self.toggle_link(i))
            switch.setAccessibleName(name+"样例连接切换")
            row.addWidget(switch)
            self.links.append((name, status, switch))
            row.addStretch()
        self.stop = btn(" 紧急停止   E-STOP",self.estop)
        self.stop.setObjectName("stop")
        self.stop.setIcon(symbol("stop", "#ffffff"))
        self.stop.setIconSize(C.QSize(22,22))
        self.stop.setMinimumWidth(193)
        self.reset = btn("复位",self.reset_robot)
        self.reset.setMinimumSize(86,42)
        row.addWidget(self.stop)
        row.addWidget(self.reset)
        return bottom

    def record(self, topic, message):
        self.samples.insert(0, ("14:26:08", topic, message))
        del self.samples[100:]
        self.refresh()

    def apply_rate(self):
        self.record("监护", f"采样率样例改为 {self.rate.value()} Hz")

    def change_mute(self, quiet):
        self.mute.setText("已静音" if quiet else "静音")
        self.record("监护", "已选择静音样例" if quiet else "恢复提示样例")

    def change_alarm(self, alarm):
        self.alarm.setText("恢复正常" if alarm else "超限预览")
        self.record("监护", "心率偏高，血氧偏低" if alarm else "已恢复正常样例")

    def invalid_angle(self, index, limit):
        self.robot_note.setText(f"J{index+1} 越界，范围为 ±{limit}°，请重新输入。")

    def apply_pose(self):
        if self.locked or not self.connected[1]:
            return
        self.enable.setChecked(False)
        self.set_shot(0)
        self.current = [angle.value() for _,angle in self.targets]
        self.closed = bool(self.grip.currentIndex())
        self.record("控制", "已应用三轴与夹爪样例")

    def preview_pose(self):
        self.arm.target = tuple(angle.value() for _,angle in self.targets)
        self.arm.update()

    def estop(self):
        self.locked = True
        self.enable.setChecked(False)
        self.set_shot(0)
        for value, (_,angle) in zip(self.current,self.targets):
            angle.setValue(value)
        self.grip.setCurrentIndex(int(self.closed))
        self.record("急停", "本地急停已锁定，联动关闭")

    def reset_robot(self):
        if not self.connected[1]:
            return
        self.locked = self.closed = False
        self.current = [0,0,0]
        self.grip.setCurrentIndex(0)
        for _,angle in self.targets:
            angle.setValue(0)
        self.record("控制","复位样例已归零，夹爪张开")

    def toggle_arm(self, enabled):
        self.record("演出","已启用联动预览" if enabled else "已关闭联动预览")

    def cancel_arm(self):
        self.enable.setChecked(False)
        self.set_shot(0)
        self.record("演出","已返回待机画面")

    def toggle_link(self, index):
        self.connected[index] = not self.connected[index]
        if not self.connected[index]:
            self.enable.setChecked(False)
            self.set_shot(0)
            if index == 0:
                self.alarm.setChecked(False)
                self.alarm.setText("超限预览")
        self.record("系统", ["监护仪","机械臂"][index]+("已连接样例" if self.connected[index] else "已断开样例"))

    def refresh(self):
        a, b = self.connected
        alert = self.alarm.isChecked()
        for trace in self.channels:
            trace.alarm = alert
            trace.online = a
            trace.update()
        for control in (self.set_rate,self.rate,self.alarm):
            control.setEnabled(a)
        for i,(name,status,switch) in enumerate(self.links):
            switch.setText("断开" if self.connected[i] else "连接")
            status.setText("●  "+name)
            status.setStyleSheet(f"color:{'#72dfbd' if self.connected[i] else SUB};font-weight:bold")
        messages = []
        if self.locked:
            messages.append("急停锁定")
        if not a:
            messages.append("监护断开")
        if alert:
            messages.append("↑ HR   ↓ SpO₂")
        if not b:
            messages.append("B 断开")
        danger = self.locked or alert
        self.banner.setText("   ".join(messages) or "●  无报警")
        self.banner.setStyleSheet("font-weight:bold;font-size:14px;color:"+(
            "#ff8790" if danger else GOLD if messages else "#69e6b1"))
        active = b and not self.locked
        self.apply.setEnabled(active)
        self.grip.setEnabled(active)
        self.state.setText("●  急停锁定" if self.locked else "●  待机" if b else "●  已断开")
        self.state.setStyleSheet("color:"+("#ff8391" if self.locked else GREEN if b else SUB))
        for i,(slider,angle) in enumerate(self.targets):
            self.actual[i].setText(f"{self.current[i]}°" if b else "—")
            angle.setEnabled(active)
            slider.setEnabled(active)
        self.arm.actual = tuple(self.current)
        self.arm.locked = self.locked
        self.arm.closed = self.closed
        self.arm.setEnabled(b)
        self.preview_pose()
        self.grip_feedback.setText(("夹爪闭合" if self.closed else "夹爪张开") if b else "反馈中断")
        for key,v in zip(self.imu,["+1.2°","−0.8°"]):
            key.setText(v if b else "—")
        for i,(bar,val) in enumerate(self.bars):
            reading = ([4.18,4.25,4.11] if self.closed else [.16,.21,.14])[i]
            bar.setRange(0,500 if self.closed else 50)
            bar.setValue(round(100*reading) if b else 0)
            bar.setToolTip("量程 0–5 N" if self.closed else "量程 0–0.5 N")
            val.setText(f"{reading:.2f} N" if b else "—")
        self.stop.setEnabled(not self.locked)
        self.stop.setText(" 急停已锁定" if self.locked else " 紧急停止   E-STOP")
        self.reset.setEnabled(self.locked and b)
        self.enable.setEnabled(a and active and (not alert or self.enable.isChecked()))
        self.enable.setText("关闭联动" if self.enable.isChecked() else "启用联动")
        self.arm_state.setText("已启用" if self.enable.isChecked() else
                               "请检查双路连接与急停" if not (active and a) else
                               "超限中，暂不可启用" if alert else "联动未启用")
        for i in range(1,5):
            self.shots.button(i).setEnabled(a and active)
        self.episodes.setText("1 / 3" if alert else "0 / 3")
        self.duration.setText("2.4 / 3.0 s" if alert else "0.0 / 3.0 s")
        self.latest.setText("   ·   ".join(self.samples[0]))
        self.ward.vitals = ((126,91,38.1) if alert else (78,98,36.7)) if a else None
        self.ward.update()

    def show_history(self):
        dialog = W.QDialog(self)
        dialog.setWindowTitle("历史查询  ·  本次原型操作样例")
        dialog.resize(650,360)
        layout = W.QVBoxLayout(dialog)
        layout.addWidget(label("本次预览记录    /    样例时间 14:26:08", 14, SUB))
        table = W.QTableWidget(len(self.samples),3)
        table.setHorizontalHeaderLabels(["时间","来源","事件摘要"])
        table.horizontalHeader().setStretchLastSection(True)
        table.verticalHeader().hide()
        table.setShowGrid(False)
        table.setEditTriggers(W.QAbstractItemView.EditTrigger.NoEditTriggers)
        for i,values in enumerate(self.samples):
            for j,value in enumerate(values):
                table.setItem(i,j,W.QTableWidgetItem(value))
        layout.addWidget(table)
        layout.addWidget(btn("关闭",dialog.close))
        dialog.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        dialog.show()

    def show_raw(self):
        import json
        alert = self.alarm.isChecked()
        a = dict(type="medical",seq=135,ts=1798266368.0,ecg=.017,
                 hr=126 if alert else 78,spo2=91 if alert else 98,temp=38.1 if alert else 36.7)
        b = dict(type="robot",seq=128,ts=1798266368.0,estop=self.locked,
                 j1=self.current[0],j2=self.current[1],j3=self.current[2],
                 gripper=int(self.closed),imu_pitch=1.2,imu_roll=-.8,
                 force_sensors=[4.18,4.25,4.11] if self.closed else [.16,.21,.14])
        dialog = W.QDialog(self)
        dialog.setWindowTitle("原始报文  ·  本地生成的示例帧")
        dialog.resize(740,310)
        layout = W.QVBoxLayout(dialog)
        for i,packet in enumerate((a,b)):
            layout.addWidget(label(["A  生理监测","B  机械臂"][i],15,CYAN,True))
            out = W.QPlainTextEdit()
            out.setReadOnly(True)
            packet["checksum"] = sum(json.dumps(packet,sort_keys=True).encode("utf-8"))%256
            out.setPlainText(json.dumps(packet) if self.connected[i] else "已断开，无报文")
            layout.addWidget(out)
        layout.addWidget(btn("关闭",dialog.close))
        dialog.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        dialog.show()


if __name__ == "__main__":
    app = W.QApplication(sys.argv)
    app.setStyle("Fusion")
    window = MainWindow()
    window.show()
    sys.exit(app.exec())
