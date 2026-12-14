#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Sand Martin 57 / 02. Original orthographic game artwork.
Python 3.10+, Pillow and resvg-py. No outside artwork or network at render time.
The positions are graphic coordinates on the 512-pixel tile.
"""
from __future__ import annotations
import io
import sys
from pathlib import Path
from dataclasses import dataclass
from contextlib import contextmanager
from functools import lru_cache
from html import escape
from xml.etree import ElementTree

ROOT = Path(__file__).resolve().parent
sys.dont_write_bytecode = True
sys.path.insert(0, str(ROOT / '.renderlib'))
from PIL import Image, ImageDraw, ImageFont, ImageChops
import resvg_py

Y = 194
LENGTH_LABEL = 750  # Fictional length tag for the mod catalogue
DRAW_SIZE = 1.00
BODY_DX = 51
NOSE_DX = 35
INK = '#000000'
EDGE = '#111316'
SLOT = '#101215'
LANCZOS = Image.Resampling.LANCZOS
RIM = 4.4
TUBE = 'url(#tube)'
TOP = 'url(#top)'
LOWER = 'url(#lower)'
BAND = 'url(#band)'

@dataclass(frozen=True)
class Finish:
    key: str
    cn: str
    en: str
    label: str
    stock: tuple[str, ...]
    metal: tuple[str, ...]
    lens: str
    panel: str

# Matte finishes. Values are kept close together even on the light-facing bevels.
COLORS = (
    Finish('01_Walnut','胡桃木','WALNUT','油浸胡桃木  /  蓝黑枪钢',
           ('#9d7453','#896045','#764e36','#633f2d','#4d3225','#62412d'),
           ('#737d88','#5c6773','#495461','#3b434d','#2b313a','#1c2026'),
           '#594b39','#79523a'),
    Finish('02_Olive','橄榄绿','OLIVE','橄榄绿合成托  /  哑光黑铁',
           ('#7d8064','#6b7056','#5a6047','#4b513c','#33382a','#414834'),
           ('#717578','#595f62','#454a50','#383c41','#282d30','#1d2023'),
           '#455047','#5d644a'),
    Finish('03_Graphite','工业灰','GRAPHITE','石墨灰合成托  /  深灰黑铁',
           ('#73787d','#62676d','#4b5057','#393e45','#262a2f','#34393e'),
           ('#787c82','#60666e','#4b5159','#353b43','#292e35','#191d23'),
           '#42494d','#51565e'),
)

def paint(fill, stroke, w, op):
    return (f'fill="{fill}"' +
            (f' stroke="{stroke}" stroke-width="{w}"' if stroke and w else '') +
            (f' opacity="{op}"' if op < 1 else ''))

class SVG:
    """Editable layers and a separate expanded black contour behind their union."""
    def __init__(self):
        self.defs, self.ink, self.art = [], [], []

    def grad(self, name, stops, horizontal=False):
        v = 'x2="100%" y2="0%"' if horizontal else 'x2="0%" y2="100%"'
        self.defs.append(f'<linearGradient id="{name}" {v}>' +
                         ''.join(f'<stop offset="{p}%" stop-color="{col}"/>' for p,col in stops) +
                         '</linearGradient>')

    def clip(self, name, path):
        self.defs.append(f'<clipPath id="{name}"><path d="{path}"/></clipPath>')

    def group(self, name='', *, clip='', shift='', op=1):
        self.art.append('<g' + (f' id="{name}"' if name else '') +
                        (f' clip-path="url(#{clip})"' if clip else '') +
                        (f' transform="{shift}"' if shift else '') +
                        (f' opacity="{op}"' if op!=1 else '') + '>')

    def end(self):
        self.art.append('</g>')

    def path(self, p, fill, stroke=None, w=0, op=1):
        self.art.append(f'<path d="{p}" {paint(fill,stroke,w,op)}/>')

    def line(self, p, color, w=1, op=1):
        self.path(p,'none',color,w,op)

    def rect(self, x,y,w,h,r,fill,stroke=None,sw=0,op=1):
        self.art.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{r}" {paint(fill,stroke,sw,op)}/>')

    def dot(self,x,y,r,fill,stroke=None,w=0,op=1):
        self.art.append(f'<circle cx="{x}" cy="{y}" r="{r}" {paint(fill,stroke,w,op)}/>')

    def hull(self, p, fill, w=1.25):
        # Only the true silhouette receives a broad outline. Shared joins stay thin.
        self.ink.append(f'<path d="{p}"/>')
        self.path(p,fill,EDGE,w)

    @contextmanager
    def place(self, transform):
        """Apply the same composition transform to the artwork and its underlay."""
        self.ink.append(f'<g transform="{transform}">')
        self.group(shift=transform)
        yield
        self.end()
        self.ink.append('</g>')

    def out(self, title, box=(0,0,512,512)):
        x,y,w,h=box
        return '\n'.join([f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="{x} {y} {w} {h}">',
                          f'<title>{escape(title)}</title>', '<defs>', *self.defs, '</defs>',
                          f'<g transform="translate(0 {Y})">',
                          f'<g id="outer-ink" fill="{INK}" stroke="{INK}" stroke-width="{RIM*2}" stroke-linejoin="round">',
                          *self.ink,'</g>','<g stroke-linecap="butt" stroke-linejoin="round">',
                          *self.art,'</g></g>','</svg>',''])

def colors(d,c):
    a,b,m,s,k,g=c.stock
    edge,top,mid,low,rim,black=c.metal
    d.grad('stock',[(0,a),(13,b),(52,m),(87,s),(100,k)])
    d.grad('woodface',[(0,b),(65,m),(100,s)])
    d.grad('fore',[(0,b),(33,m),(100,s)])
    d.grad('top',[(0,top),(27,mid),(66,mid),(100,low)])
    d.grad('lower',[(0,mid),(52,low),(100,rim)])
    d.grad('band',[(0,top),(36,mid),(56,low),(100,rim)])
    d.grad('tube',[(0,low),(12,top),(34,top),(57,mid),(83,low),(100,rim)])
    d.grad('ebonite',[(0,'#36383a'),(59,'#292b2e'),(100,'#242629')])
    d.grad('smoke',[(0,'#242526'),(30,c.lens),(90,'#30302e'),(100,'#191b1e')])
    d.grad('brass',[(0,'#c09f68'),(32,'#b59862'),(78,'#93703e'),(100,'#71562e')])

def woodgrain(d,c):
    a,b,m,s,k,g=c.stock
    d.group('walnut-figure')
    # Long diffuse runs of colour, following the stock rather than its outline.
    for p,col,alpha in [
        ('M23 46 L97 37 Q109 36 124 42 Q109 39 100 40 L23 50Z',a,.17),
        ('M25 52 Q68 46 89 48 Q100 48 120 45 C96 52 78 47 25 55Z',k,.13),
        ('M23 57 C65 53 104 57 127 49 Q110 56 89 56 Q58 57 23 61Z',s,.2),
        ('M26 70 C61 62 83 62 101 60 C70 65 41 68 26 73Z',a,.08),
        ('M25 84 Q70 71 94 68 Q125 64 162 52 L159 56 Q114 68 93 70 Q71 71 25 87Z',k,.16),
        ('M28 89 C53 81 92 78 121 65 Q98 78 28 91Z',a,.09),
        ('M30 99 Q51 89 96 80 L27 102Z',k,.15),
        ('M104 45 L170 49 Q135 49 101 43Z',a,.13),
        ('M62 61 C109 61 126 52 150 55 Q131 52 112 59 Q92 63 62 64Z',s,.14),
    ]:
        d.path(p,col,op=alpha)
    d.end()

def stock(d,c):
    a,b,m,s,k,g=c.stock
    edge,top,mid,low,rim,black=c.metal
    d.group('buttstock')
    # A long shallow comb and a single uninterrupted run through the wrist.
    profile=('M26.7 42.4 L41 40.5 L45.5 37.3 Q47 36.3 50 36.1 L108 31.2 '
             'Q115 30.5 121 33.6 C133 40.3 141 43.8 154 40.5 '
             'Q162 38.7 176 31.5 L178 35.5 V59 H168 '
             'C149.5 62.1 131 78 107 85.5 Q100 88.1 90 90.9 L30 108.2 H26.7Z')
    d.hull(profile,'url(#stock)')
    d.clip('stock-mask',profile)
    d.group(clip='stock-mask')
    d.path('M29 44 Q85 39 107 38 C127 37 135 54 166 39 L179 37 L179 57 '
           'Q144 62 123 74 Q91 88 29 99Z','url(#woodface)',op=.75)
    d.path('M27 42 L43 39 L49 35 L113 29 Q122 31 133 39 Q112 34 106 35 L52 39.5 L42 44Z',a,op=.7)
    d.line('M46.4 38.3 L109 33 Q114 32.6 119 34.6',a,1.35)
    d.line('M130 39.2 Q147 49 174 34.6',a,1.15,.8)
    d.path('M28 99 Q83 86 106 77 C136 66 144 59 178 57 L177 65 L112 90 L28 116Z',k,op=.29)
    # A cut facet for the wood, a single pressed panel on the synthetic stocks.
    if c==COLORS[0]:
        woodgrain(d,c)
        d.path('M42 48.2 L108 42.2 Q113 41.7 118 45.6 L128 54.3 L114 59.7 L42 68.3Z',b,op=.34)
        d.path('M42 64 L113 55.3 L123.5 59 L101 63.5 L42 70.5Z',k,op=.30)
        d.line('M42 63.8 L112.5 55.1',k,1.15,.95)
        d.line('M42 62.6 L112 53.9',a,.92,.55)
    else:
        d.path('M39 49 L49 42.1 L108.3 37 Q113 36.5 116.4 38.7 L126.6 45.2 '
               'L119 52.5 L41.2 62.5 L39 60Z',s,k,1.08)
        d.path('M40.6 49.6 L49.6 43.6 L109.8 38.4 L114.4 39 L123.5 45.4 '
               'L117.6 49.5 L40.6 58.5Z',m)
        d.line('M41.3 63.4 L119.7 53.4 L126.9 46',a,1.03,.78)
        d.path('M42 71.9 L96 63.1 L89 68.4 L42 77.5Z',s,op=.68)
        d.line('M42 71.8 L95.4 63.3',g,.93)
    # Fine press marks confined to the wrist.
    wrist='M137 49 Q153 47.7 166.5 41.9 L168.5 43.2 L164 55.4 Q145.5 59 130.6 67 L129 65Z'
    d.path(wrist,g,k,1.25)
    d.clip('wrist-mask',wrist)
    d.group(clip='wrist-mask')
    for x in range(132,177,4):
        d.line(f'M{x} 41 l-13 28',k,.95,.65)
    d.end()
    d.line('M131.2 68 Q147 60 164.1 56.4',a,.82,.7)
    d.end()
    d.line(profile,'#1c1916',1.05)
    d.end()

def pad(d,c):
    a,b,m,s,k,g=c.stock
    edge,top,mid,low,rim,black=c.metal
    d.group('pad')
    d.hull('M22.2 41.5 L31.3 40.9 V108.7 L22.3 108.9 L20.4 104 Q23 75 20.4 46Z','url(#ebonite)')
    d.line('M30 42.1 V107.8','#17191a',1.2)
    d.line('M32.4 41.6 V107.3',s,1.55)
    for j in range(7):
        d.line(f'M21.6 {50.5+8.2*j} h5.7','#17191a',1.18)
    d.line('M22.5 43 L29.8 42.6','#474a4c',1.2)
    d.hull('M56.5 102.5 L63.4 100.2 V109 L61 111.6 H57.5 L55.4 109.6Z',rim,1)
    d.dot(59.25,107.3,2.25,black,EDGE,.95)
    d.dot(59.1,106.9,1.05,top)
    d.end()


def bow(d,c):
    edge,top,mid,low,rim,black=c.metal
    d.group('bow')
    p=('M157 58 H163.5 L164.2 75.4 L171.6 82.9 H208 L209 61 H216 L215.5 86.5 '
       'L212 88.4 H169 L157.4 77.1Z')
    d.hull(p,LOWER,1.3)
    d.line('M159.2 62 L159.6 76 L170.1 86.8 H209.5',mid,1.2)
    d.line('M164.2 75.4 L171.6 82.9 H207.5',black,1.3)
    hook='M177.5 59.4 H185.1 C181.7 64.6 182.2 69.3 185.3 72.8 C179.4 72.4 176.9 68.7 177.5 59.4Z'
    d.ink.append(f'<path d="{hook}" stroke-width="4.1"/>')
    d.path(hook,mid,EDGE,1.08)
    d.line('M182.4 62.3 Q180.1 68.3 183.9 71.8',edge,.96)
    d.end()

def front(d,c):
    edge,top,mid,low,rim,black=c.metal
    d.group('plain-barrel')
    d.hull('M411 38.7 H475 L478 37.4 H490.8 L491.6 38.2 V50.1 L490.8 50.9 H478 '
           'L475 49.6 H412Z',TUBE,1.05)
    d.hull('M412 35.8 H435.5 V37.2 H447 V51.4 H435.5 V52.6 H413Z',TUBE,1.15)
    d.line('M434.7 36.6 V51.8',rim,1.3)
    d.line('M436 38.4 V50.2',top,1)
    d.line('M466 40.6 H475',edge,.75,.57)
    d.line('M466 48.7 H475',rim,.95)
    # A plain squared end with two subtle machining bands.
    d.path('M475.5 38.5 L478 37.4 H490.7 L491.6 38.3 V50 L490.7 50.9 H478 L475.5 49.6Z',BAND,EDGE,1.2)
    d.line('M478.8 38 V50 M488.4 38 V50.5',rim,1.2)
    d.line('M478.5 39.1 H487.6',edge,.8)
    d.line('M489.9 38.7 V49.6',mid,1.05)
    d.end()

def front_sight(d,c):
    edge,top,mid,low,rim,black=c.metal
    d.group('front-sight')
    sight=('M403.6 36.6 V32.5 L410 30.2 L418.8 13.5 V8.1 H421.1 V4.4 '
           'H428.2 V14 H426.4 V31.1 L431 35 V52.8 L427.3 55.7 H408.6 L405.9 53.2Z')
    d.hull(sight,LOWER,1.2)
    d.path('M405 33.6 L411.5 30.8 L420.5 14.3 H424.9 V32.4 L426.9 34.6 H405Z',mid)
    d.path('M412.3 31.8 L420.5 17.8 H422.2 V31.8Z',black,EDGE,1.12)
    d.line('M412.1 32.6 H423.1 V18.1',top,.85)
    d.rect(420.9,5.1,6.5,7.4,0,mid)
    d.line('M422.3 6 H427',edge,1.05)
    d.line('M418.8 13.9 H427.5',EDGE,1.05)
    d.path('M405.9 35.3 H429.3 V52 L426.5 54.1 H409 L406.5 52.1Z',BAND,black,1.2)
    d.line('M407.1 38.1 H428.6',top,1.3)
    d.line('M412.4 35.9 V52.6 M424.2 35.9 V52.6',rim,1.35)
    d.dot(418.4,48,2.5,rim,EDGE,1.1)
    d.line('M417 48.5 L419.8 47.6',mid,.7)
    d.end()

def forearm(d,c):
    a,b,m,s,k,g=c.stock
    edge,top,mid,low,rim,black=c.metal
    d.group('fore-end')
    f=('M267.3 44.5 H378 L378.4 54.8 Q377 59.6 371.4 60.3 '
       'L312 63.8 Q298 64.3 283.8 67.2 L271.5 67.1Z')
    d.hull(f,'url(#fore)')
    d.path('M271 48.6 H375.1 L375.6 52.2 L275 55.3Z',s,op=.51)
    d.path('M276.6 61.4 L367 58.1 L309 62.1 Q294 63.5 278 65.9Z',k,op=.32)
    d.path('M294 54.4 L359.8 53.4 L355.6 57.2 L289.2 59.6Z',g,k,.92)
    d.line('M289.4 60.1 L355.4 57.9 L359.4 54.4',a,.85,.74)
    d.line('M294.6 55.1 L357.2 54.2',k,.8,.66)
    d.hull('M369.4 41.6 H381.3 V54.4 L378.3 59.2 L370.1 60.3Z',BAND)
    d.line('M372.1 50.2 V58.5',low,1.5)
    d.line('M379 51 L377 56.8 L373.1 57.3',top,.8)
    d.end()

def bottom(d,c):
    edge,top,mid,low,rim,black=c.metal
    d.group('forged-side')
    lower=('M171.6 43.9 H280.7 L279.5 54.3 L272.5 84.3 L273.8 87.2 L272.7 90.7 '
           'H264.3 L262 85.5 H224 L222.1 90.7 H212.1 L212.1 86.1 L213.7 83.7 '
           'L214.3 64.4 L207.5 62 H170 L166.8 58Z')
    d.hull(lower,LOWER,1.3)
    # Restrained relief on the broad side plane.
    d.path('M171.8 48.7 H278.7 L276.3 60.8 H211.3 L208 59.6 H169Z',mid,op=.74)
    d.line('M172.6 50.3 H277.5',top,1.15)
    d.path('M216 59.3 L276 59.5 L270.9 82.3 H215.3Z',low)
    d.line('M214.7 63.2 L215.5 83.7 M275.6 60.7 L270.4 82.7',top,1.1)
    pocket=('M221 65.3 L224 62.9 H266.3 L268.3 65.2 L264.4 80.2 '
            'L262.1 81.8 H221.9 L220 80.1Z')
    d.path(pocket,rim,black,1.1)
    d.path('M221.9 65.8 L224 64.1 H265.2 L266.9 65.8 L263.2 79.6 L262 80.6 H221.5Z',black,op=.30)
    d.line('M221 82.2 H263.6 L265.1 81.2 L268.9 65.5',top,.84)
    # Square flared lip, with the central black recess open to the lower edge.
    d.path('M213.1 83.6 H272.3 L273.6 87.5 L272.7 90 H264.8 L262.4 85.4 H223.8 L221.2 90 H212.7Z',
           BAND,black,1.05)
    d.line('M214.5 84.3 H271.4',top,.88)
    d.path('M222.1 89.8 L223.8 85.6 H262.1 L264.1 89.8Z',INK)
    d.line('M224.6 85.9 H261.7',EDGE,.95)
    d.line('M214.3 88.4 H221.2 M264.7 88.4 H272.1',low,.88)
    # Paired horizontal fence and a dark rectangular press on the side.
    d.path('M211.7 51.9 H248.1 L250.2 53.7 V59.4 L248.2 61.3 H212.2 L210.2 59.4 V53.3Z',black,EDGE,.95)
    d.line('M211.2 52.4 H248.2 L249.7 53.6 V60.1',top,1.35)
    d.line('M211.2 60.8 H248.5',top,1.4)
    d.rect(214.1,54,22.8,5.1,1.1,SLOT)
    d.rect(236.2,53.5,10.3,6.2,1.2,mid,EDGE,.9)
    d.line('M238 54.5 H244.5',edge,.8)
    for x in (239,241.5,244):
        d.line(f'M{x} 55.4 v3.2',rim,.83)
    for x,y,r in [(174,55,2.1),(270.7,55.1,2.35)]:
        d.dot(x,y,r,rim,EDGE,1.06)
        d.line(f'M{x-1.4} {y+.35} l2.7 -.7',black,.95)
    d.dot(187.4,55.7,3.2,low,black,1.25)
    d.path('M186.7 54.5 L198.8 53.6 L200.2 55.2 L199 57.5 L186.8 57.4Z',mid,EDGE,1)
    d.line('M187.9 55.1 L198.3 54.8',top,.82)
    d.end()

def upper(d,c):
    edge,top,mid,low,rim,black=c.metal
    d.group('upper')
    main=('M165.7 36.1 L171.6 28.6 H197.7 V27.2 H370.2 L376.8 31 H382.4 V49.1 '
          'L379.5 51 H281.7 L277.9 48.7 H170.4Z')
    d.hull(main,TOP,1.25)
    d.path('M167.7 35.3 L172.4 29.7 H373 L376 32 L381 32.4 V36.5 H168Z',top,op=.67)
    d.path('M171.8 44 H379.4 V49.4 H281.5 L278 47.6 H171.8Z',low,op=.86)
    d.line('M171.6 46.7 H380.6',top,1.05,.87)
    d.line('M170.4 48.7 H277.9 L281.7 51 H379.5',EDGE,1.35)
    d.line('M170.2 34.2 H378.4',edge,.92,.78)
    d.rect(197.3,36.5,70,6.8,1.2,black,EDGE,1.13)
    d.rect(200.4,38,53.6,3.9,.4,SLOT)
    d.line('M198.3 43.9 H266.3',top,.86)
    d.rect(247.9,36.1,14.4,7.4,1.25,BAND,EDGE,1.13)
    d.line('M249.6 37.5 H260.6',edge,.91)
    d.line('M251.3 41.8 H261',rim,1.08)
    d.line('M286.8 34.8 L282 45.7',rim,1.16)
    d.line('M287.9 34.9 L283.3 45.7',top,.9,.72)
    for x in (294,320.3,346.6):
        d.rect(x,37,21.6,5.9,.81,rim,EDGE,1.18)
        d.line(f'M{x+.5} 43.6 h20.5',top,.82)
        d.line(f'M{x+1} 38.6 h19.3',black,1)
    d.line('M373.5 34.5 V49.8',rim,1.35)
    if c==COLORS[2]:
        d.path('M176.9 36.7 H181 L178 42.4 H173.9Z M183 36.7 H187.1 L184.2 42.4 H180Z','#b65332')
        d.rect(188.5,39.6,2.7,2.7,0,'#b1b1a6')
    else:
        d.line('M175 39.5 H182.5',low,1.5)
        d.line('M175 41.7 H186.7',low,.85)
    d.end()


def rear(d,c):
    edge,top,mid,low,rim,black=c.metal
    d.group('rear-sight')
    d.hull('M169 30 V24.3 L173 22.1 L176.3 13.4 H180 V6.2 L181.9 4.4 H190.8 V11.3 '
           'L194 17 V26.8 L197.5 30.5Z',BAND)
    d.path('M171.7 23.9 L175.8 20.3 H192.5 V25.4 H171.7Z',low,black,1.1)
    d.rect(173,24.2,19.9,3.9,.65,rim,EDGE,.95)
    d.line('M174 25.1 H191.9',top,.96)
    d.line('M181.5 6.5 H189.7',edge,.96)
    d.line('M181 9.5 H190.8',rim,1.5)
    d.dot(184.6,17.4,6.15,low,EDGE,1.16)
    d.dot(184.6,17.4,4.2,mid,rim,.88)
    d.line('M181.7 18.6 L187.4 16',black,1.24)
    d.line('M178 29.9 H193.5',top,.87)
    d.hull('M363 29 V23 L366 20.7 H372.3 L378 29.5 L379.7 32.2 H361Z',BAND)
    d.line('M365.3 24 H373.5 M365.3 26.5 H375.1',rim,1.05)
    d.end()

def disc(d,x,y,shade):
    # End-on circles. No vertical or tip-shaped silhouettes in the two rows.
    d.dot(x,y,3.18,'url(#brass)','#30291e',.65)
    d.dot(x,y,2.47,'none','#d8b975',.42,.73)
    d.dot(x,y,1.31,'#625035','#816238',.5)
    d.dot(x,y-.12,.78,'#ab8c56')
    if shade:
        d.dot(x,y,3.21,'#201e17',op=.14)

def window(d,c):
    edge,top,mid,low,rim,black=c.metal
    d.group('top-window')
    body=('M194.6 31.7 V18.8 L197.9 15.3 H360.7 L364.9 18.2 V32.7 L362.9 34.1 '
          'H196.1Z')
    d.hull(body,'url(#smoke)',1.45)
    # Translucent colour layers over a dark backing. At the edge of the
    # finished sprite, only the black silhouette contributes to partial alpha.
    d.rect(197.1,16.9,165.8,15.85,.55,'#1e2021')
    d.rect(222.1,17.6,114.8,14.6,.25,c.lens)
    d.group('two-offset-rows')
    for j in range(2):
        for i in range(17):
            disc(d,225.75+6.52*i+3.26*j,21.51+6.23*j,j)
    d.end()
    d.group('rear-window')
    d.path('M198.1 18.2 H220.9 V31.6 H198Z',low,black,.8)
    d.path('M199.3 21 L204.1 17.9 H213.2 L219.2 22 V28.2 L215.1 31.4 H204 L199.3 27.9Z',rim,EDGE,.83)
    d.dot(209.1,24.75,6.65,mid,black,1.11)
    d.dot(209.1,24.75,4.95,rim,top,.97)
    d.path('M201.8 19.2 L211.1 20 L218.4 24.9 L216.1 30.4 L206.1 28.7 L200.8 25.1Z',black)
    d.path('M202.2 21.2 L211 23.9 L213.4 25.4 L215.5 27.9 L211.2 27.8 L201.3 24.7Z','#987a4a','#48371f',.79)
    d.line('M203 22 L211.9 25.1','#c2a26b',.95)
    d.line('M203.8 18.3 Q215.4 17.1 218.5 28.6',top,1.4)
    d.end()
    d.group('front-window')
    d.rect(337.4,17.9,25.1,13.9,.22,rim)
    d.path('M337.7 18 H342.6 L344.8 21 V31.5 H337.5Z',top,black,.91)
    d.line('M339.2 19.8 V29.8',edge,.84)
    d.rect(340.7,21,2.4,7,.45,low)
    spring='M344.7 29.8 L346.9 19.2 L349 30.1 L351.4 19.2 L353.7 30.1 L356.1 19.2 L358.5 30.1 L360.5 19.2'
    d.line(spring,black,2.12)
    d.line(spring,'#797e7d',1.12)
    d.end()
    d.rect(196.4,16.5,167.3,16.8,.29,c.lens,op=.18)
    d.rect(196.9,16.9,166.4,4.1,0,'#93978b',op=.088)
    d.rect(196.5,28.8,166.4,3.8,0,'#101214',op=.18)
    for x in (221.2,260.3,299.4,336.5,361.9):
        d.rect(x,17.15,1.9,15.46,.15,'#343433',op=.52)
        d.line(f'M{x+.18} 17.7 V31.9','#95958b',.73,.63)
    d.line('M197.4 17.3 H362.2','#939182',.89,.68)
    d.line('M197 32.4 H363.4','#787569',.84,.62)
    d.line('M196.5 34.4 H364.1',EDGE,1.25)
    d.end()

def master(c):
    d=SVG()
    colors(d,c)
    with d.place(f'translate({BODY_DX} 0)'):
        bow(d,c)
    # Recompose the short carbine on the square. Keep round details circular.
    with d.place('translate(-11.25 -3.6) scale(1.375 1.1)'):
        stock(d,c)
    with d.place('translate(0 -3.6) scale(1 1.1)'):
        pad(d,c)
    front(d,c)
    with d.place(f'translate({NOSE_DX} 0)'):
        front_sight(d,c)
    with d.place(f'translate({BODY_DX} 0)'):
        forearm(d,c)
        bottom(d,c)
        upper(d,c)
        rear(d,c)
        window(d,c)
    return d

def render(src,w=512,h=512,ss=8):
    raw=resvg_py.svg_to_bytes(svg_string=src,width=w*ss,height=h*ss,skip_system_fonts=True)
    im=Image.open(io.BytesIO(raw)).convert('RGBA')
    assert im.size==(w*ss,h*ss), (im.size,w,h,ss)
    # Downsample premultiplied channels. The only fractional coverage is
    # on the black underlay. Uncovered and partially covered RGB stay zero.
    scaled=im.convert('RGBa').resize((w,h),Image.Resampling.BOX)
    r,g,b,a=scaled.split()
    matte=a.point(lambda v:255 if v==255 else 0)
    return Image.merge('RGBA',(*(ImageChops.multiply(ch,matte) for ch in (r,g,b)),a))

def export():
    (ROOT/'vector').mkdir(exist_ok=True)
    (ROOT/'final').mkdir(exist_ok=True)
    art=[]
    for c in COLORS:
        name='SandMartin57_'+c.key
        d=master(c)
        svg=d.out(name+' / v2')
        tree=ElementTree.fromstring(svg)
        ids=[node.attrib['id'] for node in tree.iter() if 'id' in node.attrib]
        assert len(ids)==len(set(ids)), 'Duplicate paint or layer identifier'
        (ROOT/'vector'/(name+'.svg')).write_text(svg,encoding='utf-8',newline='\n')
        path=ROOT/'final'/(name+'.png')
        im=render(svg)
        im.save(path,compress_level=9)
        with Image.open(path) as saved:
            assert saved.mode=='RGBA' and saved.size==(512,512)
            art.append((c,d,saved.copy()))
            print(c.key, saved.getbbox())
    return art


# ----- Presentation plates. Static labels, no live game connection. -----
S = 2
W, H = 1680, 1200
PAPER = '#c1c6bf'
CLOUD = '#d3d6d0'
GRAPH = '#1e2628'
BAY = '#293134'
PALE = '#eceee8'
NICKEL = '#b8c3c1'
SAND = '#d1b985'
LABEL = '#303b3b'
RULE = '#8c9790'
HAIR = '#4b5759'
PROOF = '#686e60'
THUMB = '#aab3ac'
RUST = '#843a25'


@lru_cache(None)
def font(family, size, weight, stretch):
    names = {
        'cn': ('NotoSansSC-VF.ttf','msyhbd.ttc' if weight>=600 else 'msyh.ttc',
               '/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc' if weight>=600 else
               '/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc',
               '/System/Library/Fonts/PingFang.ttc'),
        'latin': ('bahnschrift.ttf','arialbd.ttf' if weight>=600 else 'arial.ttf',
                  'DejaVuSans-Bold.ttf' if weight>=600 else 'DejaVuSans.ttf'),
        'mono': ('CascadiaMono.ttf','consola.ttf','DejaVuSansMono.ttf')}
    for face in names[family]:
        try:
            f=ImageFont.truetype(face, round(size*S))
        except OSError:
            continue
        if face=='NotoSansSC-VF.ttf':
            f.set_variation_by_axes([weight])
        elif face=='bahnschrift.ttf':
            f.set_variation_by_axes([min(700,weight),stretch])
        elif face=='CascadiaMono.ttf':
            f.set_variation_by_axes([min(700,weight)])
        return f
    raise OSError(f'No usable {family} font. Install one of {names[family]}.')

class Plate:
    def __init__(self):
        self.im=Image.new('RGB',(W*S,H*S),PAPER)
        self.pen=ImageDraw.Draw(self.im)
    def box(self,x,y,w,h,color):
        self.pen.rectangle((round(x*S),round(y*S),round((x+w)*S)-1,round((y+h)*S)-1),fill=color)
    def line(self,points,color=RULE,width=1):
        self.pen.line([(round(x*S),round(y*S)) for x,y in points],fill=color,width=round(width*S))
    def text(self,x,y,s,size,col=GRAPH,face='cn',wt=550,anchor='l',tracking=0,stretch=100):
        f=font(face,size,wt,stretch)
        l,t,r,b=f.getbbox(s)
        w=f.getlength(s)+tracking*S*(len(s)-1)
        x=x*S-{'l':0,'c':.5,'r':1}[anchor]*w
        y=round(y*S-.5*(t+b))
        if tracking:
            for ch in s:
                self.pen.text((round(x),y),ch,font=f,fill=col)
                x+=f.getlength(ch)+tracking*S
        else:
            self.pen.text((round(x),y),s,font=f,fill=col)
    def art(self,d,box,x,y,z):
        a,b,w,h=box
        im=render(d.out('Sand Martin 57', (a,b+Y,w,h)),round(w*z*S),round(h*z*S),2)
        self.im.paste(im,(round(x*S),round(y*S)),im)

    def heading(self,index,title):
        self.box(0,0,W,130,GRAPH)
        self.box(55,37,6,55,SAND)
        self.text(88,64,'沙燕',54,PALE,'cn',810,tracking=2)
        self.text(216,65,'57',63,PALE,'latin',700,stretch=96)
        self.box(326,35,1,61,HAIR)
        self.text(363,48,'SAND MARTIN     /     V2',22,SAND,'latin',700,tracking=2)
        self.text(363,84,'5.7 × 28 mm',19,NICKEL,'mono',500)
        self.text(515,84,'紧凑卡宾',20,PALE,'cn',600,tracking=2.1)
        self.text(1410,46,'STARCCT   /   RIMWORLD',16,NICKEL,'latin',600,'r',2.2)
        self.text(1410,85,title,28,PALE,'cn',700,'r',1.45)
        self.box(1446,35,1,61,HAIR)
        self.text(1485,67,f'0{index}',49,SAND,'latin',700)
        self.text(1624,74,'/ 03',23,NICKEL,'mono',500,'r')

    def foot(self,center):
        self.box(0,1114,W,86,GRAPH)
        self.text(55,1158,'512 × 512   /   RGBA',18,PALE,'mono',580)
        self.text(W/2,1158,center,18,NICKEL,'cn',540,'c',.4)
        self.text(1624,1158,f'drawSize   {DRAW_SIZE:.2f}',20,SAND,'mono',600,'r')

    def finish(self):
        return self.im.resize((W,H),LANCZOS)

    def bracket(self,x0,x1,y,label,gap,color=LABEL,style='tick'):
        center=(x0+x1)/2
        for s,x in ((-1,x0),(1,x1)):
            self.line([(x,y),(center+s*gap/2,y)],color,1.15)
            if style=='tick':
                self.line([(x,y-5),(x,y+5)],color,1.45)
            else:
                self.line([(x,y),(x,y+8)],color,1.45)
        self.text(center,y,label,18.5,color,'cn',650,'c',.2)

def proof_row(p,c,cy):
    p.text(1150,cy-120,c.key[:2],21,SAND,'mono',650)
    p.text(1197,cy-120,c.cn,31,PALE,'cn',710,tracking=1.8)
    p.text(1648,cy-120,c.label,18,NICKEL,'cn',520,'r',.5)
    p.box(1144,cy-85,512,150,PROOF)
    p.box(1144,cy+66,512,72,THUMB)
    p.box(1424,cy+78,1,48,'#88938d')
    p.text(1158,cy-69,'512 px',15,PALE,'mono',500)
    p.text(1169,cy+102,'128 px',17,LABEL,'mono',560)
    p.text(1450,cy+102,'64 px',17,LABEL,'mono',560)
    for x in (1144,1655):
        p.line([(x,cy-15),(x,cy-5)],'#b5bbab',1.7)

def paste_native(plate,im,cx,cy,n):
    # Preserve the whole tile. Its empty margins make the overlapping crops safe.
    small=im if n==512 else im.resize((n,n),LANCZOS)
    plate.paste(small,(cx-n//2,cy-n//2),small)

def showcase(art):
    p=Plate()
    p.heading(1,'三色裸枪')
    p.box(1120,130,560,984,BAY)
    for yy in (458,786):
        p.box(55,yy,1010,1.3,RULE)
        p.box(1144,yy,512,1,HAIR)
    for i,(c,d,_) in enumerate(art):
        cy=294+i*328
        p.art(d,(0,-6,512,136),48,cy-136,2)
        proof_row(p,c,cy)
    X=lambda x:48+2*x
    p.bracket(X(194.6+BODY_DX),X(364.9+BODY_DX),158,'双列横排长匣  ·  约 35%',237,style='end')
    p.text(83,189,'贴腮脊',19,LABEL,'cn',640,tracking=1)
    p.line([(159,189),(237,189),(265,217)],LABEL,1.23)
    p.box(262.5,214.5,5,5,LABEL)
    px=X(243+BODY_DX)
    p.line([(px,368),(px,391),(px+27,418),(px+64,418)],LABEL,1.25)
    p.box(px-2.5,365.5,5,5,LABEL)
    p.text(px+77,418,'空弹匣井  /  下抛壳',19,LABEL,'cn',640,tracking=.55)
    p.bracket(X(186+BODY_DX),X(425+NOSE_DX),809,'前后机械瞄具',143,style='end')
    p.bracket(80,1040,1090,f'设定总长约 {LENGTH_LABEL} mm   /   主体宽 480 px',356)
    p.foot('右栏取自成品 PNG，请按 100% 比例查看缩略图')
    plate=p.finish()
    for i,(_,_,im) in enumerate(art):
        cy=294+i*328
        for x,y,n in ((1400,cy-10,512),(1328,cy+102,128),(1573,cy+102,64)):
            paste_native(plate,im,x,y,n)
    plate.save(ROOT/'showcase.png',compress_level=8)

def caption(p,x,y,right,i,title,c,scale):
    p.text(x,y,f'{i:02}',21,RUST,'mono',660)
    p.text(x+47,y,title,27,GRAPH,'cn',730,tracking=.5)
    p.text(right,y+1,f'{c.en}   /   {scale}×',18,LABEL,'latin',650,'r',1.6)

def details(art):
    p=Plate()
    p.heading(2,'局部特写')
    walnut,wd,_=art[0]
    olive,od,_=art[1]
    graph,gd,_=art[2]
    caption(p,55,170,1625,1,'机械瞄具与上置长匣',olive,5)
    p.box(55,206,1570,350,CLOUD)
    p.art(od,(190,-6,314,70),55,206,5)
    p.text(55,585,'烟色匣壁下，两排黄铜色弹底交错排列。左侧保留转膛轮廓，右侧可见滑块和扁簧。',19,LABEL,'cn',535)
    p.line([(55,618),(1625,618)],RULE,1.3)
    caption(p,55,661,825,2,'贴腮脊与一体式托颈',walnut,3.5)
    caption(p,855,661,1625,3,'下机匣与空弹匣井',graph,5)
    p.box(55,698,770,392,CLOUD)
    p.box(855,698,770,392,CLOUD)
    p.art(wd,(8,16,220,112),55,698,3.5)
    p.art(gd,(189,24,154,78),855,699,5)
    p.foot('三处放大图取自同一组矢量源稿')
    p.finish().save(ROOT/'details.png',compress_level=8)


def compare(art):
    """Same tile width above, separate in-world scale comparison below."""
    p=Plate()
    p.heading(3,'改稿对照')
    p.text(55,176,'V1',30,LABEL,'latin',700)
    p.text(122,175,'归档稿',26,LABEL,'cn',700)
    p.text(768,177,'竖向弹列  /  高光饰线',19,LABEL,'cn',520,'r')
    p.text(912,176,'V2',30,RUST,'latin',700)
    p.text(980,175,'紧凑重绘',26,GRAPH,'cn',740)
    p.text(1625,177,'横排双列  /  哑光金属',19,LABEL,'cn',520,'r')
    p.line([(55,211),(1625,211)],GRAPH,1.6)
    for y in (439,667,895):
        p.line([(55,y),(1625,y)],RULE,1.25)
    for i,(c,_,_) in enumerate(art):
        cy=325+228*i
        p.text(840,cy-18,f'0{i+1}',19,RUST,'mono',680,'c')
        p.text(840,cy+18,c.cn,21,LABEL,'cn',650,'c')
        p.line([(840,cy-81),(840,cy-45)],RULE,1.13)
        p.line([(840,cy+45),(840,cy+81)],RULE,1.13)
    p.box(0,914,W,200,'#d4d7d0')
    p.text(55,969,'游戏设定长度',26,GRAPH,'cn',730)
    p.text(55,1019,'建议与凌星战斗步枪',19,LABEL,'cn',520)
    p.text(55,1050,'使用相同的显示比例。',19,LABEL,'cn',520)
    for i,(title,num,color) in enumerate((('原长度参考',915,'#868f89'),('沙燕 57  /  V2',LENGTH_LABEL,'#805235'),('凌星战斗步枪',745,'#626f65'))):
        cy=960+i*52
        p.text(491,cy,title,19,GRAPH,'cn',620,'r')
        p.line([(528,cy),(1443,cy)],'#b7bfb7',1)
        p.box(528,cy-6,num,12,color)
        p.text(1624,cy,f'{num} mm',20,color if i==1 else GRAPH,'mono',610,'r')
    p.foot('两列成品按相同图宽放大 1.5 倍，长度条单独表示游戏设定')
    plate=p.finish()
    for i,(c,_,current) in enumerate(art):
        src=ROOT/'v1'/'final'/('SandMartin57_'+c.key+'.png')
        with Image.open(src) as old:
            for cx,im in ((408,old),(1272,current)):
                # Crop transparent rows only. Each source has the same 512-unit canvas.
                strip=im.crop((0,184,512,328)).resize((768,216),LANCZOS)
                plate.paste(strip,(cx-384,325+i*228-108),strip)
    plate.save(ROOT/'v1_vs_v2.png',compress_level=8)

def verify(art):
    reference=None
    for name in ('showcase.png','details.png','v1_vs_v2.png'):
        with Image.open(ROOT/name) as board:
            assert board.size==(W,H) and board.mode=='RGB'
            board.verify()
    with Image.open(ROOT/'showcase.png') as sheet:
        for i,(c,_,im) in enumerate(art):
            a=im.getchannel('A')
            assert a.getbbox()==(16,194,496,318) and a.getextrema()==(0,255)
            if reference is None:
                reference=a.tobytes()
            assert a.tobytes()==reference, 'Finish changed the silhouette'
            nonopaque=a.point(lambda v:255 if v<255 else 0)
            assert all(ImageChops.multiply(ch,nonopaque).getbbox() is None
                       for ch in im.split()[:3]), 'Colour leaked into the black alpha edge'
            # The two sight tips must read separately over the darker horizontal band.
            assert a.crop((220,188,245,216)).getbbox()[1]==6
            assert a.crop((450,188,470,216)).getbbox()[1]==6
            assert a.crop((254,194,410,204)).getbbox() is None
            assert a.crop((232,269,240,272)).getbbox() is None
            # Three pixels of open air at the centre of the lower silhouette.
            assert a.crop((279,285,309,288)).getbbox() is None
            for threshold in (1,128,255):
                crop=a.crop((10,188,502,324))
                probe=crop.point(lambda u:255 if u>=threshold else 0)
                ImageDraw.floodfill(probe,(0,0),64)
                ImageDraw.floodfill(probe,(248-10,267-188),96)
                ImageDraw.floodfill(probe,(100-10,260-188),192)
                assert {v for count,v in probe.getcolors()}=={64,96,192}, (c.key,threshold)
            cy=294+i*328
            for cx,y,n,bg in ((1400,cy-10,512,PROOF),(1328,cy+102,128,THUMB),(1573,cy+102,64,THUMB)):
                expected=Image.new('RGB',(n,n),bg)
                thumb=im if n==512 else im.resize((n,n),LANCZOS)
                expected.paste(thumb,(0,0),thumb)
                actual=sheet.crop((cx-n//2,y-n//2,cx+n//2,y+n//2))
                err=ImageChops.difference(expected,actual)
                mask=thumb.getchannel('A').point(lambda v:255 if v else 0)
                assert all(ImageChops.multiply(ch,mask).getbbox() is None for ch in err.split()), (c.key,n)
            print(f'PASS {c.key} | 480 x 124 | black matte | one silhouette and one opening '
                  '| 512 / 128 / 64 plate samples')

def main():
    art=export()
    showcase(art)
    details(art)
    compare(art)
    verify(art)

if __name__=='__main__':
    main()

