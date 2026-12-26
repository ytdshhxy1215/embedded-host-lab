"""Time-driven cartoon hospital exterior. Time is supplied by the scene controller."""
from math import cos, exp, floor, pi, sin
from PyQt6 import QtCore as C, QtGui as G, QtWidgets as W


def _smooth(x):
    x = min(1., max(0., x))
    return x*x*(3-2*x)


class _Art:
    def __init__(self, painter):
        self.p = painter
        painter.setRenderHint(G.QPainter.RenderHint.Antialiasing)
        self.colors = {}

    def col(self, c):
        if not isinstance(c, str):
            return c
        if c not in self.colors:
            self.colors[c] = G.QColor('#'+c)
        return self.colors[c]

    def grad(self, y, h, *cs):
        g = G.QLinearGradient(0, y, 0, y+h)
        for i, c in enumerate(cs):
            g.setColorAt(i/(len(cs)-1), self.col(c))
        return g

    def style(self, c, edge=None, width=1):
        self.p.setBrush(G.QBrush(self.col(c)) if c else C.Qt.BrushStyle.NoBrush)
        self.p.setPen(G.QPen(self.col(edge), width, C.Qt.PenStyle.SolidLine,
                            C.Qt.PenCapStyle.RoundCap, C.Qt.PenJoinStyle.RoundJoin)
                      if edge else C.Qt.PenStyle.NoPen)

    def box(self, x, y, w, h, c, r=0, edge=None, width=1):
        self.style(c, edge, width)
        self.p.drawRoundedRect(C.QRectF(x, y, w, h), r, r)

    def oval(self, x, y, w, h, c, edge=None, width=1):
        self.style(c, edge, width)
        self.p.drawEllipse(C.QPointF(x, y), w, h)

    def path(self, c, *points, edge=None, width=1):
        self.style(c, edge, width)
        q = G.QPainterPath(C.QPointF(*points[0]))
        for v in points[1:]:
            if len(v) == 2:
                q.lineTo(*v)
            else:
                q.cubicTo(*v)
        self.p.drawPath(q)

    def line(self, c, width, *points):
        self.path(None, *points, edge=c, width=width)


