"""Astra v2 | Zhuhai exhibition sprite study. Orthographic 2D artwork.

    python -B generate_smart_rifle_astra.py                 # art, boards and two-run check
    python -B generate_smart_rifle_astra.py --textures-only # fully independent of reference files
    python -B generate_smart_rifle_astra.py --frames DIR --cslr4 PNG --neon DIR

Needs Python 3.11+, numpy, opencv-python and Pillow. Outputs stay beside this
file. No Internet, mod installation, input image tracing or asset compositing
is involved in generating the three sprites. Only the boards read references.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import platform
import subprocess
import sys
import tempfile
from functools import lru_cache
from pathlib import Path

import cv2
import numpy as np
import PIL
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent
FRAMES = Path(r"G:\dev\zhuhai-airshow-refs\frames")
CSLR = Path(r"G:\dev\starcct\Textures\Things\Item\Equipment\WeaponRanged\CSLR4.png")
NEON = ROOT.parent / "smart_rifle_neon" / "final"
NEON_NAMES = {"Sand":"SmartRifle_SandShow.png", "Iron":"SmartRifle_TacticalBlack.png",
              "Olive":"SmartRifle_FieldCamo.png"}
HELD = "03_nextgen_smart_rifle_handheld_scale.png"
BOOTH = "04_smart_rifles_booth_overview.png"
NEAR = "smart_rifle_cctv_0095s.png"
STYLES = {
    "Sand":  ("展会沙黄", "DUNE",      "#b79260"),
    "Iron":  ("哑光黑铁", "GRAPHITE",  "#586470"),
    "Olive": ("军绿数码", "WOODLAND",  "#737e55"),
}
NAMES = {key: f"SmartRifle_Astra_{key}.png" for key in STYLES}
SIZE, SS = 512, 8
# All paths below use final 512 px canvas coordinates. No per-axis scaling.
CROP = 136
H, W = (SIZE-2*CROP)*SS, SIZE*SS
OUTER, WINDOW = 4.2, 2.05
cv2.setNumThreads(1)
cv2.ocl.setUseOpenCL(False)

# Albedo and illumination are separate until rasterisation. Neutral materials
# keep their colour across liveries. Black is reserved for the alpha contour.
COLOURS = dict(
    void="000000", rubber="2c3037", edge="3c414a", core="393f49",
    inlay="292d37", slate="4a535f", steel="7b858e", recess="252a34",
    glass="177cc6", pool="193b61",
)
FINISH = {
    "Sand":  dict(shell="dccfb9", inset="b69264", bevel="cbb99f", dark="786855", well="90775b"),
    "Iron":  dict(shell="656e79", inset="393f49", bevel="555e69", dark="313640", well="404956"),
    "Olive": dict(shell="8b906e", inset="566147", bevel="78805e", dark="404936", well="4d563e"),
}
INK = {m: n for n, m in enumerate([*COLOURS, *FINISH["Sand"]])}
SKINS = {"shell", "inset", "bevel"}


def colour(hexcode):
    return tuple(bytes.fromhex(hexcode.lstrip("#")))


def rect(x0, y0, x1, y1, r=0):
    """Polygonal soft corners, also used for rounded slots."""
    return soft([(x0,y0), (x1,y0), (x1,y1), (x0,y1)], r)


def soft(p, r=0):
    v = np.asarray(p, np.float64)
    if not r:
        return v
    left = np.roll(v,1,0) - v
    right = np.roll(v,-1,0) - v
    def tangent(d):
        length = np.maximum(np.linalg.norm(d,axis=1), 1e-6)
        return (v + d*np.minimum(r/length, .499)[:,None])[:,None,:]
    t = np.linspace(0.,1.,10)[None,:,None]
    return ((1-t)**2*tangent(left) + 2*t*(1-t)*v[:,None,:] + t*t*tangent(right)).reshape((-1,2))


def disk(x, y, radius):
    t = np.linspace(0, 2*np.pi, 48, endpoint=False)
    return np.column_stack((x + radius*np.cos(t), y + radius*np.sin(t)))


@lru_cache(maxsize=768)
def path(description):
    """Compact absolute paths. Unmarked coordinate pairs are line vertices."""
    tokens = iter(description.split())
    out = []
    for op in tokens:
        if op in ("Q","C"):
            degree = 2 if op=="Q" else 3
            pts = [np.array(out[-1])] + [np.array((float(next(tokens)),float(next(tokens)))) for _ in range(degree)]
            for t in np.linspace(0,1,25)[1:]:
                out.append(sum(math.comb(degree,i)*(1-t)**(degree-i)*t**i*p for i,p in enumerate(pts)))
        else:
            out.append((float(op),float(next(tokens))))
    return np.asarray(out)


def transform(p):
    arr = path(p) if isinstance(p,str) else np.asarray(p)
    return (arr - (0,CROP))*SS - .5


def patch(points, width=0, closed=False, offset=(0,0), spread=0):
    """Draw only the tile touched by this shape. Coverage is binary at 8x."""
    v = transform(points) + np.array(offset)*SS
    pen = int(round(width*SS))
    pad = int((pen+1)/2 + spread*SS*3 + 2)
    x,y = np.maximum(np.floor(v.min(axis=0)).astype(int)-pad, 0)
    x1,y1 = np.minimum(np.ceil(v.max(axis=0)).astype(int)+pad+1, (W,H))
    buf = np.zeros((y1-y,x1-x),np.uint8)
    poly = np.rint(v-(x,y)).astype(np.int32)
    if pen:
        cv2.polylines(buf,[poly],closed,255,pen,cv2.LINE_8)
    else:
        cv2.fillPoly(buf,[poly],255)
    return np.s_[y:y1,x:x1], buf


class Art:
    def __init__(self):
        self.material = np.zeros((H,W),np.uint8)
        self.light = np.ones((H,W),np.float32)

    def face(self, p, paint, lux=1., r=0, axis=0):
        if r:
            p = soft(path(p) if isinstance(p,str) else p, r)
        area, mask = patch(p)
        inside = mask>0
        self.material[area][inside] = INK[paint]
        if np.isscalar(lux):
            self.light[area][inside] = lux
        else:
            end = mask.shape[axis]-1
            t = np.clip((np.arange(end+1)-2)/max(end-4,1),0,1)
            vals = np.interp(t,np.linspace(0,1,len(lux)),lux).astype('f')
            np.copyto(self.light[area],vals[:,None] if axis==0 else vals[None,:],where=inside)

    def shade(self, p, k):
        area, mask = patch(p)
        self.light[area][mask>0] *= k

    def seam(self,p,w=1.35,k=.80,loop=False):
        area, mask = patch(p,width=w,closed=loop)
        self.light[area][mask>0] *= k

    def shadow(self,p,drop=2.5,blur=2,depth=.24,dx=0):
        # Broad contact shade, drawn before the occluding shape.
        area, mask = patch(p,offset=(dx,drop),spread=blur)
        h,w = mask.shape
        low = cv2.resize(mask, (max(w//SS,1),max(h//SS,1)), interpolation=cv2.INTER_AREA)
        low = cv2.GaussianBlur(low,(0,0),max(blur,.45))
        self.light[area] *= 1. - (depth/255.)*cv2.resize(low,(w,h),interpolation=cv2.INTER_LINEAR)

    def pixels(self, style):
        pal = COLOURS | FINISH[style]
        lookup = np.array([colour(pal[m]) for m in INK],np.float32)
        ids = self.material
        # These are intentionally large, sparse, hand-composed clusters, with
        # no miniature salt-and-pepper camo. They share the face light field.
        fabric = np.zeros_like(ids)
        if style=="Olive":
            for level, polygons in enumerate(CAMO,1):
                for polygon in polygons:
                    cv2.fillPoly(fabric,[np.rint(transform(polygon)).astype(np.int32)],level)
        # Palette lookup includes camo in albedo, before ambient shading.
        tables = np.array([lookup.copy() for _ in range(4)])
        for i, tint in enumerate(("374630","cbbf8b","686d50"),1):
            for mat in SKINS:
                z = INK[mat]
                weight = .56 if mat=="shell" else .36
                tables[i,z] = (1.-weight)*lookup[z] + weight*np.array(colour(tint))
        rng = np.random.default_rng(260612)
        grain = rng.standard_normal((H*2//SS,W*2//SS),dtype=np.float32)
        grain = cv2.resize(grain,(W,H),interpolation=cv2.INTER_LINEAR)
        rgb = np.empty((*ids.shape,3),np.uint8)
        for c in range(3):
            tone = tables[fabric,ids,c]*self.light
            tone += grain*1.35
            rgb[:,:,c] = np.clip(tone+.5,0,255).astype('uint8')
        rgb[ids==0] = 0
        glass_finish(rgb)
        return rgb

    def coverage(self):
        # Only the perimeter of real openings gets a contour. Section joins
        # never contribute to this pass, so overlapping shapes cannot double it.
        outside = (self.material==0).astype('uint8')
        labels, regions, stats, _ = cv2.connectedComponentsWithStats(outside)
        holes = np.zeros_like(outside)
        for region in range(1,labels):
            if region!=regions[0,0] and stats[region,cv2.CC_STAT_AREA]>SS*SS*16:
                holes[regions==region] = 1
        d = cv2.distanceTransform(outside, cv2.DIST_L2, cv2.DIST_MASK_PRECISE)
        radius = OUTER*SS - holes*((OUTER-WINDOW)*SS)
        cover = np.where(d <= radius,255,0).astype('uint8')
        # A single stroke must not pool where two concave corners meet.
        # Give only the tiny rounded corners a local return colour.
        inside = cv2.distanceTransform(cover, cv2.DIST_L2, cv2.DIST_MASK_PRECISE)
        pockets = (outside>0) & (inside>radius+.75)
        yy,xx = np.nonzero(pockets)
        u,v = xx/SS, yy/SS+CROP
        # Give each corner a consistent value, including at high magnification.
        conditions = [v<174, u>391, (u<166)&(v>298), v>280]
        paints = [INK[m] for m in ("rubber","slate","core","bevel")]
        self.material[yy,xx] = np.select(conditions,paints,default=INK["bevel"])
        self.light[yy,xx] = np.select(conditions,[.85,.74,.80,.71],default=.88)
        return cover


def downsample(rgb, cover, zoom=1):
    # True area integration, including the coloured side of the black rim.
    dim = (SIZE*zoom,(SIZE-2*CROP)*zoom)
    band = cv2.resize(rgb,dim,interpolation=cv2.INTER_AREA)
    a = cv2.resize(cover,dim,interpolation=cv2.INTER_AREA)
    band[a<255] = (0,0,0)
    out = np.zeros((SIZE*zoom,SIZE*zoom,4),np.uint8)
    out[CROP*zoom:-CROP*zoom] = np.dstack((band,a))
    return Image.fromarray(out)


def lower(a):
    """An open gap to the left of the grip and a closed window to its right."""
    f, shade, line = a.face, a.shade, a.seam
    # Recessed graphite block. Keep the lighter rib faces visible at sprite scale.
    f("101 281 155 282 158 306 Q 159 318 163 334 164 338 110 345 Q 105 320 101 281",
      "core",(.69,.82,1.02,1.1,.94))
    f("103 294 109 294 115 340 109 342","slate",(.62,.91,.75))
    f("110 293 143 296 147 328 143 333 119 337 114 333","inlay",(.78,.97,1.09),r=3)
    f("113 295 140 297 144 326 141 330 121 333 117 330","core",(.79,1.03,1.08),r=2.6)
    f("145 299 157 301 159 316 163 335 151 337","slate",(.62,.96,1.05,.91))
    line("145 301 148 320 151 335",1.3,.68)
    for i in range(4):
        x,y = 148.8+1.04*i,308+6.1*i
        f([(x,y),(x+8.9,y-.9),(x+9.4,y+1.96),(x+.32,y+2.96)],"inlay",(.81,1.12),r=.69)
        f([(x+.4,y+2.96),(x+9.4,y+1.96),(x+9.6,y+3.1),(x+.65,y+4.05)],"steel",.86,r=.38)
    foot = "108 339 111 337 129 335 131 336 151 333 152 331.6 162 330.4 165 332 166 338 163 339.6 117 345.5 109 345.5"
    a.shadow(foot,-1,1.8,.24)
    f(foot,"rubber",(1.,1.29,.99,.82),r=1.1)
    f("108 339 111 337 129 335 131 336 151 333 152 331.6 162 330.4 165 332 165 335 114 342 108.8 342",
      "edge",(.93,1.13,.94),r=1.2)
    line("130 335.5 131 338.5 152 335.5 151 333",1.0,.7)
    shade("98 278 158 289 160 308 147 307 103 299",.71)

    # The sweep starts well forward of the graphite block. Broad, broken
    # two-tone panels keep the angle legible when the canvas is just 64 px.
    grip = ("213 249 258 249 251 267 226 319 225 325 Q 225 329 221 328.6 "
            "Q 205 328 190 322 Q 185 320 188 315 212 267 Q 215 259 213 249")
    f(grip,"shell",(.78,1.02,1.,.92))
    f("214 252 223 255 216 272 193 319 187 318 210 271 213 261","bevel",(.76,.94,.86),r=2.2)
    f("224 251 257 251 246 276.5 216 269.5","inset",(.8,1.07,.99),r=2.5)
    f("217 284 230 284 241 289 228 315 225 321 216 320 206 315 206 310","inset",(1.,1.045,.91),r=3.3)
    shade("236 280 247 279 226 322 223 328 216 324",.86)
    f("187.5 316 194 318 215 324 225 324 224 328.6 217 328.6 204 326 190 322 187 320",
      "bevel",(.98,.76),r=1.8)
    line("194 323 196 318 203 320.5 201 325",1.1,.8)
    f("207 288 211 281 217 281 209 298 204 297.2","edge",(.89,1.11,.87),r=1.3)

    # A very short curved silhouette inside the narrower opening.
    f("254 254 270 254 Q 261.5 263 267 270 269 272 265 273 Q 257 271 256 265 255 260",
      "recess",(.78,1.24,.9),r=.9)
    f("262 257 268 257 Q 261 265 268 271 265 272 Q 258 269 262 257","slate",(.73,1.14,.89))
    guard = ("229 273 246 277 Q 253 282 260 282 283 282 Q 286 282 287 279 295 253 "
             "307 253 296 288 Q 295 291 291 291 250 291 Q 241 290 234 287")
    a.shadow(guard,2.4,1.75,.17)
    f(guard,"shell",(.78,1.,1.04,.94))
    f("301 255 307 255 296 288 293 291 285 291 291 284","bevel",(.83,.93,.81),r=1.7)
    f("233 283 249 287 292 287 296 285 294 291 247 291 234 287","bevel",(.93,.76),r=1.5)
    f("281 287 283 282 288 282 286 287","edge",(.97,1.25),r=.8)


def stock(a):
    f, shade, line = a.face, a.shade, a.seam
    # Vertical heel and two restrained breaks in the rear panel.
    f("19.5 218 Q 19.5 214 26 211 39 211 39 292.5 25 292.5 Q 19.5 292 19.5 287",
      "rubber",(1.31,1.04,1.,.76))
    f("19.5 218 25 216 25 286 19.5 287","edge",(1.,.91,.89,.74))
    f("20 216 27 211 38 211 31 216","slate",(1.02,.85),r=1)
    f(rect(24.3,222,27,283,1),"inlay",(.93,.81))
    casing = "29 219 Q 29 215 34 210 126 210 135 231 117 292.5 33 292.5 Q 29 292.5 29 286"
    f(casing,"shell",(1.08,1.,.97,.94,.9))
    f("29 219 34 210 125 210 114 219","shell",(1.16,1.065),r=1.1)
    f("29 219 34 219 34 284 38 292.5 31 292 29 288","bevel",(.98,.91,.78),r=1.5)
    f("29 284 105 284 102 292.5 33 292.5 29 289","bevel",(.91,.77),r=1.6)
    # Colour seams and a recessed field. Only the perimeter is inked black.
    line("40 228 55 228 60 223 88 223 88 240 60 240 55 235 40 235",1.25,.75)
    f("55 228 60 224 87 224 87 239 60 239 55 235","bevel",(.89,1.07,.92),r=1.1)
    line("55 229 55 235",1.1)
    f(disk(42.5,231.5,4.4),"well",(.72,1.23))
    f(disk(42.5,231.5,3.1),"core",(.76,1.14))
    f("46 255 52 248 72 248 76 252 76 265 72 267 63 256","bevel",(.84,1.01),r=1.75)
    line("46 255 52 248 72 248 76 252 76 265 72 267",1.15,.78)
    line("68 248 62 256 50 256",1.15)
    line("62 256 70 268",1.14)
    f(rect(37,259,65,272,2.7),"bevel",(.65,1.14))
    f(rect(39,260,63,271,1.5),"edge",(1.24,.89))
    f(rect(41,261,61.5,269.5,1.2),"inlay",1.09)
    line("45 284 44 281 41 281 44 275 47 274 74 274 78 277 78 281 81 284 81 290",1.15,.8)
    line("45 281 78 281",1.15)
    shade("45 282 78 282 80 284 45 284",1.045)

    # Facets around the lower opening. The last facet returns to a straight
    # vertical boundary, so the gap retains its shape after downsampling.
    well = ("88 241 150 237 179 251 Q 171 255 171 263 171 299 Q 171 305 165 305 "
            "148 305 96 294 88 290")
    a.shadow(well,drop=1.5,blur=1.8,depth=.26,dx=-1.7)
    f(well,"shell",(.94,1.02,1.,.97,.9))
    f("140 243 164 247 156 260 156 293 161 304 147 304 141 295","shell",(.89,.99,1.),r=2)
    f("157 247 178 251 Q 171 256 171 263 171 300 167 304 160 304 155 296 155 259",
      "bevel",(.8,.95,1.035,.99,.91),r=1.8)
    f("167 256 172 255 171 301 167 304 165 298","bevel",(.71,.91,.87),r=1)
    f("88 288 97 289 150 300 163 300 171 298 170 304 165 305 148 305 96 294 88 291",
      "bevel",(.97,.74),r=1.8)
    f("99 289 127 295 129 301 97 294","inset",.93,r=.8)
    f("93 251 114 251 119 256 119 262 103 280 93 280","inset",(.89,1.06,.96),r=2.5)
    f("110 287 112 282 126 266 129 265 128 290 126 291","inset",(1.03,.91),r=1.7)
    f("147 255 139 255 Q 133 255 133 262 133 281 139 291 147 291","inset",(.95,1.04,.89),r=1.5)
    line("111 278 122 265",1.25,.78)
    line("88 289 88 252 Q 88 247 94 247 145 247 159 250",1.26,.79)


def nose(a):
    """Pure lateral projection. All long edges share one horizontal axis."""
    f, line = a.face, a.seam
    # A quiet matte roll across the narrow, straight section at y=234.
    f(rect(381,226.5,434,241.5,.6),"steel",(.61,.96,1.06,.92,.71,.48))
    f(rect(393,225,401,243,.8),"slate",(.82,1.24,.98,.61))
    f(rect(399,225.8,401.6,242.2,.4),"steel",(.76,1.06,1.,.61))
    line("401.7 227 401.7 241",.92,.7)
    f(rect(416,225.5,424,242.5,.9),"slate",(.89,1.37,.98,.65))
    line("416 227 416 241",1,.78)

    # The silhouette ends on a single vertical cut. The small details are
    # recessed into its side, with no visible return or end-on opening.
    cap = "420.5 226 429 219 484 219 492.5 225.5 492.5 242.5 484 249 429 249 420.5 242"
    a.shadow(cap,drop=0,dx=-2,blur=1.9,depth=.29)
    f(cap,"shell",(1.07,1.,.96,.88),r=1.25)
    f("420.5 226 429 219 433 219 428 226 428 242 434 249 429 249 420.5 242",
      "bevel",(.98,1.09,.94,.76),r=1)
    f("420.5 226 429 219 484 219 492.5 225.5 492.5 226","shell",(1.18,1.09),r=.9)
    f("435 219 478 219 474 228 470 230 444 230 439 227.5","inset",(1.13,.98,.88),r=.85)
    f("435 219 478 219 475.5 224.5 437.5 224.5","inset",1.16,r=.55)
    line("438.5 226 440 228 444 230 470 230 473.5 228",1.04,.74)
    f("420.5 242 492.5 242 492.5 242.5 484 249 429 249","bevel",(.98,.8),r=.78)
    f("428.5 245.5 488 245.5 484 249 429 249 424.5 245.5","bevel",(.92,.78),r=.72)
    f("438 235 475 235 477.5 237 476 240 438 240 436 238","dark",(.73,1.16),r=1.1)
    f(rect(438,235.5,475.8,238.8,1.3),"core",(.72,1.22))


def upper(a):
    f, shade, line = a.face, a.shade, a.seam
    # Parallel top and bottom boundaries. A pair of chamfers breaks the
    # forward corners without showing an end plane.
    body = ("83 218 147 210 383 210 394 220.5 394 247.5 383 258 203 258 "
            "195 257.5 148 248 87 247")
    a.shadow(body,drop=3.3,blur=3,depth=.29)
    f(body,"shell",(1.105,1.02,.98,.93),r=1.55)
    f("88 242 140 242 160 248 281 248 293 258 203 258 195 257.5 148 248 87 247",
      "bevel",(.99,.79),r=1.1)
    f("158 248 288 248 294 258 203 258 194 257 162 250","bevel",(.95,.84),r=1.3)
    f("276 248 287 244 367 244 377 248 393.5 248 383 258 289 258","bevel",(.95,.77),r=1.2)
    f("378 210 383 210 394 220.5 394 247.5 383 258 376 258 386 247 386 221",
      "bevel",(1.16,1.,.97,.92,.83),r=.94)
    f("283 244 363 244 367 246.5 374.5 255 288 255 278 249","inset",(.99,.88,.77),r=1.6)
    f("279 249 284 244 363 244 369 249","inset",1.02,r=1.2)
    line("286 255 373 255",1.1,.84)

    # A broad top highlight, a single kink in the crease and three honey
    # coloured recesses carry most of the visual rhythm of the long shell.
    f("84 217 147 210 383 210 394 220.5 384 222 149 222 80 221","shell",(1.17,1.055),r=1)
    f("144 210 383 210 388.5 215 145 215","shell",1.155,r=.8)
    f("153 222 239 222 227 234 158 234","bevel",1.015,r=1.2)
    line("158 233.7 227 233.7 239 222 380 222 385 220",1.37,.765)
    line("185 222 238 222",1.26,.76)
    line("155 248 162.5 240.5 270 240.5 279 249.5",1.4,.78)
    f("145 218 153 218 161 232 161 235 152 247 144 247","inset",(.97,.81),r=1.2)
    f(rect(210,243.2,243,246.3,1.2),"edge",(.89,1.34))
    f(rect(311,224.5,353,227.85,1.4),"edge",(.82,1.31))
    for x,y in [(216,228),(251,229)]:
        f(disk(x,y,3.5),"bevel",(.66,1.17))
        f(disk(x,y,2.45),"edge",(.67,1.12))
    vents = [soft([(270,230.5),(298,230.5),(298,239),(277,239),(270,233.4)],1.4),
             rect(307,230.5,336,239,2.3),rect(345,230.5,374,239,2.3)]
    for port in vents:
        f(port,"inset",(.66,.93,1.03,1.04))
        line(port,.73,.89,loop=True)
    f("148 211.5 180 211.5 187 221 185 224 156 224","bevel",(1.1,1.02,.94),r=1.4)
    line("152 216 156 224 185 224 187 221",1.18,.83)

    # The recessed side panel has a light lip. No black stroke inside the art.
    frame = "83 221 87 218 147 218 152 222 152 242.5 148 247 86 247 83 244"
    a.shadow(frame,drop=2.1,blur=1.5,depth=.24,dx=1)
    f(frame,"bevel",(1.06,1.02,.97,.78),r=1.5)
    f("85 221 89 218 146 218 150 221 150 241 146 244 85 244","shell",(1.105,1.,.92),r=1.35)
    f("89 224 92 221 144 221 147 224 147 239 144 242 90 242","bevel",(.76,1.09),r=1.9)
    f(rect(91,222.7,145,240.5,2.35),"recess",(.74,1.07))
    f("97 223.4 143 223.4 144.5 225 144.5 232.9 98 232.9","core",(.62,1.11),r=1.4)
    f("96 234 144.5 234 144.5 238.8 143 240.4 97 240.4","slate",(1.12,.88),r=.7)
    f("91 225 93 222.8 101 222.8 98 231 98 240 91 240","edge",(.9,.66,.88),r=1.6)
    line("93 241.5 143 241.5",1.0,.8)
    line("119 235 119 239.5",.95,.8)

    # A thin contrasting plate with an angular lift at its leading edge.
    f("139 211 153 207 172 207 172 214 155 214 147 218","dark",(.78,.51,.89))
    cheek = "36 212 38 206 42 204 149 204 165 209 156 210 146 216 53 216 50 218 47 216 38 216"
    a.shadow(cheek,drop=2.1,blur=1.96,depth=.27)
    f(cheek,"inset",(1.18,1.1,1.,.84),r=1.55)
    f("37 209 42 204 149 204 162 208 150 209 42 209","inset",1.17,r=1.4)
    shade("143 214 151 210 159 209 153 216 147 217",.87)


# Narrow parallel-sided cut in the shroud. The slant is in the image plane.
GLINT = "321.7 180.7 328.6 180.7 325.3 205.9 318.4 205.9"


def optic(a):
    f, line = a.face, a.seam
    seat = "166 203 191 201 287 201 298 210 290 216 178 216 166 211"
    a.shadow(seat,drop=2,blur=2,depth=.32)
    f(seat,"well",(.73,1.05,.87),r=1.65)
    f("171 210 295 210 288 214 179 214","inset",(.83,.71),r=1.35)

    shroud = ("164 207 172 181 179 175 193 171 300 171 329 177 331 179 326.6 205 "
              "322 210 166 210")
    a.shadow(shroud,drop=2.1,blur=2.5,depth=.2)
    f(shroud,"shell",(1.115,1.055,1.,.965,.86),r=1.75)
    f("164 207 172 181 180 175 184 175 175 202 171 209 166 210","bevel",(1.09,.99,.92),r=1.1)
    f("172 181 179 175 193 171 300 171 329 177 330 179 298 179 186 179",
      "shell",(1.16,1.09),r=1.15)
    f("257 201 319 201 324 208 321 210 258 210","bevel",(.98,.78),r=1.4)
    f("303 179 319 179 315 202 309 202","shell",(1.11,1.01,.94),r=1.1)

    # Stepped lateral armour skirt. Keep the broad flat colour uninterrupted.
    cover = ("162 207 165 201 194 201 207 184 272 184 279 189 286 204 "
             "282 209 263 209 258 213 169 213")
    a.shadow(cover,drop=1.65,blur=1.4,depth=.22)
    f(cover,"inset",(1.075,1.01,.97,.92),r=1.7)
    f("194 201 207 184 272 184 276 187.6 210 187.6 199 201","inset",1.115,r=1.2)
    f("272 184 279 189 286 204 282 208 278 202 275 188","inset",(1.03,.9,.84),r=1.)
    f("162 207 165 201 195 201 200 203 285 203 282 208 263 208 258 213 169 213",
      "inset",(1.01,.93,.91),r=1.3)
    line("168 211.6 256.5 211.6 261 207.4 282 207.4",1.28,.77)
    f("258 213 263 209 282 209 278 213","inset",(.88,.78),r=.7)
    f(rect(183,204,206,207.3,1.4),"recess",(.7,1.19))
    f("299 186.5 302.5 186.5 305.3 199 301.8 199","edge",(.85,1.18),r=1.2)
    # Matte strip set into the top bevel. All three raised keys share a line.
    f("213 172 222 168 276 168 286 173.5 282 175 219 175","rubber",(1.29,1.04,.81),r=1.2)
    for x in (222,241,260):
        f(rect(x,166.5,x+17.5,173.6,1.25),"core",(1.49,1.13,.78))
        f(rect(x+.5,166.5,x+17,168.8,.65),"slate",1.12)

    # The only blue area is this sliver, bounded above and below by the hood.
    f("317 179 331 179 326.6 205 322 210 312 210 313 204","bevel",(.97,.95,.84,.78),r=.8)
    f("319.5 179 331 179 326.6 205 324.6 207.1 315.4 207.1","recess",(.72,1.08,.91),r=.7)
    f("320.7 180 329.6 180 325.8 206.1 317.1 206.1","pool",(.82,1.09,.78))
    f(GLINT,"glass")
    f("316 177 329 177 331 179 330.7 180.1 318 180.1","shell",(1.08,.95),r=.54)
    f("313 207 325.3 207 322 210 312 210","bevel",(.91,.75),r=.58)


def glass_finish(rgb):
    """Cold film edge. A clipped reflection travels across the narrow strip."""
    area, mask = patch(GLINT)
    yy, xx = np.mgrid[area].astype(np.float32)
    v = ((yy+.5)/SS+CROP-180.7)/25.2
    u = ((xx+.5)/SS-321.7+3.3*v)/6.9
    curve = np.array([[10,58,125],[9,109,198],[9,154,239],[32,180,252],[10,131,234],[8,77,167]])
    t = np.clip(v+.09*u,0,1)
    data = np.stack([np.interp(t,[0,.16,.45,.67,.87,1],col) for col in curve.T],-1)
    sky = np.clip((v+.17*u-.23)*50,0,1)*np.clip((.39-v-.17*u)*52,0,1)
    data += sky[...,None]*[32,53,50]
    data += np.exp(-((u-.84)/.092)**2)[...,None]*[25,46,41]
    data *= (1-.28*np.clip((.22-u)*5.,0,1))[...,None]
    rgb[area][mask>0] = np.uint8(np.clip(data[mask>0],0,255))


# Connected, stepped colour fields. Cut them at material boundaries before
# applying the face lighting so a speck of camouflage never crosses onto metal.
CAMO = [
    [
        "28 222 52 222 52 230 65 230 65 244 55 244 55 251 40 251 40 242 28 242",
        "92 200 129 200 129 207 141 207 141 217 120 217 120 224 107 224 107 213 92 213",
        "121 254 151 254 151 264 163 264 163 279 141 279 141 273 131 273 131 265 121 265",
        "75 268 88 268 88 275 109 275 109 290 97 290 97 296 73 296 73 284 59 284 59 276 75 276",
        "192 292 217 292 217 297 224 297 224 313 210 313 210 308 192 308",
        "190 169 228 169 228 178 245 178 245 188 223 188 223 197 199 197 199 191 183 191 183 182 190 182",
        "167 218 191 218 191 224 206 224 206 238 188 238 188 245 174 245 174 251 151 251 151 233 167 233",
        "244 237 267 237 267 231 282 231 282 244 296 244 296 250 281 250 281 266 258 266 258 252 244 252",
        "294 192 320 192 320 204 343 204 343 218 335 218 335 229 316 229 316 218 294 218",
        "357 234 378 234 378 241 396 241 396 251 366 251 366 245 357 245",
        "426 218 448 218 448 225 460 225 460 232 442 232 442 239 426 239"
    ],[
        "55 203 76 203 76 209 88 209 88 216 71 216 71 222 58 222 58 213 55 213",
        "132 230 144 230 144 236 162 236 162 248 148 248 148 251 132 251",
        "42 257 62 257 62 264 82 264 82 274 73 274 73 267 42 267",
        "114 284 131 284 131 279 141 279 141 295 130 295 130 303 114 303",
        "222 265 238 265 238 275 250 275 250 287 232 287 232 281 222 281",
        "187 230 206 230 206 223 222 223 222 234 210 234 210 241 198 241 198 235 187 235",
        "251 174 278 174 278 184 268 184 268 191 251 191",
        "272 220 294 220 294 224 305 224 305 235 288 235 288 228 272 228",
        "321 240 343 240 343 245 356 245 356 254 333 254 333 249 321 249",
        "463 228 482 228 482 237 472 237 472 244 463 244"
    ],[
        "92 242 118 242 118 250 128 250 128 258 110 258 110 254 92 254",
        "46 270 68 270 68 275 77 275 77 283 60 283 60 277 46 277",
        "145 278 170 278 170 289 158 289 158 284 145 284",
        "212 199 238 199 238 194 250 194 250 211 226 211 226 205 212 205",
        "218 244 231 244 231 255 223 255 223 265 206 265 206 251 218 251",
        "250 212 263 212 263 219 276 219 276 225 261 225 261 234 250 234",
        "346 212 371 212 371 220 380 220 380 229 361 229 361 221 346 221"
    ],
]


def build():
    a = Art()
    lower(a)
    stock(a)
    nose(a)
    upper(a)
    optic(a)
    cover = a.coverage()
    for key in STYLES:
        rgb = a.pixels(key)
        yield key, downsample(rgb,cover), downsample(rgb,cover,4)




# Presentation ---------------------------------------------------------------
PAPER, PLATE, RULE = "#f7f6f2", "#e7e9e9", "#cacfd0"
INK_TEXT, MUTED, BLUE, NIGHT = "#1b242e", "#55636e", "#165db2", "#202933"
BOARD_FILES = ("Astra_Showcase.png", "Astra_Details.png", "Astra_SideBySide.png",
               "Astra_v1_vs_v2_Ortho.png", "Astra_v2_vs_Neon_v3_PK.png")


@lru_cache(maxsize=100)
def font(which, size):
    # Use a consistent set on Windows. Common open fonts are fallbacks for
    # generating the comparison sheets on an alternate machine.
    candidates = {
        "zh": ["msyh.ttc", "Deng.ttf", "NotoSansCJK-Regular.ttc"],
        "heavy": ["msyhbd.ttc", "Dengb.ttf", "NotoSansCJK-Bold.ttc"],
        "title": ["arialbd.ttf", "DejaVuSans-Bold.ttf"],
        "mono": ["consola.ttf", "DejaVuSansMono.ttf"],
        "bold": ["consolab.ttf", "DejaVuSansMono-Bold.ttf"],
    }[which]
    for name in candidates:
        for folder in [Path(os.environ.get("WINDIR","C:/Windows"))/"Fonts",
                       Path("/usr/share/fonts/opentype/noto"),
                       Path("/usr/share/fonts/truetype/dejavu")]:
            p = folder/name
            if p.is_file():
                return ImageFont.truetype(str(p),size)
    raise FileNotFoundError(f"Install a font from {candidates} to generate boards, or use --textures-only.")


def label(im, x, y, msg, size=18, style="mono", fill=INK_TEXT, align="l"):
    d = ImageDraw.Draw(im)
    d.text((x,y),msg,fill=fill,font=font(style,size),anchor=align+"m")


def box(im,x,y,w,h,colour):
    ImageDraw.Draw(im).rectangle((x,y,x+w-1,y+h-1), fill=colour)


def brand(im, title, eng, num, subline):
    w, _ = im.size
    d = ImageDraw.Draw(im)
    # Original split chevron mark.
    x,y = 56,40
    d.polygon([(x,y+26),(x+14,y),(x+24,y),(x+10,y+26)],BLUE)
    d.polygon([(x+16,y+26),(x+25,y+9),(x+34,y+26)],INK_TEXT)
    label(im,104,54,"ASTRA",24,"title")
    box(im,205,44,1,19,"#9ea6ac")
    label(im,227,54,"ZHUHAI    /    RIMWORLD",17,"bold",MUTED)
    label(im,w-56,54,f"V2     /     SPRITE STUDY     {num:02d} / {len(BOARD_FILES):02d}",17,"bold",BLUE,"r")
    label(im,54,109,title,43,"heavy")
    tw=ImageDraw.Draw(im).textlength(title,font=font("heavy",43))
    label(im,int(tw)+81,116,eng,20,"bold",BLUE)
    label(im,w-56,114,subline,18,"zh",MUTED,"r")
    box(im,56,153,w-112,2,INK_TEXT)


def earth(w,h):
    """Hand-set soil colours and seeded, low-frequency variation. Original
    simulated map ground, with no game texture or game screenshot required."""
    rng = np.random.default_rng(431)
    z = np.zeros((h,w),np.float32)
    for size,amt in [(92,4.), (29,2.8),(11,1.7),(4,1.3),(1,.65)]:
        m = rng.standard_normal((h//size+2,w//size+2),dtype=np.float32)
        z += cv2.resize(m,(w,h),interpolation=cv2.INTER_CUBIC)*amt
    for _ in range(w*h//1850):
        x,y = rng.integers(0,[w,h])
        size = int(rng.integers(3,13))
        pts = np.int32([(x-size//2,y),(x,y-2),(x+size//2,y-1),(x+size//3,y+2),(x-2,y+3)])
        cv2.fillPoly(z,[pts],float(rng.choice([-9,-6,-5,5,8])))
    bkg = np.array([107,91,72])+z[...,None]*np.array([1.,.95,.83])
    return Image.fromarray(np.uint8(np.clip(bkg,0,255)))


def center(im, sprite, x, y, size=None):
    if size and sprite.width!=size:
        sprite = sprite.resize((size,size),Image.Resampling.LANCZOS)
    im.paste(sprite,(x-sprite.width//2,y-sprite.height//2),sprite)


def swatches(im, key, x, y):
    for j,c in enumerate(["shell","inset","rubber","glass"]):
        val = (COLOURS | FINISH[key])[c]
        box(im,x+31*j,y,28,14,"#"+val)


def dimensions(sprite):
    x0, y0, x1, y1 = sprite.getbbox()
    return x1-x0, y1-y0


def profile_text(sprite):
    w,h = dimensions(sprite)
    return f"{w} × {h} px    /    {w/h:.2f} : 1"


def ticks(im, sprite, x, y, color="#8997a0", gap=7, length=10):
    """Small marks *outside* the visible extent. No drawing over the PNG."""
    x0,y0,x1,y1 = sprite.getbbox()
    x,y = x-sprite.width//2,y-sprite.height//2
    for u,sx in [(x+x0-gap,1),(x+x1+gap-1,-1)]:
        for v,sy in [(y+y0-gap,1),(y+y1+gap-1,-1)]:
            box(im,u if sx==1 else u-length+1,v,length,1,color)
            box(im,u,v if sy==1 else v-length+1,1,length,color)


def showcase(images,large):
    im = Image.new("RGB",(1880,1510),PAPER)
    brand(im,"无托智能步枪","ASTRA v2",1,"正交侧视     /     512 × 512 像素     /     透明底 RGBA")
    # Lead illustration. The lower grid uses the PNGs at their true sizes.
    box(im,56,181,1312,536,"#dee4e6")
    for x in range(72,1368,32):
        for y in range(193,716,32):
            box(im,x,y,2,2,"#ccd3d5")
    hero = large["Sand"].resize((1280,1280),Image.Resampling.LANCZOS)
    center(im,hero,712,449)
    ticks(im,hero,712,449,"#798b94",14,18)
    box(im,1380,181,444,536,NIGHT)
    label(im,1418,228,"01    /    DUNE                         2.5×",15,"bold","#afc6dc")
    label(im,1416,282,"展会沙黄",36,"heavy",PAPER)
    swatches(im,"Sand",1418,326)
    w,h = dimensions(images["Sand"])
    for i,(n,value) in enumerate([("可见轮廓",f"{w} × {h} px"),("宽高比",f"{w/h:.2f} : 1"),
                                 ("外描边",f"{OUTER:.1f} px"),("绘制采样",f"{SS} × {SS}")]):
        y = 393+i*74
        box(im,1418,y,368,1,"#475665")
        label(im,1418,y+35,n,19,"zh","#bfccd6")
        label(im,1786,y+35,value,23,"bold",PAPER,"r")

    for x,name in [(56,"配色"),(244,"浅色界面"),(808,"泥地模拟")]:
        label(im,x,758,name,19,"heavy")
    for x in (388,952):
        label(im,x,758,"1 : 1",17,"bold",MUTED,"r")
    samples = [(1464,144),(1619,96),(1752,64)]
    for cx,size in samples:
        label(im,cx,758,f"{size} px",18,"bold",MUTED,"m")
    soil = earth(1004,222)
    for i,(key,(name,english,accent)) in enumerate(STYLES.items()):
        y = 786+i*234
        pic = images[key]
        if i:
            box(im,56,y-7,160,1,RULE)
        label(im,56,y+40,f"0{i+1}",27,"title",accent)
        label(im,55,y+85,name,25,"heavy")
        label(im,56,y+120,english,17,"bold",MUTED)
        swatches(im,key,56,y+164)
        box(im,244,y,552,222,PLATE)
        im.paste(soil.crop((0,0,552,222)),(808,y))
        center(im,pic,520,y+111)
        center(im,pic,1084,y+111)
        box(im,1372,y,452,111,PLATE)
        im.paste(soil.crop((552,111,1004,222)),(1372,y+111))
        for cx,size in samples:
            center(im,pic,cx,y+55,size)
            center(im,pic,cx,y+166,size)
    return im


def region(source, centre, width, height, zoom):
    # Round the crop dimensions once. Both revisions must have the same zoom.
    k = source.width / SIZE
    cx,cy = centre
    x,y = cx*k,cy*k
    w,h = round(width*k/zoom),round(height*k/zoom)
    left,top = round(x-w/2),round(y-h/2)
    bounds = (left,top,left+w,top+h)
    return source.crop(bounds).resize((width,height),Image.Resampling.LANCZOS)


def detail_sheet(large):
    im = Image.new("RGB",(1880,1804),PAPER)
    brand(im,"局部放大","DETAILS",2,"正交侧视     /     三色并排     /     矢量原稿放大 3 倍")
    starts = [56,654,1252]
    for x, (key, (name,eng,accent)) in zip(starts,STYLES.items()):
        box(im,x,183,9,22,accent)
        label(im,x+23,193,name,22,"heavy")
        label(im,x+552,194,eng,17,"bold",MUTED,"r")
    panels = [
        ("装甲罩与蓝膜窄边","OPTIC",(247,195),246),
        ("水平前段与切角","FRONT",(408,234),212),
        ("后部折面与横肋","REAR",(86,275),494),
        ("握把与护圈留白","GRIP",(237,289),312),
    ]
    y = 226
    for n, (title,eng,point,h) in enumerate(panels):
        box(im,56,y,1768,1,RULE)
        label(im,56,y+28,f"0{n+1}",17,"bold",BLUE)
        label(im,98,y+27,title,19,"heavy")
        label(im,1824,y+28,eng,17,"bold",MUTED,"r")
        y += 54
        for x,key in zip(starts,STYLES):
            box(im,x,y,572,h,PLATE)
            tile = region(large[key],point,572,h,3)
            im.paste(tile,(x,y),tile)
        y += h+18
    return im


def reference_sheet(near,held,booth,large,original):
    """Separate unregistered photo crops. The near-side frame is incomplete."""
    im = Image.new("RGB",(1536,1556),PAPER)
    brand(im,"多角度参考","FIELD FRAMES",3,"原帧局部     /     保留拍摄角度     /     贴图水平朝右")
    label(im,56,190,"01",18,"bold",BLUE)
    label(im,100,189,"实持近侧视",21,"heavy")
    label(im,1480,190,"0095s   /   画面右侧截断，手部有遮挡",18,"zh",MUTED,"r")
    # The dominant near-side crop retains the native camera tilt. Frames 03
    # and 04 show the colour blocking in opposing three-quarter views.
    sample = near.crop((640,300,1280,600)).resize((992,465),Image.Resampling.LANCZOS)
    im.paste(sample,(56,220))
    box(im,1060,220,420,465,NIGHT)
    label(im,1090,268,"实拍中的透视",25,"heavy",PAPER)
    for j,t in enumerate(["近侧视画面能看清后部拼色、","上盖折线和握把旁的留白。","前端超出画面，不能直接量取","完整轮廓的宽高比。"]):
        label(im,1090,328+35*j,t,19,"zh","#d2dde6")
    box(im,1090,479,360,1,"#49586a")
    for j,t in enumerate(["下方两帧有明显的透视缩短。","侧视贴图保留亮暗层次，将蓝色","收在前缘，取消面向观者的端面。"]):
        label(im,1090,526+35*j,t,19,"zh","#d2dde6")
    for x,pic,extent,title,tag in [
        (56,held,(635,230,1115,482),"实持斜视","FRAME 03"),
        (774,booth,(920,300,1280,489),"展台概览","FRAME 04")]:
        label(im,x,718,title,20,"heavy")
        label(im,x+706,718,tag,17,"bold",MUTED,"r")
        im.paste(pic.crop(extent).resize((706,371),Image.Resampling.LANCZOS),(x,746))
    label(im,56,1151,"02",18,"bold",BLUE)
    label(im,100,1150,"沙黄版正交侧视",21,"heavy")
    label(im,1480,1151,"ASTRA v2    /    1.5×",18,"bold",MUTED,"r")
    box(im,56,1181,1424,320,PLATE)
    art = large.resize((768,768),Image.Resampling.LANCZOS)
    center(im,art,768,1341)
    ticks(im,art,768,1341)
    label(im,93,1341,"90°",31,"bold",BLUE)
    label(im,1444,1341,profile_text(original),17,"bold",MUTED,"r")
    label(im,56,1528,"实拍来源    央视军事    /    哔哩哔哩    BV12okkzpEnJ",17,"zh",MUTED)
    label(im,1480,1529,"0095s   01:35       03   01:52       04   00:08",16,"bold",MUTED,"r")
    return im


def compare_header(im,x,y,title,sprite,accent):
    box(im,x,y+1,7,21,accent)
    label(im,x+21,y+12,title,22,"heavy")
    label(im,x+696,y+12,profile_text(sprite),18,"bold",accent,"r")


def ortho_sheet(old,new,ling,cslr):
    """Use the original PNGs without fitting to bounding rectangles."""
    im = Image.new("RGB",(1524,1180),PAPER)
    brand(im,"侧视重绘","ASTRA v1   /   v2",4,"四张原图均按 1∶1 显示     /     角标标出非透明区域")
    for x,pic,head,c in [(56,old,"Astra v1   ·   旧版斜视",MUTED),
                         (772,new,"Astra v2   ·   正交侧视",BLUE)]:
        compare_header(im,x,180,head,pic,c)
        box(im,x,217,696,334,PLATE)
        center(im,pic,x+348,384)
        ticks(im,pic,x+348,384,c)
    # Match crop sizes between revisions. This is an enlargement of the
    # exported sprite itself so older work needs no vector reconstruction.
    for x,pic,point,fore in [(56,old,(267,149),(428.5,210)),(772,new,(247,192),(428.5,234))]:
        for dx,centre,w,caption in [(0,point,380,"智能瞄具"),(394,fore,302,"前端轮廓")]:
            label(im,x+dx,581,caption,18,"heavy")
            label(im,x+dx+w,582,"2×",17,"bold",MUTED,"r")
            box(im,x+dx,605,w,196,"#dce1e3")
            tile = region(pic,centre,w,196,2)
            im.paste(tile,(x+dx,605),tile)
    box(im,56,827,1412,1,RULE)
    for x,pic,head in [(56,ling,"LingxingBR   ·   凌星"),(772,cslr,"CSLR4")]:
        compare_header(im,x,849,head,pic,MUTED)
        box(im,x,887,696,236,PLATE)
        center(im,pic,x+348,1005)
        ticks(im,pic,x+348,1005)
    label(im,56,1150,"局部按相同倍率放大，两版各自居中。",16,"zh",MUTED)
    label(im,1468,1150,"512 × 512    /    RGBA",16,"bold",MUTED,"r")
    return im


def pk_sheet(ours,theirs):
    """Paired A/B panels share an identical backdrop and sampling kernel."""
    im = Image.new("RGB",(1524,1748),PAPER)
    brand(im,"三色同框","ASTRA v2   /   NEON v3",5,"上排为浅色界面，下排为模拟泥地     /     同一比例")
    base = earth(696,222)
    for i,(key,(name,eng,accent)) in enumerate(STYLES.items()):
        y = 164+506*i
        for x,pic,version,ink in [(56,ours[key],"Astra v2",BLUE),(772,theirs[key],"Neon v3",MUTED)]:
            box(im,x,y+16,7,22,accent)
            label(im,x+21,y+27,version,22,"title",ink)
            label(im,x+156,y+26,name,20,"heavy")
            label(im,x+696,y+27,profile_text(pic),17,"bold",MUTED,"r")
            for j in range(2):
                yy = y+53+226*j
                if j:
                    im.paste(base,(x,yy))
                else:
                    box(im,x,yy,696,222,PLATE)
                color = "#ede5d9" if j else MUTED
                rule = "#95816b" if j else "#c6cdcd"
                box(im,x+548,yy+15,1,192,rule)
                center(im,pic,x+274,yy+111)
                for size,mid in [(96,69),(64,168)]:
                    label(im,x+622,yy+mid-36,f"{size} px",15,"bold",color,"m")
                    center(im,pic,x+622,yy+mid,size)
    box(im,56,1701,1412,1,RULE)
    label(im,56,1722,"左侧大图按原始像素显示，右侧缩略图按完整透明画布等比缩小。",16,"zh",MUTED)
    label(im,1468,1722,"512  /  96  /  64 px     ·     LANCZOS",16,"bold",MUTED,"r")
    return im


def inputs(args):
    paths = {
        "near":args.frames.parent/"candidates"/NEAR,
        "held":args.frames/HELD, "booth":args.frames/BOOTH,
        "v1":ROOT/"v1"/"final"/NAMES["Sand"],
        "ling":args.cslr4.with_name("LingxingBR.png"), "cslr":args.cslr4,
    }
    paths.update({k:args.neon/n for k,n in NEON_NAMES.items()})
    return paths


def reference_hashes(args):
    if args.textures_only:
        return {}
    return {f"{key}/{p.name}":sha(p.read_bytes()) for key,p in inputs(args).items()}


def boards(pics,large,args,where):
    assets = {}
    for key,src in inputs(args).items():
        with Image.open(src) as file:
            if key in ("near","held","booth"):
                assets[key] = file.convert("RGB")
            else:
                require(file.size==(SIZE,SIZE) and file.mode=="RGBA",f"Invalid comparison PNG {src}")
                assets[key] = file.copy()
    require(dimensions(assets["v1"])==(487,285),"Expected the archived Astra v1 PNG")
    canvases = [
        showcase(pics,large),
        detail_sheet(large),
        reference_sheet(assets["near"],assets["held"],assets["booth"],large["Sand"],pics["Sand"]),
        ortho_sheet(assets["v1"],pics["Sand"],assets["ling"],assets["cslr"]),
        pk_sheet(pics,assets),
    ]
    for im,name in zip(canvases,BOARD_FILES,strict=True):
        im.save(where/name,compress_level=7)


# Validation -----------------------------------------------------------------
def sha(data):
    return hashlib.sha256(data).hexdigest()


def require(test, message):
    if not test:
        raise RuntimeError(message)


def digest_json(data):
    return (json.dumps(data,ensure_ascii=False,indent=2,allow_nan=False)+"\n").encode("utf-8")


def inspect_texture(png):
    """Inspect the saved PNG, not the array that was passed to the encoder."""
    with Image.open(png) as src:
        require(src.format=="PNG" and src.mode=="RGBA" and src.size==(SIZE,SIZE),
                f"Invalid PNG header in {png.name}")
        pixels = np.array(src)
        bbox = list(src.getbbox())
        scale_test = {}
        for n in (144,96,64):
            thumb = np.asarray(src.resize((n,n),Image.Resampling.LANCZOS))
            # Check a saturated blue patch in the intended region of the icon.
            f = n / SIZE
            patch = thumb[int(175*f):round(208*f),int(312*f):round(334*f)].astype(int)
            blue = ((patch[:,:,2]-patch[:,:,0] >= 65) & (patch[:,:,2]>=120)
                    & (patch[:,:,3]>=200))
            scale_test[str(n)] = int(blue.sum())
    rgb, a = pixels[:,:,:3], pixels[:,:,3]
    opaque = (a==255)
    partial = (a>0) & (a<255)
    nonblack = np.any(rgb!=0,axis=-1)
    distance = cv2.distanceTransform(opaque.astype('uint8'),cv2.DIST_L2,cv2.DIST_MASK_PRECISE)
    def cc(mask):
        return int(cv2.connectedComponents(np.uint8(mask),connectivity=8)[0]-1)
    alpha_any, alpha_128, alpha_full = [cc(a>=value) for value in (1,128,255)]
    bg, _, stats, _ = cv2.connectedComponentsWithStats(np.uint8(a==0),connectivity=8)
    holes = stats[2:,:].astype(int).tolist()
    bw,bh = bbox[2]-bbox[0],bbox[3]-bbox[1]
    # A dark internal mark is illegal even close to a contour. Check reachability
    # from transparency through zero RGB, plus the depth of the contour itself.
    _, black_cc = cv2.connectedComponents(np.uint8(~nonblack),connectivity=8)
    interior = ~nonblack & ~np.isin(black_cc,np.unique(black_cc[a==0]))
    # Test entire spans, including partial alpha at their upper and lower edges.
    spans = ((342,380),(406,413),(433,480))
    axes = {}
    for lo,hi in spans:
        x = (lo+hi)//2
        require(np.all(a[:,lo:hi]==a[:,x,None]),f"Profile tapers between x={lo} and x={hi-1}")
        ys = np.flatnonzero(a[:,x])
        require(ys.size>0 and np.all(np.diff(ys)==1),f"Broken profile at x={x}")
        axes[str(x)] = (int(ys.min())+int(ys.max())+1)/2
    glint = pixels[175:208,312:334,:].astype(int)
    blue = (glint[:,:,2]-glint[:,:,0]>=65)&(glint[:,:,2]>=120)&(glint[:,:,3]>=200)
    max_blue_width = int(blue.sum(axis=1).max())
    gap = int(np.count_nonzero(a[275,171:207]==0))
    result = {
        "size":[SIZE,SIZE], "mode":"RGBA", "direction":"+x", "sha256":sha(png.read_bytes()),
        "alpha_sha256":sha(a.tobytes()),
        "bbox_xyxy_exclusive":bbox, "bbox_wh":[bw,bh], "aspect_ratio":round(bw/bh,6),
        "parallel_alpha_spans_x_exclusive":spans,
        "front_center_y_by_column":axes, "clear_gap_px_at_y275":gap,
        "trans_rgb_nonzero":int(np.count_nonzero(nonblack & (a==0))),
        "semi_nonblack":int(np.count_nonzero(nonblack & partial)),
        "semi_px":int(partial.sum()), "opaque_px":int(opaque.sum()),
        "cc_alpha_gt_0":alpha_any, "cc_alpha_ge_128":alpha_128, "cc_alpha_eq_255":alpha_full,
        "transparent_regions":int(bg-1),
        "cutouts_xywh_area":holes,
        "deep_black_interior_px":int(np.count_nonzero((distance>OUTER)&~nonblack)),
        "isolated_pure_black_px":int(interior.sum()),
        "max_black_depth_px":float(distance[~nonblack].max()),
        "max_blue_width_px":max_blue_width,
        "lens_blue_pixels_by_canvas_px":scale_test,
    }
    require(all(result[k]==0 for k in ("trans_rgb_nonzero","semi_nonblack","deep_black_interior_px",
                                       "isolated_pure_black_px")),
            f"Colour contamination or pure-black seam in {png.name}")
    require(alpha_any==alpha_128==alpha_full==1 and bg==3 and len(holes)==1 and holes[0][4]>150,
            f"Unexpected island, pinhole or missing cutout in {png.name}")
    require(2.45<=bw/bh<=2.65 and gap>=20 and len(set(axes.values()))==1,
            f"Unexpected aspect, gap or horizontal alignment in {png.name}")
    require(1<=max_blue_width<=8,f"Oversize or absent blue edge on {png.name}")
    require(np.any(partial) and min(bbox[:2])>=8 and max(bbox[2:])<=SIZE-8,
            f"No antialiasing or insufficient margin in {png.name}")
    require(min(scale_test.values())>=3, f"Lost the blue accent on {png.name}")
    result["passed"] = True
    return result


def inspect_set(where):
    textures = {name:inspect_texture(where/"final"/name) for name in NAMES.values()}
    require(len({v["alpha_sha256"] for v in textures.values()})==1,"Liveries have different contours")
    require(len({v["sha256"] for v in textures.values()})==3,"Duplicated finish")
    return {
        "revision":"Astra v2", "all_passed":True, "shared_alpha":True, "ssaa_per_axis":SS,
        "nominal_external_outline_px":OUTER, "nominal_cutout_outline_px":WINDOW,
        "notes":[
            "All coordinates are texture pixels. The bounding box excludes the high endpoints.",
            "8-connected. One enclosed window. The broad gap below the body opens to the outside.",
            "Black must touch transparency via black pixels and remain within the 4.2 px outline.",
            "Aspect target 2.45 to 2.65. Three parallel spans must have the same vertical midpoint.",
            "Blue check uses the optical crop after full-canvas Lanczos scaling. B-R >= 65, B >= 120, A >= 200.",
            "Scale and terrain previews are offline composites, not captures from the game.",
        ],
        "textures":textures,
    }


def render(where, args):
    where.mkdir()
    out = where/"final"
    out.mkdir()
    pics, large = {}, {}
    for key,art,detail in build():
        dest = out/NAMES[key]
        art.save(dest,format="PNG",compress_level=9,optimize=False)
        with Image.open(dest) as saved:
            pics[key] = saved.copy()
        large[key] = detail
    (where/"texture_metrics.json").write_bytes(digest_json(inspect_set(where)))
    if not args.textures_only:
        boards(pics,large,args,where)


def generate_verified(args):
    """Two fresh interpreters and disjoint, initially empty staging trees.
    Publish only if both passes have valid metrics AND identical file bytes."""
    files = ["final/"+name for name in NAMES.values()] + ["texture_metrics.json"]
    if not args.textures_only:
        files += list(BOARD_FILES)
    args_for_child = (["--textures-only"] if args.textures_only else
                      ["--frames",str(args.frames.resolve()),"--cslr4",str(args.cslr4.resolve()),
                       "--neon",str(args.neon.resolve())])
    report = {
        "python":platform.python_version(), "numpy":np.__version__, "pillow":PIL.__version__,
        "opencv":cv2.__version__, "generator_sha256":sha(Path(__file__).read_bytes()),
        "two_fresh_python_processes":True,"python_hash_seeds":[137,917],
        "method":"Compare PNG and JSON files byte for byte and compare SHA-256 digests.",
        "reference_sha256":reference_hashes(args),
        "files":{},
    }
    with tempfile.TemporaryDirectory(prefix=".astra-proof-",dir=ROOT) as temp:
        work = Path(temp).resolve()
        require(work.parent==ROOT, "Staging directory escaped the output folder")
        first,second = work/"A",work/"B"
        for path,seed in zip((first,second),report["python_hash_seeds"]):
            print("Rendering pass",path.name,flush=True)
            subprocess.run([sys.executable,"-B",str(Path(__file__).resolve()),"--_render",str(path),
                            *args_for_child],check=True,cwd=ROOT,
                           env={**os.environ,"PYTHONHASHSEED":str(seed)})
        for name in files:
            one, two = (first/name).read_bytes(),(second/name).read_bytes()
            a,b = sha(one),sha(two)
            report["files"][name] = {"run1_sha256":a,"run2_sha256":b,"bytes":len(one),
                                     "byte_identical":one==two,"sha256_equal":a==b}
            require(one==two and a==b,f"Determinism failure on {name}")
        require(report["reference_sha256"]==reference_hashes(args),
                "A comparison source changed between renders")
        final = ROOT/"final"
        require(final.resolve().parent==ROOT,"Invalid final output path")
        final.mkdir(exist_ok=True)
        for name in files:
            (first/name).replace(ROOT/name)
            require(sha((ROOT/name).read_bytes())==report["files"][name]["run1_sha256"],
                    f"Final write verification failed for {name}")
        require(digest_json(inspect_set(ROOT))==(ROOT/"texture_metrics.json").read_bytes(),
                "Final metrics differ from previously verified bytes")
        report["all_byte_identical"] = True
        report["all_sha256_equal"] = True
        (ROOT/"determinism_report.json").write_bytes(digest_json(report))
    print(f"Verified {len(files)} files in {ROOT}",flush=True)


def main():
    cli = argparse.ArgumentParser(description=__doc__,formatter_class=argparse.RawDescriptionHelpFormatter)
    cli.add_argument("--frames",type=Path,default=FRAMES,help="Frames 03/04 with a sibling candidates folder")
    cli.add_argument("--cslr4",type=Path,default=CSLR,help="Comparison PNG alongside LingxingBR.png")
    cli.add_argument("--neon",type=Path,default=NEON,help="Read-only Neon v3 final folder")
    cli.add_argument("--textures-only",action="store_true",help="Generate and verify sprites without boards")
    cli.add_argument("--_render",type=Path,help=argparse.SUPPRESS)
    args = cli.parse_args()
    if args._render is not None:
        dest = args._render.resolve()
        require(dest.parent.parent==ROOT and dest.parent.name.startswith(".astra-proof-")
                and dest.name in {"A","B"},"Invalid staging path")
        render(dest,args)
        return
    if not args.textures_only:
        for p in inputs(args).values():
            if not p.is_file():
                cli.error(f"Missing comparison image {p}. Check reference paths or use --textures-only.")
    generate_verified(args)


if __name__=="__main__":
    main()
