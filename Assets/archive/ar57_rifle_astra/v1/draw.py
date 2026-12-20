#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""沙燕 57 · original game sprite.  Python 3.10+, resvg-py, Pillow.
All dimensions below are illustrated pixels on a 512-unit square.
Run from anywhere. Artwork, plates and local imports are relative to this file.
"""
from __future__ import annotations
import sys
import io
from pathlib import Path
from functools import lru_cache
from dataclasses import dataclass
from xml.etree import ElementTree
from html import escape

ROOT = Path(__file__).resolve().parent
sys.dont_write_bytecode = True
sys.path.insert(0, str(ROOT / '.renderlib'))
from PIL import Image, ImageFont, ImageDraw
import resvg_py

Y = 207
INK = '#090b0f'
LINE = '#16191e'
EMPTY = '#090a0c'
STEEL = 'url(#steel)'
BODY = 'url(#body)'
DUST = '#f5efe2'
LANCZOS = Image.Resampling.LANCZOS

@dataclass(frozen=True)
class Finish:
    key: str
    name: str
    en: str
    caption: str
    stock: tuple[str, ...]  # edge, sun, mid, shade, bottom, recess
    steel: tuple[str, ...]  # glint, top, mid, bottom, bevel, black
    tint: str
    accent: str
    tag: str

FINISHES = (
    Finish('01_Walnut', '胡桃木', 'WALNUT', '蓝黑枪钢  /  烟茶色匣',
           ('#edb379','#c48753','#9e5935','#773d28','#552b23','#5b3024'),
           ('#b4c1ca','#768697','#475565','#303946','#212831','#151921'),
           '#68594a','#e3b46e','#9b502e'),
    Finish('02_Olive', '橄榄绿', 'OLIVE', '哑光黑铁  /  灰绿色匣',
           ('#c7cda0','#939c72','#727d55','#535d40','#373f31','#424934'),
           ('#abb0b0','#757c7c','#454c50','#30353a','#21252a','#131619'),
           '#425955','#e0daae','#616d44'),
    Finish('03_Graphite', '石墨灰', 'GRAPHITE', '深灰黑铁  /  朱橙识别带',
           ('#a0acb4','#747f89','#525b66','#39414a','#262c35','#2e343d'),
           ('#b6bdc3','#77808a','#414954','#303640','#222831','#14161b'),
           '#425363','#ff773d','#bc4822'),
)
def svg_paint(fill, stroke, w, a):
    return (f'fill="{fill}"' +
            (f' stroke="{stroke}" stroke-width="{w}"' if stroke and w else '') +
            (f' opacity="{a}"' if a < 1 else ''))

class Drawing:
    """Small SVG writer. Paths stay editable in the exported master."""
    def __init__(self):
        self.defs = []
        self.art = []
    def grad(self, name, stops, horizontal=False):
        direction = 'x2="100%" y2="0%"' if horizontal else 'x2="0%" y2="100%"'
        self.defs.append(f'<linearGradient id="{name}" {direction}>' +
                         ''.join(f'<stop offset="{pos}%" stop-color="{col}"/>' for pos,col in stops) +
                         '</linearGradient>')
    def clip(self, name, d):
        self.defs.append(f'<clipPath id="{name}"><path d="{d}"/></clipPath>')
    def group(self, name='', *, shift='', clip='', opacity=1):
        self.art.append('<g' + (f' id="{name}"' if name else '') +
                        (f' clip-path="url(#{clip})"' if clip else '') +
                        (f' transform="{shift}"' if shift else '') +
                        (f' opacity="{opacity}"' if opacity!=1 else '') + '>')
    def end(self):
        self.art.append('</g>')
    def path(self, d, fill, stroke=None, w=0, a=1):
        self.art.append(f'<path d="{d}" {svg_paint(fill,stroke,w,a)}/>')
    def line(self, d, color, w=1, a=1):
        self.path(d,'none',color,w,a)
    def rect(self, x, y, w, h, r, fill, stroke=None, sw=0, a=1):
        self.art.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{r}" {svg_paint(fill,stroke,sw,a)}/>')
    def circle(self, x, y, r, fill, stroke=None, sw=0, a=1):
        self.art.append(f'<circle cx="{x}" cy="{y}" r="{r}" {svg_paint(fill,stroke,sw,a)}/>')
    def out(self, name, box=(0,0,512,512)):
        x,y,w,h = box
        # Keep fractional crops exact when the renderer rounds viewport sizes.
        unit = 4 if w % 1 or h % 1 else 1
        return '\n'.join([f'<svg xmlns="http://www.w3.org/2000/svg" width="{w*unit:g}" height="{h*unit:g}" viewBox="{x} {y} {w} {h}">',
                          f'<title>{escape(name)}</title>', '<defs>', *self.defs, '</defs>',
                          f'<g transform="translate(0 {Y})" stroke-linejoin="round" stroke-linecap="round">',
                          *self.art, '</g>', '</svg>', ''])

def colors(d, c):
    edge,light,mid,shadow,bottom,groove = c.stock
    shine,top,main,dark,rim,black = c.steel
    d.grad('body',[(0,light),(40,mid),(80,shadow),(100,bottom)])
    d.grad('fore',[(0,light),(40,mid),(100,shadow)])
    d.grad('steel',[(0,top),(22,main),(68,dark),(100,rim)])
    d.grad('barrel',[(0,shine),(18,top),(52,main),(54,dark),(100,rim)])
    d.grad('rubber',[(0,'#42464a'),(45,'#2c3034'),(100,'#191c21')])
    d.grad('brass',[(0,'#97582a'),(29,'#edb85c'),(48,'#ffda85'),(75,'#d69a47'),(100,'#966036')],True)
    d.grad('copper',[(0,'#e8ba75'),(55,'#dc8953'),(100,'#8a4431')],True)
    d.grad('lens',[(0,'#242e35'),(22,c.tint),(80,c.tint),(100,'#242930')])
    d.grad('burnish',[(0,'#52616c'),(45,'#c6d0cd'),(100,'#71797b')],True)

# The ink is built from joined contours. The trigger bow is an open path
# so that its interior keeps the actual alpha of the map beneath the sprite.
def bow(d,c):
    shine,top,main,dark,rim,black = c.steel
    d.group('bow')
    bow = 'M144 63 C149 63 151 66 152 72 Q153 81.5 162 81.5 H186 Q196 81.5 198 71 L199 61'
    d.line(bow,INK,6.6)
    d.line(bow,dark,2.6)
    d.line('M153.4 74.7 Q155 81 162 81 H181',top,1.1)
    d.line('M197 74 L199 64',main,1.5)
    d.path('M162 63 H173 C168.6 68 168.4 72.5 174.6 76 C165.7 76.2 163 71.1 162 63Z',main,INK,1.8)
    d.line('M169.2 65 Q165.3 71 171.2 74.4',shine,1.15)
    d.end()

def timber(d,c):
    edge,light,mid,shadow,bottom,groove = c.stock
    d.group('walnut-figure')
    # Broad grain following the rise into the wrist. No raster grain or noise.
    for path, color, a in [
        ('M25 54 Q54 52 78 48 Q96 45 104 47 C89 47 57 57 25 57Z',shadow,.57),
        ('M26 60 C54 60 72 54 92 52 C66 58 49 63 26 63Z',edge,.23),
        ('M26 71 C42 71 59 67 76 62 C105 54 104 64 125 58 Q108 65 98 62 C86 60 58 73 26 75Z',bottom,.36),
        ('M26 77 C73 71 80 60 105 65 C80 64 71 77 26 80Z',light,.5),
        ('M39 85 C69 81 92 72 103 68 Q89 77 76 79Z',bottom,.38),
        ('M106 72 Q136 59 156 57 L179 57 Q136 61 106 72Z',edge,.22),
        ('M307 58 Q334 55 363 56 Q331 57 307 58Z',groove,.45),
    ]:
        d.path(path,color,a=a)
    d.end()

def composite(d,c):
    edge,light,mid,shadow,bottom,groove = c.stock
    d.group('moulding')
    d.path('M42 54 L89 49 Q94 48.5 98 53 L103 59 Q105 62 102 65 L85 74 L41 83 Q38 83 38 80 V58 Q38 55 42 54Z',edge,a=.31)
    d.path('M42 53 L89 48 Q94 47.5 98 52 L103 58 Q105 61 102 64 L85 73 L41 82 Q38 82 38 79 V57 Q38 54 42 53Z',shadow,bottom,1.35)
    d.path('M41 58 L89 52 Q93 51 96 55 L100 60 L82 70 L41 78Z',mid,a=.62)
    d.path('M114 64 Q132 59 141 53 L161 54 L157 59 Q137 60 115 71 Q112 71 114 64Z',groove,a=.83)
    d.line('M115 71 Q140 60 154 60',light,.9)
    if c==FINISHES[2]:
        # A worn enamel livery wrapped around the stock and handguard.
        for x,w in [(48,3.1),(54.3,9.5)]:
            d.path(f'M{x} 39 h{w} l-9.5 55 h-{w}Z',c.accent,a=.96)
            d.path(f'M{x} 39 h{w} l-1.4 8 h-{w}Z','#ffb472',a=.82)
            d.path(f'M{x-7.6} 83 h{w} l-1.9 11 h-{w}Z','#993e22',a=.74)
    else:
        d.path('M47 65 L71.6 61.6 L68.7 66.1 L47 69.6Z',bottom,a=.81)
        d.line('M47.5 69.6 L68.5 66.2',light,1)
    d.end()

def furniture(d,c):
    edge,light,mid,shadow,bottom,groove = c.stock
    d.group('continuous-stock')
    stock = ('M22 44 Q23 41.7 29 41.1 L93 35.5 Q102 34.8 107 40.5 '
             'C114.5 49.3 121 52.5 133 47 C143 42.5 150 35.5 165 35.5 '
             'H359 L377 41 V53 Q376 57 367 57.5 L280 62 Q272 62 265 64 '
             'H184 L156 65 C131 65 126 77 103 84 Q90 88 83 89 L27 99 H22Z')
    d.clip('stock-mask',stock)
    d.path(stock,BODY)
    d.group(clip='stock-mask')
    d.path('M218 28 L377 31 V60 L272 65 H226Z','url(#fore)')
    d.path('M25 89 L84 79 C115 73.3 122 60 154 59 L192 58 H265 Q277 56 291 56 L378 51 V65 L147 73 L115 99 L20 106Z',bottom,a=.76)
    d.path('M23 92 L83 82 C116 75.5 121.5 62 152 62 L224 61 L268 61 L376 55 L380 61 L147 75 L102 99 L21 108Z',bottom)
    d.path('M23 37 L94 30 C110 27 114 52 126 45 L166 21 L162 47 Q152 46 138 52 C122 59 113 56 104 48.9 Q98.5 44.4 92 45 L24 52Z',light)
    d.path('M24 36 L102 31 L118 49 Q108 43 100 41.4 Q97 40.6 91 41 L24 47Z',edge,a=.72)
    d.line('M97 39 Q101 38.8 107 45 Q118.5 58 138 48 L155 40',edge,1.6,.76)
    if c==FINISHES[0]:
        timber(d,c)
    else:
        composite(d,c)
    d.path('M141 43 L164 31 H382 V49 H275 L268 60 H206 L201 56 H157 Q149 54 141 43Z',bottom,a=.9)
    d.end()
    d.line(stock,INK,3.25)
    d.line('M31 95.3 L77 87.1',light,1,.65)
    # A single rubber pad, with only three bold compression grooves.
    pad = ('M21 41.6 L29.5 41 L29 99.2 L21.5 99.7 Q17.3 100.1 17.6 95 '
           'Q20 71.5 17.6 46.1 Q17.1 42.1 21 41.6Z')
    d.path(pad,'url(#rubber)',INK,3.12)
    d.line('M21 44 H26.2 L25.8 95.9','#666970',1.6)
    d.line('M30.6 43.2 L30 97.2',bottom,1.6)
    for y in (56,69.5,83):
        d.line(f'M18.7 {y} h4.6',INK,2.05)
    # A long recessed facet reads at inventory size better than tiny fasteners.
    d.path('M280 50 L362 48.6 L356.4 53.5 L276.8 57 Q275.4 57 276.5 55.3Z',edge,a=.77)
    d.path('M280 48.8 L362.2 47.5 L356.4 52.2 L276.8 55.5 Q275.4 55.5 276.5 54Z',groove,bottom,1.35)
    d.line('M281 50.1 L356 48.6',bottom,1.2)
    if c==FINISHES[2]:
        d.path('M347 46.5 H355 L351 57 L343 57.5Z',c.accent)
        d.path('M343.6 55 L351.7 54.6 L351 57 L343 57.5Z','#b15132')
    d.end()


def nose(d,c):
    shine,top,main,dark,rim,black = c.steel
    d.group('nose')
    d.rect(355,33.4,122,10.8,1,'url(#barrel)',INK,3.1)
    d.line('M392 36.3 H464',shine,1,.78)
    d.path('M454 34 V44 H463 V34Z',black,a=.55)
    d.rect(460.2,32,7,13.2,1,STEEL,INK,1.8)
    d.rect(463.5,33.5,1.9,9.8,.3,top)
    d.path('M467 32.3 L472 30.8 H492.5 Q494.4 30.8 494.4 32.6 V45 L493 46.8 H472 L467 45.3Z',STEEL,INK,3.15)
    d.line('M472 33 H491.6',shine,1.5)
    d.path('M469 42 L492.9 42 V45 H472 L469 44Z',black)
    for x in (473,482):
        d.path(f'M{x} 35.3 h6.1 l-1.4 6.9 h-6.1Z',INK)
        d.line(f'M{x-1} 42.5 h5.55',top,1)
    d.line('M490.8 34 V44.4',main,1.5)
    d.rect(365,29,28,19.5,2,'url(#barrel)',INK,2.75)
    d.group('front-fin')
    d.path('M365 31 V24.7 L374.5 23.4 L380.8 7 L381.2 3.2 H389 V29.4 L384 35Z',STEEL,INK,3.05)
    d.path('M381.7 9 H386 V23.5 H376.6Z',main)
    d.path('M383.1 10.3 L384.6 10.3 L384.6 22.1 H378.9Z',black)
    d.line('M383 5.3 H386.7',shine,1.8)
    d.line('M369 26 L385 26',top,1.5)
    d.end()
    d.path('M363 27.7 H378 L382 31 V48 L377.8 56.4 L366.7 57.4 L364 47Z',STEEL,INK,2.55)
    d.path('M369.6 29.2 H376 L378.8 32.4 V46.8 L375.5 53.1 L371.4 54.1Z',main)
    d.path('M367.1 29.3 H375.5 L377.5 31.9 H367.5Z',shine,a=.75)
    d.line('M368.2 33 L370.1 54',rim,1.6)
    d.line('M386 32 V45.5',black,1.55)
    d.end()

def martin(d, x, y, scale, color):
    """Small two-plane sand martin used on the receiver and art plates."""
    d.group(shift=f'translate({x} {y}) scale({scale})')
    d.path('M0 0 L10 2.5 L17 0 L11.2 5.1 L20 5.2 L10 8.1 L5 12 L6.6 7.6 L1.4 8.7 L6.1 5.1Z',color)
    d.end()

def downport(d,c):
    shine,top,main,dark,rim,black = c.steel
    d.group('lower-recess')
    # Short open silhouette with chamfered cheeks and a black cutout.
    outer = ('M209 50.7 H270 L265.4 60.5 L261.6 65.3 L258.8 74.5 H251.1 '
             'L249.5 67.5 H226.4 L225 74.5 H217.1 L214.3 64Z')
    d.path(outer,STEEL,INK,3.05)
    d.path('M218 55.1 H260 L257.7 61.1 L253.1 66.3 H222.7 L219 61.1Z',EMPTY,INK,1.5)
    d.path('M212 54.3 H220.5 L224.7 62.4 L223.7 72.8 H218.7 L217 63.5Z',main)
    d.path('M254.5 54.3 H265.2 L259 63.8 L257.6 72.8 H252.5 L251.9 63.2Z',main)
    d.path('M215 55.5 H220 L223.3 63.5 L222.4 71.7 L220.2 63.9Z',shine)
    d.path('M256.5 55.5 H262.3 L256.9 63.4 L254.7 71.8 L253.4 64Z',top)
    d.path('M223.2 56.4 H253.7 L250.6 59.2 H225.7Z',rim)
    d.line('M225.8 59.1 H249.7',dark,1.05)
    d.path('M224.5 66.8 L224.7 62.4 H251.8 L252.1 66.8Z',EMPTY)
    d.path('M229.5 53.1 H246.8 L238.2 60.8Z',c.accent)
    d.end()

def action(d,c):
    shine,top,main,dark,rim,black = c.steel
    d.group('metalwork')
    d.path('M158 30 L166 22 H187 L195 28 L191 33Z',STEEL,INK,2.4)
    d.path('M164 22 L167 10.4 L176.5 9.3 L181 13 V23Z',main,INK,2.85)
    d.path('M168.5 12 L176 11.1 L177.3 13.4 L168 14.9Z',shine)
    d.line('M172.1 16.1 V20.9',black,2.5)
    d.rect(161.8,20.2,22.7,5.4,1,STEEL,INK,1.8)
    d.line('M165 22.1 H181.8',top,1.2)
    # Thin steel spine and strong, uninterrupted heel.
    receiver = ('M143 43 Q154 29 165.8 26 H365 L367.5 46.7 H274.5 L268 55.5 '
                'H207.6 L202.8 52 H158.1 Q153.7 52 150 49Z')
    d.path(receiver,STEEL,INK,2.9)
    d.path('M153.1 41 L166.1 28.3 H360 L362.8 33 H162.9Z',top,a=.51)
    d.path('M154.6 45.4 H271 L266.8 54 H208 L203.3 50.2 H158.4Z',rim)
    d.line('M163 28.4 H364',shine,1.25,.85)
    d.line('M172 45.3 H271.5',top,1.4)
    d.line('M208.5 52 H265',black,1.25)
    d.path('M149 43 L160.5 32.4 L182 32.4 L179.5 48.4 H157.8Z',main,a=.87)
    d.line('M185.5 29.5 L182.3 46.1 L184.8 50',black,1.55)
    d.line('M186.6 30 L183.5 45.7',top,1)
    martin(d,162,35.5,.72,c.accent)
    # One wide inset and a burnished catch, no screw pattern.
    d.path('M195.5 33 H261 L256.5 41.5 H192.6 Q191.7 41.5 192.1 40.1Z',black,INK,1.55)
    d.line('M193 42.7 H256.2',top,1.1)
    d.path('M198.2 34.4 H232 L226.1 39.8 H196.3Z',dark)
    d.path('M203 32 H221.8 Q223.1 32 222.2 33.8 L218 39 H199.1 L201.1 34Z','url(#burnish)',LINE,1.55)
    d.line('M203.7 33.5 H220.4',DUST,.85,.8)
    d.line('M231.8 39.3 H251.7',main,1.2)
    d.line('M275.8 28.5 L272.7 42.3 L275.2 45.8',black,1.7)
    d.line('M277 29.6 L274.4 42',top,1.1)
    d.path('M279 43 H360 V45.4 H277Z',black)
    d.path('M276.4 29.6 H362.1 L362.8 32.1 H275.8Z',top)
    for x in (285,307,329):
        d.path(f'M{x} 34.7 h16.9 l-3.1 6.3 h-17Z',INK)
        d.line(f'M{x-2.7} 41.6 h16.4',top,1)
    d.path('M353 34 H358.6 V41 H350Z',dark)
    d.line('M359.7 28 V44',black,1.45)
    d.end()
    downport(d,c)


def magazine(d,c):
    shine,top,main,dark,rim,black = c.steel
    d.group('smoked-window',shift='translate(0 -1.75) scale(1 1.065)')
    # The opening is *not* painted on an opaque receiver. Only the ink,
    # endcaps and the little copper silhouettes occlude the scenery fully.
    shell = ('M186.4 21 V10.8 Q186.4 1.25 196.4 1.25 H355.7 Q361.3 1.25 364 7.2 '
             'L366 17 L363.5 24.8 H190Z')
    d.path(shell,'url(#lens)',a=.62)
    d.line(shell,INK,3.25)
    window = 'M205 4.1 H354 L358 9.7 V22.9 H205Z'
    d.clip('window-mask',window)
    d.group('brass-row',clip='window-mask')
    # Tilt the repeating signs inside the window only. No perspective transform.
    for i in range(18):
        x = 209.6 + 8.07*i
        d.group(shift=f'translate({x:.2f} 22.1) skewX(-12)')
        d.path('M-1.85 -10.3 V-12.7 Q-1.63 -14.9 0 -16.6 Q1.63 -14.9 1.85 -12.7 V-10.3Z',
               'url(#copper)','#402c21',.85)
        d.path('M-.98 -11.6 Q-1.18 -13.7 -.1 -15.54 L-.14 -11.6Z','#ffca87',a=.86)
        d.path('M-3 0 V-8.2 L-2.1 -9.58 V-11.15 H2.1 V-9.58 L3 -8.2 V0Z',
               'url(#brass)','#37271d',.85)
        d.path('M-2.5 -8 L-1.5 -9.24 H1.8 L2.55 -8Z','#ffe2a3',a=.82)
        d.line('M-2.75 -1.95 H2.75','#754326',.95)
        d.line('M-2.6 -.72 H2.5','#f1c473',.74)
        d.end()
    d.end()
    d.group('glass',clip='window-mask')
    d.rect(204,3.4,155,20,0,c.tint,a=.14)
    d.path('M203 3 H360 V5.2 H203Z','#dce5dd',a=.15)
    d.path('M203 17.7 H360 V24 H203Z','#171b21',a=.27)
    d.path('M225 3 H245 L232 22 H212Z M250 3 H256 L243 22 H237Z M307 3 H327 L314 22 H294Z',
           '#f4faf5',a=.24)
    d.line('M206.2 4.52 H352.3','#f3f2dd',.9,.78)
    d.line('M206 20.9 H357.5','#e8d1a6',.85,.52)
    d.end()
    d.line('M206 3.4 H354',rim,1.22)
    d.path('M184 22.9 H363.8 L368 26.6 H180.4Z',dark,INK,2.2)
    d.line('M204 24.7 H356',top,.98)
    d.path('M186.2 22.9 V11 Q186.2 1.1 196.2 1.1 H205 L208.4 6 L204.3 22.6Z',STEEL,INK,2.3)
    d.path('M188.3 10 Q189.1 3.6 196 3.6 H203.9 L204.8 5.7 H195Z',top)
    d.circle(195.9,13.7,6.15,rim,INK,1.35)
    d.circle(195.9,13.7,4.3,top)
    d.circle(195.9,13.7,2.6,black)
    d.path('M354.1 1.45 H357.4 Q362.6 1.45 364.7 7.4 L367.4 18.3 L364.5 24.2 H353.4 L356 8.8Z',STEEL,INK,2.25)
    d.line('M357.8 4.1 Q360.6 4 362.3 8 L364.1 15',top,1.55)
    d.path('M360.3 9.4 L363.3 20.7 H358Z',black)
    d.end()

def weapon(c):
    d = Drawing()
    colors(d,c)
    bow(d,c)
    furniture(d,c)
    nose(d,c)
    action(d,c)
    magazine(d,c)
    return d

def render(src, w, h, ss=5):
    png = resvg_py.svg_to_bytes(svg_string=src, width=w*ss, height=h*ss, skip_system_fonts=True)
    rgba = Image.open(io.BytesIO(png)).convert('RGBA')
    assert rgba.size == (w*ss,h*ss), (rgba.size, w*ss, h*ss)
    # Pillow uses premultiplied alpha internally for the reduction. A box
    # filter keeps the empty border truly transparent with no stray halos.
    return rgba.resize((w,h), Image.Resampling.BOX)

def export_art():
    (ROOT/'final').mkdir(exist_ok=True)
    (ROOT/'vector').mkdir(exist_ok=True)
    art=[]
    for c in FINISHES:
        name = 'SandMartin57_'+c.key
        d = weapon(c)
        svg = d.out(name)
        ElementTree.fromstring(svg)
        (ROOT/'vector'/(name+'.svg')).write_text(svg,encoding='utf-8',newline='\n')
        path = ROOT/'final'/(name+'.png')
        im = render(svg,512,512,8)
        im.save(path,compress_level=9)
        with Image.open(path) as disk:
            disk.load()
            assert disk.mode=='RGBA' and disk.size==(512,512)
            art.append((c,d,disk.copy()))
        print(name,im.getbbox())
    return art


# -------- The two art plates. All artwork comes from the same three masters.
# The small previews are instead taken from the *saved*, square PNGs.
PAPER = '#eeeee7'
INK_T = '#1a2529'
SUB = '#485553'
MUTED = '#52605e'
RULE = '#a3ada4'
VERMILION = '#b63f22'
ORANGE = '#d94e2b'
S = 2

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
        self.im=Image.new('RGB',(1600*S,1200*S),PAPER)
        self.pen=ImageDraw.Draw(self.im)
    def box(self,x,y,w,h,color):
        self.pen.rectangle((round(x*S),round(y*S),round((x+w)*S)-1,round((y+h)*S)-1),fill=color)
    def line(self,points,color=RULE,width=1):
        self.pen.line([(round(x*S),round(y*S)) for x,y in points],fill=color,width=round(width*S))
    def text(self,x,y,s,size,col=INK_T,face='cn',wt=550,anchor='l',tracking=0,stretch=100):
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
    def art(self,d,box,x,y,w,h):
        im=render(d.out('Sand Martin 57',box),round(w*S),round(h*S),2)
        self.im.paste(im,(round(x*S),round(y*S)),im)
    def mark(self,x,y,dx=1,dy=1,k=10,col=SUB):
        self.line([(x+dx*k,y),(x,y),(x,y+dy*k)],col,1.5)
    def heading(self,index,label):
        m=Drawing()
        martin(m,0,-Y,4.5,ORANGE)
        self.art(m,(0,0,90,54),64,47,90,54)
        self.text(178,74,'沙燕',63,INK_T,'cn',850,tracking=1.6)
        self.text(320,75,'57',73,INK_T,'latin',700,stretch=94)
        self.box(429,41,1.5,64,RULE)
        self.text(465,56,'SAND MARTIN',26,INK_T,'latin',700,tracking=3.2)
        self.text(465,94,'5.7 × 28 mm',20,SUB,'mono',520)
        self.text(618,94,'上置弹匣步枪',19,SUB,'cn',610,tracking=1)
        self.text(1264,54,'STARCCT   /   RIMWORLD',18,SUB,'latin',630,'r',1.8)
        self.text(1264,94,label,26,INK_T,'cn',730,'r',2)
        self.box(1299,41,1.5,64,RULE)
        self.text(1349,75,f'0{index}',58,VERMILION,'latin',700,stretch=95)
        self.text(1536,83,'/  02',27,SUB,'mono',500,'r')
        self.box(64,143,1472,2.5,INK_T)
    def foot(self,detail=False):
        self.box(64,1136,1472,2,INK_T)
        for iy in range(3):
            for ix in range(3):
                self.box(65+ix*7,1158+iy*7,7,7,SUB if (ix+iy)%2==0 else '#b7bcb1')
        self.text(103,1169,'512 × 512   /   RGBA',18,SUB,'mono',560)
        if detail:
            self.text(799,1169,'放大图由同一份矢量母稿直接渲染',18,SUB,'cn',520,'c',.5)
            self.text(1536,1169,'VECTOR DETAIL',17,SUB,'latin',690,'r',2.1)
        else:
            self.text(799,1169,'右侧为成品缩略图，请按原图尺寸查看',18,SUB,'cn',520,'c',.5)
            self.text(1536,1169,'90°   /   正交侧视',18,SUB,'cn',600,'r',1.4)
    def finish(self):
        return self.im.resize((1600,1200),LANCZOS)

def measure(p,x0,x1,y,caption,gap):
    mid=(x0+x1)/2
    for left,right in ((x0,mid-gap/2),(mid+gap/2,x1)):
        p.line([(left,y),(right,y)],VERMILION,1.25)
    for x in (x0,x1):
        p.line([(x,y-6),(x,y+6)],VERMILION,1.5)
    p.text(mid,y,caption,19,VERMILION,'cn',640,'c',.15)

def variant(p,cy,c):
    x=1190
    p.text(x,cy-104,c.key[:2],23,VERMILION,'mono',670)
    p.text(x+49,cy-104,c.name,34,INK_T,'cn',780)
    p.text(1535,cy-101,c.en,19,SUB,'latin',685,'r',1.8,93)
    p.text(x,cy-53,c.caption,19,SUB,'cn',530)
    for i,col in enumerate((c.stock[2],c.steel[2],c.steel[5],c.accent)):
        p.box(1431+i*27,cy-63,23,19,col)
    # The square source canvas is preserved. Its original transparent
    # padding blends with the proof field. No redraw at small resolutions.
    p.box(x,cy-10,346,141,'#c9cec6')
    p.box(1392,cy+8,1,106,'#a4afa6')
    for cx,n in [(1291,128),(1464,64)]:
        p.text(cx,cy+99,str(n)+' px',17,SUB,'mono',620,'c')
        for s in (-1,1):
            tx=cx+s*(n/2+8)
            p.line([(tx,cy+38),(tx,cy+56)],'#929f98',1.25)

def showcase(art):
    p=Plate()
    p.heading(1,'配色总览')
    p.line([(1152,145),(1152,1136)],RULE,1.25)
    for yy in (475,805):
        p.line([(64,yy),(1536,yy)],RULE,1.2)
    for i,(c,d,_) in enumerate(art):
        cy=310+i*330
        variant(p,cy,c)
        # Uniform 2.2x enlargement, with extra clear space beyond the contour.
        p.art(d,(11,201.5,490,110),53,cy-121,1078,242)
    xx=lambda x:64+(x-16)*2.2
    measure(p,xx(184.75),xx(368.5),176,'上置半透明弹匣  ·  38%',238)
    p.text(92,224,'一体式托颈',20,VERMILION,'cn',640,tracking=.8)
    p.line([(209,224),(265,224),(xx(123),291)],VERMILION,1.5)
    p.box(xx(123)-3,288,6,6,VERMILION)
    port=xx(238)
    p.line([(port,365),(port,416),(port+32,438),(port+76,438)],VERMILION,1.5)
    p.box(port-3,362,6,6,VERMILION)
    p.text(port+89,438,'下抛壳导槽',20,VERMILION,'cn',640,tracking=.8)
    measure(p,64,1120,1104,'主体全长  480 px  ·  100%',267)
    p.foot()
    plate=p.finish()
    for i,(_,_,im) in enumerate(art):
        for cx,n in ((1291,128),(1464,64)):
            thumb=im.resize((n,n),LANCZOS)
            plate.paste(thumb,(cx-n//2,357+i*330-n//2),thumb)
    plate.save(ROOT/'showcase.png',compress_level=9)


def detail_title(p,x,y,w,index,title,c,mag):
    p.text(x,y,f'{index:02}',23,VERMILION,'mono',680)
    p.text(x+47,y,title,29,INK_T,'cn',760)
    p.text(x+w,y+1,f'{c.en}   /   {mag}×',19,SUB,'latin',650,'r',1.6)

def pane(p,d,box,x,y,z,color):
    w,h=round(box[2]*z),round(box[3]*z)
    p.box(x,y,w,h,color)
    # A quiet grid behind the transparent areas makes the actual alpha visible.
    for i in range(1,w//44+1):
        px=x+w/2+(i-(w//44+1)/2)*44
        p.line([(px,y),(px,y+h-1)],'#c0c6be',.7)
    for i in range(1,h//44+1):
        py=y+h/2+(i-(h//44+1)/2)*44
        p.line([(x,py),(x+w-1,py)],'#c0c6be',.7)
    p.art(d,box,x,y,w,h)

def details(art):
    p=Plate()
    p.heading(2,'局部特写')
    walnut,wd,_=art[0]
    olive,od,_=art[1]
    graphite,gd,_=art[2]
    detail_title(p,65,185,1470,1,'上置半透明弹匣',olive,7)
    pane(p,od,(171,Y-11,210,45),65,221,7,'#ced3ca')
    p.text(65,569,'透过烟色匣壁，可以看见横排的黄铜色弹壳和红铜色弹尖。',19,SUB,'cn',530)
    p.line([(65,606),(1535,606)],RULE,1.25)
    detail_title(p,65,647,870,2,'一体式托颈与扳机护圈',walnut,6)
    detail_title(p,967,647,568,3,'下抛壳导槽',graphite,8)
    pane(p,wd,(62.5,Y+24.5,145,65),65,685,6,'#d0d3c9')
    pane(p,gd,(203,Y+32,71,48.75),967,685,8,'#cdd2ca')
    p.text(65,1104,'胡桃木托在颈部平滑收窄，扳机护圈紧贴下沿。',19,SUB,'cn',530)
    p.text(967,1104,'两侧亮边勾出短槽，橙色倒三角指向开口。',19,SUB,'cn',530)
    p.foot(True)
    p.finish().save(ROOT/'details.png',compress_level=9)


def verify(art):
    """Check the exported files, including holes and the composited previews."""
    reference=None
    with Image.open(ROOT/'showcase.png') as plate, Image.open(ROOT/'details.png') as close:
        assert plate.size==close.size==(1600,1200)
        close.verify()
        for i,(c,_,im) in enumerate(art):
            a=im.getchannel('A')
            bounds=a.getbbox()
            assert bounds == (16,204,496,309), bounds
            assert a.getextrema()==(0,255)
            mask=a.point(lambda u:255 if u>=128 else 0)
            assert mask.getbbox()==(16,205,496,308)
            if reference is None:
                reference=mask.tobytes()
            assert mask.tobytes()==reference
            # One silhouette, one clear opening inside the guard, no stray islands.
            probe=mask.crop((10,195,502,317))
            ImageDraw.floodfill(probe,(0,0),64)
            ImageDraw.floodfill(probe,(180-10,279-195),96)
            ImageDraw.floodfill(probe,(100-10,270-195),192)
            assert set(probe.getdata() if not hasattr(probe,'get_flattened_data')
                       else probe.get_flattened_data())=={64,96,192}
            assert a.getpixel((180,279))==0 and a.getpixel((238,280))==0
            window=a.crop((209,211,352,227))
            lo,hi=window.getextrema()
            assert 0<lo<210 and hi==255
            translucent=sum(window.histogram()[1:250])
            assert translucent>800
            for cx,n in ((1291,128),(1464,64)):
                thumb=im.resize((n,n),LANCZOS)
                sample=Image.new('RGB',(n,n),'#c9cec6')
                sample.paste(thumb,(0,0),thumb)
                cy=357+i*330
                # Ignore the labels and registration marks outside the silhouette.
                box=(cx-n//2,cy-19,cx+n//2,cy+19)
                expected=sample.crop((0,n//2-19,n,n//2+19))
                assert plate.crop(box).tobytes()==expected.tobytes()
            print(f'OK {c.key} | one silhouette, clear bow | window alpha {lo}..{hi}, '
                  f'{translucent} translucent pixels | 128 and 64 px match disk PNG')

def main():
    art=export_art()
    showcase(art)
    details(art)
    verify(art)

if __name__=='__main__':
    main()