class FallView(W.QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self._time = 0.
        self._tiles = {}
        self.setAttribute(C.Qt.WidgetAttribute.WA_OpaquePaintEvent)

    def set_time(self, seconds: float):
        # 外景只接收从切镜起算的九秒时间。update 请求重绘，具体图形由 paintEvent 生成。
        self._time = max(0., min(9., seconds))
        self.update()

    def _tile(self, layer, variant):
        # 按景深和外观缓存楼层图块。同样的窗户可以重复平移，避免每帧重画全部细节。
        key = (layer, variant)
        if key in self._tiles:
            return self._tiles[key]
        w, h = [(260, 66), (206, 110), (320, 180)][layer]
        image = G.QPixmap(w*2, h*2)
        image.setDevicePixelRatio(2)
        image.fill(C.Qt.GlobalColor.transparent)
        p = G.QPainter(image)
        a = _Art(p)
        if layer < 2:
            a.box(0,0,w,h,('416880','254660')[layer])
            a.box(0,0,w,6,'182e492f')
            for i in range(8 if not layer else 5):
                x = i*(32 if not layer else 41)+4
                y = 9 if not layer else 13
                a.box(x,y,24 if not layer else 32,h-2*y,'234259' if not layer else '152f48')
                lit = (variant*3+i*7)%5 < 2
                a.box(x+2,y+2,19 if not layer else 27,h-2*y-7,
                      a.grad(y,h,'91c7cd','427a92') if lit else '345771')
                a.box(x,y+h*.23,29 if layer else 23,3,'29516a')
                if layer:
                    a.box(x+9,y,2,h-2*y,'244860')
                    a.box(x+2,y+4,26,4,'9ee7e6' if lit else '437287')
            a.box(0,h-5,w,4,'5d879d')
            a.box(w-8,0,8,h,'162f43')
        else:
            a.box(0,0,w,h,a.grad(0,h,'36526c','799db1','51738c'))
            a.box(298,0,22,h,'1f394f')
            a.box(302,0,3,h,'8cb7c9')
            a.box(282,0,7,h,'2b4b65')
            for i in range(3):
                x = 7+92*i
                a.box(x,23,87,126,'203e55',3)
                a.box(x+4,28,78,113,'10283f')
                lit = (variant+i)%3 != 0
                a.box(x+9,32,70,104,a.grad(32,105,'88c2cd','407c98','285170') if lit
                      else a.grad(32,105,'315a79','18364d'))
                if lit:
                    a.box(x+12,37,61,5,'cef7ef',2)
                    a.box(x+9,42,70,24,a.grad(42,24,'44b7fffc','00b7fffc'))
                a.path('1affffff',(x+49,32),(x+78,32),(x+35,136),(x+10,136))
                a.box(x+9,90,70,6,'203e58')
                a.box(x+39,32,5,104,'29475e')
                a.box(x+9,97,70,2,'6797af')
                a.box(x-2,144,91,6,'afd2dd',2)
            a.box(0,158,w,22,'153048')
            a.box(0,158,w,5,'98bccd')
            a.box(0,167,281,3,'60a8bb')
            a.box(0,0,w,7,'2b465b')
            a.box(294,13,15,133,'203b53',5)
            a.box(298,17,6,123,'8ae3e9',3)
        p.end()
        self._tiles[key] = image
        return image

    def _city(self, a, span, remaining):
        p = a.p
        a.box(-span,0,2*span,400,a.grad(0,400,'112b45','54859b','9acacb'))
        # 不同景深的墙面使用各自的地面基线。
        for layer, (size, ratio, base, gap) in enumerate(((66,.14,247,-128),(110,.42,270,93),(180,1.,304,182))):
            for sign in (-1,1):
                if layer == 0 and sign == 1:
                    continue
                p.save()
                p.scale(-sign,1)
                # 剩余距离递减时楼层向上移动，近楼移动快、远楼移动慢，形成视差。
                y = base+remaining*ratio
                first = max(0, floor((y-400)/size))
                for i in range(first, int(y/size)+1):
                    top = y-(i+1)*size
                    tile = self._tile(layer,(i+sign)%3)
                    x = -gap-tile.width()/2
                    p.drawPixmap(C.QPointF(x,top),tile)
                    if layer == 2:
                        while x > -span:
                            x -= 320
                            p.drawPixmap(C.QPointF(x,top),tile)
                        p.save()
                        p.translate(-241,top+85)
                        p.scale(-sign,1)
                        a.box(-32,-36,64,72,'122e45',6,'7db1c7',2)
                        a.box(-13,-27,26,8,'ff7167',1)
                        a.box(-4,-35,8,24,'ff7167',1)
                        font=G.QFont('Arial')
                        font.setBold(True)
                        font.setPixelSize(29)
                        p.setFont(font)
                        p.setPen(a.col('e4fcfe'))
                        p.drawText(C.QRectF(-32,-8,64,40),C.Qt.AlignmentFlag.AlignCenter,f'{i+1:02}')
                        p.restore()
                p.restore()
            if layer == 0:
                a.box(-span,0,2*span,400,'484e8399')
        ground=304+remaining
        if ground < 485:
            a.path(a.grad(ground-58,170,'53798b','203c52'),(-span,ground),(-182,ground),
                   (-93,ground-34),(-93,ground-57),(93,ground-57),(93,ground-34),
                   (182,ground),(span,ground),(span,450),(-span,450))
            for i in range(-5,6):
                a.line('34586c',2,(i*44,ground),(i*109,ground+124))
            for x in (-337,-286,286,337):
                a.box(x,ground+17,25,6,'b2c7c9',2)

    def _pad(self,a,y,squash):
        p=a.p
        p.save()
        p.translate(0,y)
        a.oval(0,66,279,24,'82152838')
        p.translate(0,squash)
        p.scale(1+squash*.004,1-squash/76)
        a.box(-259,-9,518,82,a.grad(0,76,'ffb453','ed6b27','ae411e'),31,'76371f',3)
        for x in range(-224,239,32):
            a.box(x-9,19,18,49,'ff8732',8)
            a.box(x-7,30,14,29,'ffbf62',6)
        a.box(-259,-36,518,67,'ff9236',33,'ffdfa1',3)
        a.box(-242,-29,484,49,'ffcf75',25)
        for r,c in ((186,'ff8e35'),(135,'ffe3a2'),(83,'fa7a2d'),(40,'ffefbd')):
            a.oval(0,-3,r,r*.12,c)
        for x in (-215,215):
            a.box(x-9,-20,18,32,'fff3d4',8)
        a.oval(0,-2,87,13,'5c83431e')
        p.restore()
    def _person(self,a,t,relief):
        p=a.p
        ink='122d43'
        skin='ffcca0'
        panic=1-relief
        wave=sin(13*t)*panic
        # 按关节分段绘制衣袖与裤腿。
        for d in (-1,1):
            p.save()
            p.scale(d,1)
            # 左右肢体使用错开的相位。先算膝、肘，再定位脚和手，落垫后动作幅度逐渐减小。
            phase=t*12+d*1.45
            knee=(41+9*sin(phase)*panic,44+panic*(21*cos(phase)-8))
            foot=(knee[0]+34+7*sin(phase+1)*panic,
                  knee[1]+10+panic*(24*cos(phase+1)-7))
            elbow=(53+11*cos(phase)*panic,panic*(23*sin(phase)-13))
            hand=(elbow[0]+27+19*sin(phase)*panic,elbow[1]-28-20*cos(phase)*panic)
            for start,mid,end,w in (((13,33),knee,foot,25),((22,-4),elbow,hand,21)):
                for c,linew in ((ink,w+6),('74b8c6',w),('a8e3e0',w*.53),('6fc0cc',3)):
                    a.line(c,linew,start,mid,end)
                a.oval(*mid,6,6,'9edddd')
            p.save()
            p.translate(*foot)
            p.rotate(-17+panic*38*sin(phase))
            a.box(-11,-20,25,43,'346180',11,ink,3)
            a.box(-6,-16,15,32,'6592a7',7)
            for y in (-10,-4,2,8):
                a.line('b1d1d7',2,(-3,y),(6,y))
            p.restore()
            p.translate(*hand)
            p.rotate(23+panic*24*sin(phase*1.3))
            for c,w in ((ink,9),(skin,5)):
                for j in range(-1,3):
                    a.line(c,w,(j*4-1,-3),(j*7-1,-20+abs(j)*3))
                a.line(c,w,(-6,1),(-15,-6))
                a.oval(0,0,11 if c==ink else 9,13 if c==ink else 11,c)
            p.restore()
        hem=43+4*wave
        a.path('a9e3e2',(-21,-15),(-30,-1,-23,25,-36,hem),
               (-10,hem+5,18,hem-7,36,hem),(25,24,31,4,22,-15),(-21,-15),edge=ink,width=3)
        for x in (-19,-9,9,19):
            a.line('64b9c7',5,(x,-4),(x+wave*4,13,x,24,x*1.28,hem-4))
        a.line('3d8498',2,(-17,-6),(0,10),(16,-6))
        for y in (15,27,37): a.oval(0,y,2,2,ink)
        p.save()
        p.translate(0,-42)
        p.rotate(6*wave)
        for d in (-1,1):
            a.oval(d*39,4,10,13,'f1a97e',ink,3)
        a.box(-41,-38,82,81,skin,34,ink,3)
        a.path('293849',(-40,3),(-43,-31),(-16,-28),(-29,-13),(-30,-21),(-37,-14),(-40,3))
        for d in (-1,1):
            p.save()
            p.scale(d,1)
            a.oval(25,16,8,4,'f1967b')
            if relief<.58:
                a.oval(16,-2,12,15,'fffdf6',ink,2)
                a.oval(15+wave,2,4,6,ink)
                a.oval(14,0,1.6,2,'ffffff')
                a.line(ink,4,(6,-19),(12,-25),(24,-21))
            else:
                a.line(ink,4,(7,1),(12,-8,20,-8,25,1))
            p.restore()
        a.path('e69d78',(-3,6),(0,1),(4,7))
        h=22+3*wave-9*relief
        a.box(-13,14,26,h,'582b3b',h*.46,ink,2)
        a.oval(0,14+h*.74,8,3,'fa8b88')
        a.box(-8,15,16,4,'fff9e8',2)
        p.rotate(-6*wave)
        a.path('88ccd1',(-43,-26),(-55,-56,-26,-67+8*wave,5,-61+5*wave),
               (32,-64,51,-53,43,-26),(-43,-26),edge=ink,width=3)
        for x in (-25,-10,7,22):
            a.line('56a4b3',3,(x,-54+3*wave),(x+wave*6,-41))
        a.box(-46,-39,92,14,'e5f7ef',7,ink,3)
        p.restore()
        if panic>.45:
            for d in (-1,1):
                y=-63-8*sin(10*t+d)
                x=d*57
                a.path('7cddf3',(x,y+7),(x-15*d,y-14,x+11*d,y-11,x,y+7),
                       edge='d6ffff',width=1.5)

    def paintEvent(self,event):
        p=G.QPainter(self)
        p.setRenderHint(G.QPainter.RenderHint.SmoothPixmapTransform)
        a=_Art(p)
        scale=max(.001,self.height()/400)
        span=self.width()/(2*scale)
        p.translate(self.width()/2,0)
        p.scale(scale,scale)
        t=self._time
        # 第六秒切换曲线时，剩余距离和速度均连续。
        u=max(0.,min(1.,(t-6)/1.5))
        # 外景前六秒加速，接着用 1.5 秒减速到垫面。这里用绘图单位表现漫画运动。
        remaining=540+2520-120*t-50*t*t if t<6 else 540*(1-u)**2
        self._city(a,span,remaining)
        impact=t-7.5
        relief=_smooth((impact+.03)/.48)
        squash=0.
        bounce=0.
        if impact>=0:
            phase=min(1.,impact/1.5)*3*pi
            squash=22*max(0.,sin(phase*2))*exp(-2.1*impact)
            bounce=52*max(0.,-sin(phase*2))*exp(-1.7*impact)
        if remaining<174:
            self._pad(a,299+remaining,squash)
        rush=(1-_smooth(u))*(.36+.64*min(t/6,1))
        p.save()
        p.setOpacity(rush)
        for i in range(34):
            d=1 if i%2 else -1
            x=d*(119+(i*131)%313)
            y=((i*97-480*t-88*t*t)%555)-90
            length=18+(i*77)%93
            a.path('8cd8fcff',(x,y),(x+2,y+length),(x-1,y+length*.82))
        p.restore()
        p.save()
        person_scale=min(1.14,span/141)
        # 人物以画面中央为基准。触垫前后只叠加落垫偏移、压缩和反弹，楼房承担主要位移。
        p.translate(0,200+(95-56*person_scale)*_smooth(u)+squash-bounce)
        p.scale(person_scale,person_scale)
        p.rotate((9*sin(3*t)+3*sin(7*t))*(1-relief))
        self._person(a,t,relief)
        p.restore()
        p.end()
