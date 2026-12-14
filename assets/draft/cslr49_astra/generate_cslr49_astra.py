"""CS/LR49  |  v2. Two orthographic icons, three matte finishes.

All artwork is defined programmatically. The two comparison plates additionally
read the previous PNGs and the local DMS reference library in full mode.

Python 3.11+, Pillow, numpy, opencv-python. No source images or fonts needed
for the textures. Only the presentation boards load outside assets.

    python -B generate_cslr49_astra.py
    python -B generate_cslr49_astra.py --textures-only

All coordinates in the vector artwork are picture coordinates of frame 04,
including for the freely illustrated parts. No physical units or perspective.
"""
from __future__ import annotations

import argparse
from functools import lru_cache
import hashlib
import json
import math
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys
import tempfile

import cv2
import numpy as np
import PIL
from PIL import Image, ImageDraw, ImageFont

SCRIPT = Path(__file__).resolve()
ROOT = SCRIPT.parent
REFS = ROOT.parent / "cslr49_refs"
ORTHO = "04_cslr49_cad_side_ortho_short_scope.png"
BENCH = Path(r"G:\dev\starcct\Textures\Things\Item\Equipment\WeaponRanged\CSLR4.png")
DMS_ROOT = Path(r"G:\dev\starcct\ref")
DMS_BASE = Path("DMS-Core/1.7/Textures/Things")
DMS_TILES = (
    ("单兵步枪", "Weapons/DMS_AssaultRifle.png"),
    ("战斗步枪", "Weapons/DMS_BattleRifle.png"),
    ("精确射手步枪", "Weapons/DMS_MarksmanRifle.png"),
    ("狙击步枪", "Style/DMS_Weapons/SniperRifle.png"),
    ("反器材步枪", "Weapons/DMS_AntiMaterialRifle.png"),
    ("重机枪", "Weapons/DMS_HeavyMachineGun.png"),
    ("轻机枪", "Weapons/DMS_LightMachineGun.png"),
)
SCOPES = ("LongScope", "ShortScope")
STYLES = {
    "TacticalBlack": ("战术黑铁", "GRAPHITE", "4b4e51"),
    "OliveTactical": ("橄榄军绿", "OLIVE", "737853"),
    "DesertTan":     ("荒漠沙色", "SAND", "a68a63"),
}
NAMES = {(v, k):f"CSLR49_Astra_{v}_{k}.png" for v in SCOPES for k in STYLES}
BOARDS = ("CSLR49_Showcase.png", "CSLR49_Details.png", "CSLR49_Ortho.png",
          "CSLR49_v1_vs_v2_DMS.png", "CSLR49_DMS_Lineup.png")
N, SS, TRIM = 512, 8, 144
S = 472 / 1550
ORIGIN = np.array([793, 446.5])
CENTRE = np.array([256, 256-TRIM])
H, W = (N-2*TRIM)*SS, N*SS
RIM, CUT = 3.875, 1.375
# Registration in picture pixels. The outer black contour is excluded.
LEG = 84.2
PIVOT = np.array([364.3, (772-ORIGIN[1])*S + N/2 - LEG])
TURN = np.array([[0., 1.], [-1., 0.]])  # from +Y to +X in screen coordinates
cv2.setNumThreads(1)
cv2.ocl.setUseOpenCL(False)

# Four large value groups on graphite, with a small cool bias. Pigments share
# the same value hierarchy and carry over only to the painted panels.
METAL = {
    "air":"000000", "pit":"191b1e", "inset":"242629", "joint":"2d2f32",
    "rubber":"383a3d", "hard":"434649", "iron":"505356", "grey":"666a6d",
    "steel":"777d80", "ink":"a4a8a5", "smoke":"28393f", "glass":"486d7c",
    "edge":"60757a", "dial":"55585b",
}
FINISH = {
    "TacticalBlack":dict(coat="4b4e51", crown="66696c", base="404346", low="34373a",
                         plane="595d60", bed="222529", trim="6d7174", mark="afb3b1"),
    "OliveTactical":dict(coat="737853", crown="8e926a", base="5b6043", low="444a35",
                         plane="7d835c", bed="303527", trim="9da078", mark="c4c6a5"),
    "DesertTan":dict(coat="a68a63", crown="bea27b", base="876e50", low="69553f",
                     plane="b49770", bed="46392d", trim="cdb389", mark="e4d5b8"),
}
IDS = {name:i for i,name in enumerate(METAL | FINISH["TacticalBlack"])}


def rgb(h):
    return tuple(bytes.fromhex(h.lstrip("#")))


def need(check, msg):
    if not check:
        raise ValueError(msg)


@lru_cache(1024)
def path(expr):
    """Absolute polygon and polyline coordinates in the reference grid."""
    return np.fromstring(expr,sep=" ").reshape(-1,2)


def vertices(shape):
    return path(shape) if isinstance(shape,str) else np.asarray(shape,dtype=np.float64)


def circle(x,y,r,ry=None):
    t = np.linspace(0,math.tau,64,endpoint=False)
    return np.column_stack((x+np.cos(t)*r,y+np.sin(t)*(r if ry is None else ry)))


def rect(x,y,end,bottom):
    return np.array(((x,y),(end,y),(end,bottom),(x,bottom)),dtype=float)


def pixel(x,y):
    return (np.array([x,y])-ORIGIN)*S + N/2


def tile(shape,pen=0,loop=False):
    """Rasterise one opaque vector patch on the common subpixel lattice."""
    p = ((vertices(shape)-ORIGIN)*S+CENTRE)*SS-.5
    w = max(1,round(pen*S*SS)-1)
    m = 2+int(np.ceil(w*.5))
    lo = np.maximum(np.floor(p.min(axis=0)).astype(int)-m,0)
    hi = np.minimum(np.ceil(p.max(axis=0)).astype(int)+m+1,(W,H))
    mask = np.zeros(tuple((hi-lo)[::-1]),np.uint8)
    v = np.rint(p-lo).astype(np.int32)
    if pen>0:
        cv2.polylines(mask,[v],loop,255,w,lineType=cv2.LINE_8)
    else:
        cv2.fillPoly(mask,[v],255,lineType=cv2.LINE_8)
    return np.s_[lo[1]:hi[1],lo[0]:hi[0]],mask


@lru_cache(2)
def tooth(scale):
    # Sparse dry pigment, maximum change 2 sRGB levels. The same seeded field
    # at both resolutions leaves flat interiors and does not touch alpha or ink.
    rng = np.random.default_rng(4902)
    field = rng.integers(0,100,size=((N-2*TRIM)*2,N*2),dtype=np.uint8)
    grain = np.select([field<3,field<12,field>=97,field>=88],[-2,-1,2,1],0).astype(np.int16)
    if scale==1:
        return np.rint(grain.reshape(N-2*TRIM,2,N,2).mean(axis=(1,3))).astype(np.int16)
    return cv2.resize(grain,(N*scale,(N-2*TRIM)*scale),interpolation=cv2.INTER_NEAREST)


class Drawing:
    def __init__(self,copy=None):
        self.mat = np.zeros((H,W),np.uint8) if copy is None else copy.mat.copy()

    def paint(self,sh,col,pen=0,loop=False):
        sl,mask = tile(sh,pen=pen,loop=loop)
        self.mat[sl][mask>0] = IDS[col]

    def box(self,x,y,x2,y2,col):
        self.paint(rect(x,y,x2,y2),col)

    def line(self,sh,w,col,loop=False):
        self.paint(sh,col,pen=w,loop=loop)

    def contour(self):
        # External ink is produced once, from the union. A thinner return on
        # closed apertures leaves air between the hook and its surrounding arc.
        outside = np.uint8(self.mat==0)
        _,bg = cv2.connectedComponents(outside,connectivity=8)
        holes = (bg!=0)&(bg!=bg[0,0])
        width = np.where(holes,CUT*SS,RIM*SS).astype(np.float32)
        # Mostly straight perimeter with a short bevel at convex corners.
        # Ink is a single dilation of the complete silhouette, never per part.
        def edge(r):
            y,x = np.ogrid[-r:r+1,-r:r+1]
            kernel = np.uint8(np.abs(x)+np.abs(y)<=round(1.54*r))
            return cv2.dilate(1-outside,kernel)*255
        cover = np.where(holes,edge(round(CUT*SS)),edge(round(RIM*SS)))
        # Return deep corners and joined teeth to a dark local neutral.
        # No black seams can pool underneath the rail, mount or guard.
        depth = cv2.distanceTransform(cover,cv2.DIST_L2,cv2.DIST_MASK_PRECISE)
        fill = (outside!=0)&(depth>width+.25)
        self.mat[fill] = IDS["joint"]
        return cover

    def render(self,style,alpha,scale=1):
        colours = METAL | FINISH[style]
        table = np.array([rgb(colours[k]) for k in IDS],dtype=np.uint8)
        dim = (N*scale,(N-2*TRIM)*scale)
        out = np.zeros((N*scale,N*scale,4),np.uint8)
        band = out[TRIM*scale:-TRIM*scale]
        # Coverage and colour are integrated separately. Air and all ink stay
        # exactly zero in RGB, including the antialiased fringe.
        band[:,:,3] = cv2.resize(alpha,dim,interpolation=cv2.INTER_AREA)
        for i in range(3):
            band[:,:,i] = cv2.resize(table[:,i][self.mat],dim,interpolation=cv2.INTER_AREA)
        paint = (band[:,:,:3].min(axis=2)>22)&(band[:,:,3]==255)
        band[paint,:3] = np.uint8(band[paint,:3]+tooth(scale)[paint,None])
        band[band[:,:,3]<255,:3] = 0
        return Image.fromarray(out)


# ----- Baseline shared by all six sprites. Drawing units are image pixels. -----

def butt(a):
    # A single long cheek plane crosses two genuinely different shadow levels.
    a.paint("18 362 24 356 52 356 65 364 278 364 334 356 367 342 397 325 "
            "415 325 415 449 142 449 123 454 113 470 96 541 86 555 44 555 37 547","low")
    a.paint("51 366 134 366 161 384 317 384 374 356 369 419 58 419","coat")
    a.paint("55 365 120 365 141 383 54 383","plane")
    a.paint("120 364 282 364 329 357 358 347 398 325 403 346 375 353 "
            "344 378 332 384 144 384","plane")
    a.paint("122 364 281 364 332 356 361 346 396 326 386 343 350 363 "
            "307 372 132 372","crown")
    a.paint("63 419 369 419 369 435 139 435 111 444 83 529 71 540","base")
    a.paint("63 418 367 418 348 424 126 424 106 440 85 505 78 502","coat")
    for hole in ("66 392 140 392 153 412 76 412 66 404",
                 "151 392 256 392 246 412 164 412",
                 "267 392 346 392 334 412 256 412"):
        a.paint(hole,"bed")
        pts=path(hole)
        # A single reflected face on the far wall. No inset perimeter.
        a.paint([(pts[0,0]+5,400),(pts[1,0]-5,400),(pts[2,0]-3,412),
                 (pts[3,0]+2,412)],"joint")
    a.paint("18 362 24 356 52 356 62 364 80 542 86 555 44 555 37 547","joint")
    a.paint("18 362 24 356 42 356 51 449 27 449","iron")
    a.paint("27 450 51 450 60 541 37 541","rubber")
    a.paint("48 356 55 359 73 545 65 540","inset")
    for j in range(7):
        x,y = 21.6+j*2.4,378+j*22
        a.paint([(x,y),(x+15,y),(x+15,y+6),(x+.8,y+6)],"joint" if j<4 else "inset")
    a.paint("367 356 388 346 397 326 417 326 417 448 373 448 365 430","joint")
    a.paint("374 358 396 347 396 440 372 440","hard")
    a.paint("374 358 390 350 387 416 372 426","iron")
    a.paint("375 357 380 355 377 411 372 415","grey")


def lower(a):
    # Tapered shadow under the grip and a deliberately open guard.
    a.paint("426 431 565 440 545 519 524 522 486 622 480 650 475 660 "
            "397 630 397 618 461 499 465 480 458 461 443 450","joint")
    a.paint("470 465 542 465 539 511 519 516 472 636 401 610 464 500","hard")
    a.paint("465 467 531 467 531 477 479 477 466 508 416 605 402 610 463 497","rubber")
    a.paint("481 509 512 518 468 628 425 610","joint")
    a.paint("485 516 504 522 467 612 436 602","rubber")
    for i in range(5):
        x,y=459-10*i,516+19*i
        a.paint([(x,y),(x+14,y+5),(x+10,y+12),(x-4,y+7)],"joint")
    a.paint("406 605 464 628 483 629 479 652 475 660 397 630 397 618","inset")
    a.paint("405 606 469 631 481 631 478 640 399 614","iron")
    a.paint("528 453 684 448 675 468 657 488 639 521 600 529 582 529 533 520","low")
    a.paint("553 474 561 465 631 465 642 476 638 505 628 515 595 522 "
            "562 515 553 506","air")
    a.paint("569 460 591 460 587 481 596 501 585 497 578 485","hard")
    a.paint("570 461 577 462 583 486 593 500 585 497 577 485","iron")
    a.paint("646 471 666 469 637 538 632 539 637 515","joint")

    # Wide ribs in three staggered rows. Separate lower heel, no pillow bevels.
    a.paint("661 443 789 449 797 539 808 606 823 663 820 677 716 699 "
            "696 679 674 567","joint")
    a.paint("679 456 787 459 795 544 808 614 819 662 711 691 691 582","iron")
    a.paint("771 464 791 465 799 550 810 614 824 662 805 669 785 568","hard")
    def uv(u,v):
        return np.array([681+109*u+13*v+22*v*v,460+226*v-u*(2+27*v)])
    for v,h in ((.047,.244),(.333,.281),(.663,.284)):
        for u in (.046,.5):
            w=.372
            cell=np.array([uv(u,v),uv(u+w,v),uv(u+w,v+h),uv(u,v+h)])
            a.paint(cell,"rubber")
            a.paint([cell[0],cell[1],uv(u+w,v+.024),uv(u+.028,v+.024),
                     uv(u+.028,v+h),cell[3]],"joint")
    a.paint("662 458 790 457 792 483 781 473 682 475 672 498","joint")
    a.paint("691 675 711 683 820 657 828 661 832 678 722 706 694 699","inset")
    a.paint("711 684 827 657 830 669 719 696 708 696","iron")
    a.paint("711 693 830 665 832 677 724 703 712 701","rubber")


def receiver(a):
    # The long diagonals carry the silhouette at inventory size.
    a.paint("400 327 851 327 853 447 840 447 827 464 678 464 674 478 648 478 "
            "639 466 460 466 448 452 432 448 400 448","low")
    a.paint("401 414 604 414 628 456 458 456 448 444 402 444","base")
    a.paint("401 408 615 408 645 463 636 463 607 420 401 420","bed")
    a.paint("400 328 842 328 844 443 837 444 824 459 768 459 766 455 "
            "676 457 672 474 650 474 619 410 400 410","base")
    a.paint("401 332 841 332 843 378 803 378 789 391 652 391 641 401 401 401","coat")
    a.paint("400 333 842 333 842 346 402 346","plane")
    a.paint("443 335 660 335 649 382 451 382","low")
    a.paint("445 335 656 335 644 374 458 374","crown")
    a.paint("445 335 457 335 465 374 457 374","trim")
    a.paint("639 335 660 335 648 369 639 374","plane")
    a.paint("651 335 844 335 842 386 803 386 790 393 650 393","plane")
    a.paint("662 347 669 342 789 342 795 349 795 380 783 390 662 390","bed")
    a.paint("674 352 784 352 784 377 776 382 674 382","grey")
    a.paint("678 353 781 353 768 362 676 362","steel")
    a.paint("673 353 688 353 681 382 673 382","iron")
    a.paint("648 388 782 388 801 381 801 388 787 396 648 396","low")
    a.paint("527 391 634 391 642 396 633 402 533 402","bed")
    a.paint("616 404 670 404 672 416 674 455 649 456","coat")
    a.paint("675 409 766 409 771 463 678 464","low")
    a.paint("681 414 763 414 763 458 681 458","coat")
    a.line(circle(723,436.3,15.6),3.6,"mark",True)
    pts=[]
    for j in range(8):
        r=13.6 if j%2==0 else 4.25
        angle=math.pi*j/4+.12
        pts.append((723+r*math.cos(angle),436.3+r*.85*math.sin(angle)))
    a.paint(pts,"mark")
    a.paint("765 409 787 409 787 423 838 423 838 429 781 429 781 414 765 414","low")
    a.paint(circle(536,438,13),"joint")
    a.paint("507 428 537 433 543 440 538 445 507 435","iron")
    a.paint(circle(418,358,8),"bed")
    wordmark(a,483,347)


def wordmark(a,x,y):
    glyphs = {"C":"7 1 2 1 0 3 0 9 2 11 7 11",
              "S":"7 1 0 1 0 5 7 7 7 11 0 11",
              "/":"0 12 5 0", "L":"0 1 0 11 7 11",
              "R":"0 11 0 1 7 1 7 6 1 6 7 11",
              "4":"6 11 6 1 0 7 0 8 8 8", "9":"0 11 7 11 7 1 0 1 0 6 7 6"}
    for char in "CS/LR49":
        a.line(path(glyphs[char])*1.14+(x,y),2.5,"mark")
        x += 13 if char!="/" else 11


def fore(a):
    # A broad dark underside, two daylight planes and square terminal bands.
    a.box(1052,352,1568,435,"rubber")
    a.box(1052,353,1568,408,"iron")
    a.box(1052,352,1568,377,"grey")
    a.paint("1052 373 1242 377 1260 392 1250 435 1052 435","joint")
    a.paint("1052 378 1246 385 1260 392 1254 409 1052 409","hard")
    for x,w in ((1526,22),(1556,12)):
        a.box(x,349,x+w,438,"joint")
        a.box(x,350,x+w,408,"hard")
        a.box(x,350,x+w,378,"dial")
    for x in (1525,1548):
        a.box(x,350,x+7,437,"inset")
        a.box(x,350,x+7,378,"rubber")
    a.paint("1011 337 1044 337 1051 344 1051 374 1012 374","joint")
    a.paint("1019 337 1044 337 1051 344 1051 355 1023 355","iron")
    a.paint(circle(1037,354,7),"inset")
    # Regular bars against a quiet common bed read at half and quarter size.
    a.paint("841 428 1241 428 1226 448 1193 448 1186 452 844 452","joint")
    a.box(847,439,1228,447,"hard")
    for x in range(848,1190,18):
        a.box(x,447,x+11,457,"rubber")
    a.paint("840 330 1018 330 1018 360 1029 371 1220 377 1246 386 "
            "1246 415 1236 438 841 438","low")
    a.paint("841 333 1017 333 1017 364 1026 374 841 374","crown")
    a.paint("841 371 1029 371 1222 377 1246 386 1246 405 "
            "1237 414 841 414","coat")
    a.paint("841 371 1029 371 1222 377 1237 382 1047 379 841 379","plane")
    a.paint("841 413 1239 413 1235 437 841 437","joint")
    a.box(839,336,844,438,"low")
    def cut(x,y,w,h,col):
        a.paint([(x,y),(x+w-4,y),(x+w,y+4),(x+w,y+h),
                 (x+4,y+h),(x,y+h-4)],col)
    for x in (853,909,965):
        cut(x,350,43,13,"inset")
    for i in range(5):
        cut(929+56*i,386,44,14,"bed")
    for i in range(7):
        x=851+55*i
        a.paint([(x+3,420),(x+46,420),(x+41,431),(x-2,431)],"pit")
    # Three stencil chevrons. The pointed vertices all face canvas +X.
    for x in (856,878,900):
        a.paint([(x,382),(x+11,382),(x+20,394),(x+11,406),
                 (x,406),(x+8,394)],"pit")


# The moving artwork has exactly one definition in local, extended 512 px
# coordinates. Positive u goes right and positive v goes down on the proof.
# The last face marks the outer toe. Its centre lies on the registration arc.
LEG_FACES = (
    ("joint", [(-3.9,0),(3.9,0),(3.9,69),(-3.9,69)]),
    ("iron", [(-1.5,9),(3.9,9),(3.9,67),(-1.5,67)]),
    ("grey", [(1.8,13),(3.9,13),(3.9,47),(1.8,45)]),
    ("rubber", [(-3.8,45),(1.9,45),(3.8,47),(3.8,63),(-3.8,63)]),
    ("hard", [(-.7,46),(2.5,46),(2.5,61),(-.7,61)]),
    ("joint", [(-3,71),(3,71),(3,82),(-3,82)]),
    ("iron", [(0,73),(2.8,73),(2.8,80),(0,80)]),
    ("inset", [(-3.8,63),(3.8,63),(5.5,65),(5.5,74),(3.5,76),(-3.5,76),(-5.5,74),(-5.5,65)]),
    ("hard", [(-3.8,65),(5.5,65),(5.5,73),(-3.8,73)]),
    ("grey", [(2,65),(5.5,65),(5.5,73),(2,73)]),
    ("joint", [(-8,77),(-4.5,79.5),(4.5,79.5),(8,77),(8,81.5),
               (5.7,LEG-.3),(2.5,LEG),(-2.5,LEG),(-5.7,LEG-.3),(-8,81.5)]),
    ("iron", [(-4,79.5),(4.5,79.5),(8,77),(8,81.1),(5.5,82.4),(-4,82.4)]),
)


def leg_shapes(fold):
    for colour,face in LEG_FACES:
        vertex = np.asarray(face,dtype=np.float64)
        yield colour, PIVOT + (vertex@TURN.T if fold else vertex)


def geometry():
    # Validate every corresponding vertex, then measure both axial extremes
    # directly from the two outlines. Coordinates are continuous pixel edges.
    down,forward = [np.vstack([v for _,v in leg_shapes(f)]) for f in (False,True)]
    before,after = down-PIVOT,forward-PIVOT
    d = np.linalg.norm(before,axis=1)
    r = np.linalg.norm(after,axis=1)
    err = np.max(np.abs(d-r))
    need(np.allclose(after,before@TURN.T,rtol=0,atol=1e-10) and err<1e-10,
         "Fold is not a rigid quarter turn")
    need(np.max(np.abs((before*after).sum(axis=1)))<1e-9,"Angle mismatch")
    toe_down = down[down[:,1]==down[:,1].max()].mean(axis=0)
    toe_forward = forward[forward[:,0]==forward[:,0].max()].mean(axis=0)
    lengths = [float(np.linalg.norm(endpoint-PIVOT)) for endpoint in (toe_down,toe_forward)]
    need(np.allclose(lengths,[84.2,84.2],rtol=0,atol=1e-8)
         and np.allclose(toe_down,[364.3,355.12]) and np.allclose(toe_forward,[448.5,270.92]),
         "Leg endpoint moved")
    return dict(pivot_xy_px=PIVOT.round(4).tolist(),deployed_end_xy_px=toe_down.round(4).tolist(),
                folded_end_xy_px=toe_forward.round(4).tolist(),deployed_length_px=round(lengths[0],4),
                folded_length_px=round(lengths[1],4),delta_length_px=round(abs(lengths[0]-lengths[1]),9),
                angle_degrees=90,rotation_matrix_screen_xy=TURN.tolist(),checked_vertices=len(d),
                max_vertex_radius_error_px=round(float(err),10),
                front_face_x_px=492.0,end_to_front_face_px=round(float(492-toe_forward[0]),4),
                frame_04_scale_px_per_source_px=S,reference_lower_edge_y=772,
                reference_rail_y=453,reference_drop_px=round((772-453)*S,4),
                excludes_black_outline=True)


def folded(a):
    a.paint("1126 444 1198 444 1198 484 1178 495 1169 515 1126 515","joint")
    a.box(1126,449,1198,458,"iron")
    a.box(1135,458,1181,482,"hard")
    a.box(1182,459,1198,480,"inset")
    a.box(1188,461,1197,476,"rubber")
    for col,face in leg_shapes(True):
        a.paint((face-N/2)/S+ORIGIN,col)
    a.paint("1121 484 1133 469 1174 469 1194 482 1194 508 1179 521 "
            "1132 521 1121 511","joint")
    a.paint("1122 485 1134 470 1175 470 1193 482 1193 492 1175 492 "
            "1162 511 1132 511 1122 502","hard")
    a.paint("1134 469 1175 469 1193 481 1173 481 1165 476 1131 476","iron")
    px,py=(PIVOT-N/2)/S+ORIGIN
    a.paint(circle(px,py,15.8),"inset")
    a.paint(circle(px,py,11.8),"dial")
    a.paint(np.array([(-10,0),(10,-5.5),(10,.5),(-10,6)])+(px,py),"joint")


def rail(a):
    a.box(401,326,1018,339,"joint")
    a.box(401,326,1018,334,"iron")
    for x in range(406,1013,18):
        a.box(x,320,x+11.5,330,"grey")


def body():
    a = Drawing()
    butt(a)
    lower(a)
    receiver(a)
    fore(a)
    folded(a)
    rail(a)
    return a


# ----- Scope overlays. Both end at the identical rail datum. -----
def band(a,x,y,w,h,knurl=False):
    # Each ring has a flat cap and a deep, straight lower face.
    a.box(x,y,x+w,y+h,"joint")
    a.box(x,y,x+w,y+h*.68,"iron")
    a.box(x,y,x+w,y+h*.27,"grey")
    if knurl:
        for k in range(1,6):
            v=y+h*k/6
            a.box(x+3,v-2,x+w-3,v+2,"rubber" if k<=3 else "inset")


def glass(a,x,cy,h):
    a.box(x-10,cy-h,x,cy+h,"smoke")
    a.paint([(x-7,cy-h+2),(x-2,cy-h+6),(x-2,cy+.56*h),
             (x-7,cy+h-2)],"glass")
    a.paint([(x-7,cy-h+2),(x-2,cy-h+6),(x-2,cy-.39*h),(x-7,cy-.16*h)],"edge")


def compact(a):
    a.paint("585 281 607 281 602 310 662 310 647 281 674 281 676 311 "
            "688 321 585 321","joint")
    a.box(586,288,599,310,"iron")
    a.paint("654 287 672 287 672 309 665 309","hard")
    a.box(585,310,690,327,"rubber")
    a.box(585,310,690,319,"iron")
    a.paint(circle(638,318,8),"joint")
    a.box(509,220,559,280,"joint")
    a.box(509,220,559,258,"hard")
    band(a,509,220,18,60,True)
    a.box(528,221,532,279,"inset")
    a.paint("544 217 589 217 606 213 719 212 730 218 730 284 "
            "546 284 541 279 541 221","rubber")
    a.paint("544 217 589 217 607 213 714 212 714 260 603 260 "
            "593 265 546 265 541 259 541 221","iron")
    a.paint("544 217 589 217 605 213 716 212 716 233 609 233 "
            "597 237 550 237 541 227 541 221","grey")
    a.paint("546 265 591 265 602 260 714 260 714 280 "
            "600 284 546 284","joint")
    a.paint("544 217 581 217 581 267 564 282 544 282","hard")
    a.paint("544 217 581 217 581 233 557 233","dial")
    a.box(597,220,602,284,"rubber")
    a.paint(circle(622,251,15.4),"joint")
    a.paint(circle(622,251,11.3),"dial")
    a.paint("612 246 632 252 632 257 612 251","joint")
    a.paint("596 217 596 205 604 202 646 202 650 206 650 217 640 222 603 222","rubber")
    a.box(599,205,648,213,"iron")
    a.box(608,189,637,204,"hard")
    a.box(608,189,637,194,"grey")
    for x in (612,620,628):
        a.box(x,194,x+3.2,202,"joint")
    a.box(704,215,715,284,"inset")
    band(a,711,212,21,72,True)
    a.box(727,214,737,282,"joint")
    glass(a,737,248,26)


def telescope(a):
    # Negative space between the straight post and swept support.
    a.paint("536 246 571 246 571 294 623 294 667 275 667 253 689 246 "
            "723 246 723 277 650 307 651 319 536 319","rubber")
    a.paint("541 265 564 265 564 295 541 302","iron")
    a.paint("625 294 688 267 709 270 645 298","iron")
    a.paint("530 302 540 294 660 294 676 307 676 323 530 323","joint")
    a.paint("532 300 658 300 670 309 670 316 532 316","iron")
    a.box(572,305,631,314,"rubber")
    for x in (552,652):
        a.paint(circle(x,308,7.5),"inset")

    # Flat optical housings. Ends remain square even at thumbnail scale.
    a.box(323,205,415,266,"joint")
    a.box(323,206,410,245,"hard")
    a.box(323,205,408,221,"dial")
    a.box(323,205,337,266,"rubber")
    a.box(337,205,342,266,"inset")
    a.box(375,204,406,268,"joint")
    band(a,378,202,26,66,True)
    a.paint("405 205 464 205 496 214 737 214 737 259 "
            "495 259 461 266 405 266","joint")
    a.paint("405 205 464 205 496 214 737 214 737 244 "
            "496 244 463 249 405 249","hard")
    a.paint("405 205 465 205 496 214 737 214 737 226 "
            "486 226 463 222 405 222","dial")
    a.box(449,202,489,270,"inset")
    band(a,453,199,32,73,True)
    a.paint("711 214 754 199 780 199 780 274 754 274 711 258","joint")
    a.paint("713 214 754 199 780 199 780 251 746 251 713 244","hard")
    a.paint("713 214 754 199 780 199 780 219 751 219 713 226","dial")
    a.box(749,200,754,273,"rubber")
    a.box(767,198,788,275,"joint")
    a.box(771,198,777,274,"hard")
    glass(a,788,236,29)
    a.paint("603 213 613 200 660 200 671 212 671 264 662 274 613 274 603 264","joint")
    a.box(613,173,661,212,"hard")
    a.box(610,192,664,204,"joint")
    a.box(612,193,662,198,"dial")
    a.box(608,157,666,178,"iron")
    a.box(608,157,666,163,"grey")
    for x in range(612,666,10):
        a.box(x,164,x+5,177,"joint")
    for i,x in enumerate(range(617,660,7)):
        a.box(x,180 if i%3==0 else 185,x+2.6,190,"ink")
    a.paint(circle(637,236,32.5),"rubber")
    a.paint(circle(637,236,27.5),"dial")
    a.paint(circle(637,236,22.5),"hard")
    a.paint("621 238 653 228 653 235 621 245","inset")
    for j in (-1,0,1):
        theta=math.radians(j*27-90)
        vec=np.array([math.cos(theta),math.sin(theta)])
        a.line([vec*21+(637,236),vec*25.5+(637,236)],2.6,"ink")
    for x in (538,689):
        a.paint([(x,208),(x+6,203),(x+26,203),(x+32,208),(x+32,266),
                 (x+25,270),(x+5,270),(x,266)],"rubber")
        a.box(x,214,x+32,246,"iron")
        a.box(x+1,206,x+31,220,"grey")
        for dx in (9,23):
            a.paint(circle(x+dx,228,4.8),"inset")
        a.box(x,249,x+32,255,"joint")


def drawings(large=True):
    foundation = body()
    standard,detail = {},{}
    for name in SCOPES:
        a = Drawing(foundation)
        (telescope if name==SCOPES[0] else compact)(a)
        mask = a.contour()
        for style in STYLES:
            key = (name,style)
            standard[key] = a.render(style,mask)
            if large:
                detail[key] = a.render(style,mask,4)
    return standard,detail


# ----- Printed proofs. No board or reference is sampled by drawings(). -----
PAPER, TEXT, SUB, HAIR = "#f2f2ed", "#1e2d33", "#516066", "#c6cdca"
RUST, CREAM = "#b54c29", "#f8f4e7"
FONTDIR = Path(os.environ.get("WINDIR","C:/Windows"))/"Fonts"


@lru_cache(48)
def font(face,size):
    fam = {"title":"bahnschrift.ttf","cn":"msyh.ttc","head":"msyhbd.ttc",
           "mono":"consola.ttf","strong":"consolab.ttf","latin":"segoeuib.ttf"}
    return ImageFont.truetype(str(FONTDIR/fam[face]),size,
                              layout_engine=ImageFont.Layout.BASIC)


def label(im,x,y,s,pt=18,face="cn",color=TEXT,anchor="lm"):
    ImageDraw.Draw(im).text((x,y),s,fill=color,font=font(face,pt),anchor=anchor)


def bar(im,x,y,w,h,c):
    ImageDraw.Draw(im).rectangle((x,y,x+w-1,y+h-1),fill=c)


def line(im,x,y,end,ink=HAIR):
    bar(im,x,y,end-x,1,ink)


def page(width,height,num,title,tag):
    im = Image.new("RGB",(width,height),PAPER)
    bar(im,48,38,10,62,RUST)
    label(im,78,73,"CS/LR49",60,"title")
    bar(im,344,40,1,58,HAIR)
    label(im,370,54,title,27,"head")
    label(im,371,92,tag,16,"mono",SUB)
    label(im,width-48,53,"ASTRA    /    RIMWORLD",17,"strong",TEXT,"rm")
    label(im,width-48,90,f"V2    /    PLATE   {num:02d} / 05",16,"mono",RUST,"rm")
    line(im,48,132,width-48,TEXT)
    return im


def footer(im,left,right):
    y = im.height-66
    line(im,48,y,im.width-48,TEXT)
    label(im,48,y+29,left,16,"cn",SUB)
    label(im,im.width-48,y+29,right,15,"mono",SUB,"rm")


def paste_centre(dest,src,cx,cy,side=None):
    """Always scale the full tile. Crop only as a paste optimisation."""
    if side and side!=src.width:
        src = src.resize((side,side),Image.Resampling.LANCZOS)
    box = src.getbbox()
    sprite = src.crop(box)
    dest.paste(sprite,(int(cx-src.width/2+box[0]),int(cy-src.height/2+box[1])),sprite)


def earth(width,height):
    # Seeded patches of compacted ground. Separate from the clear PNGs.
    rng = np.random.default_rng(49062026)
    lum = np.zeros((height,width),np.float32)
    for step,amp in [(120,5),(49,4),(19,2.7),(7,1.6),(2,1.1)]:
        noise = rng.standard_normal((2+height//step,2+width//step),dtype=np.float32)
        lum += cv2.resize(noise,(width,height),interpolation=cv2.INTER_CUBIC)*amp
    lum = .75*lum + .25*4*np.rint(lum/4)
    data = np.uint8(np.clip(lum[:,:,None]*[1.,.90,.72]+[135.,113.,84.],0,255))
    board = Image.fromarray(data)
    d = ImageDraw.Draw(board,"RGBA")
    for _ in range(width*height//820):
        x,y = int(rng.integers(width)),int(rng.integers(height))
        r = int(rng.integers(1,5))
        d.polygon(((x-r,y),(x+r,y-1),(x+2*r,y+1),(x,y+2)),fill=(69,51,34,40))
        d.line((x-r,y,x+r,y-1),fill=(231,204,150,42),width=1)
    return board


def heading(im,x,y,k,t,sub,span=576):
    label(im,x,y,k,18,"strong",RUST)
    label(im,x+42,y-1,t,21,"head")
    label(im,x+span,y,sub,16,"cn" if not sub.isascii() else "mono",SUB,"rm")


def tabs(im,x,y,style):
    keys = ("crown","coat","base")
    for i,col in enumerate([FINISH[style][k] for k in keys]+[METAL["rubber"]]):
        bar(im,x+i*18,y,18,11,"#"+col)


def showcase(pics,bench):
    w = 1272
    board = page(w,1750,1,"六款侧视贴图   /   哑光版",
                 "SPRITE INDEX     512 x 512    RGBA    +X")
    xx = (48,648)
    for i,x in enumerate(xx):
        heading(board,x,166,"AB"[i],("长瞄准镜","短瞄准镜")[i],SCOPES[i]+"   /   1:1")
        line(board,x,192,x+576,TEXT)
    for j,style in enumerate(STYLES):
        cn,en,_ = STYLES[style]
        y = 193+244*j
        for i,x in enumerate(xx):
            label(board,x,y+22,f"{'AB'[i]}{j+1}",16,"strong",RUST)
            label(board,x+41,y+21,cn,17,"head")
            label(board,x+141,y+22,en,15,"mono",SUB)
            tabs(board,x+504,y+15,style)
            paste_centre(board,pics[SCOPES[i],style],x+288,y+136)
            line(board,x,y+243,x+576)
    bar(board,635,192,1,733,HAIR)
    heading(board,48,961,"01","缩略图   /   浅色界面与泥地","FULL TILE   /   LANCZOS",1176)
    line(board,48,986,w-48)
    mud = earth(1176,180)
    board.paste(mud,(48,1206))
    for i,x in enumerate(xx):
        cols = [x+185,x+361,x+503]
        label(board,x+17,1009,"AB"[i]+"  /  "+("LONG","SHORT")[i],15,"strong",SUB)
        for cx,n in zip(cols,(144,96,64)):
            label(board,cx,1009,str(n)+" PX",15,"mono",SUB,"mm")
        for block,cy in enumerate((1056,1236)):
            for j,style in enumerate(STYLES):
                yy = cy+60*j
                label(board,x+19,yy,f"{'AB'[i]}{j+1}",16,"strong",CREAM if block else SUB)
                bar(board,x+51,yy-5,17,10,"#"+STYLES[style][2])
                for cx,n in zip(cols,(144,96,64)):
                    paste_centre(board,pics[SCOPES[i],style],cx,yy,n)
    heading(board,48,1421,"02","同画布对照","NATIVE SCALE   /   512 PX",1176)
    line(board,48,1447,w-48)
    for i,source in enumerate((bench,pics[SCOPES[0],"TacticalBlack"])):
        x = xx[i]
        b = source.getbbox()
        label(board,x,1471,("CSLR4    /    REFERENCE","CS/LR49    /    A1")[i],16,"strong",SUB)
        label(board,x+576,1471,f"{b[2]-b[0]} x {b[3]-b[1]} PX",15,"mono",SUB,"rm")
        paste_centre(board,source,x+288,1581)
    footer(board,"各档使用完整方形画布缩放。泥地为离线绘制的背景。","3 FINISHES    /    2 OPTICS")
    return board


def details(large):
    board = page(1656,1614,2,"局部特写   /   切面与留白",
                 "ARTWORK PROOFS    4x    SUPERSAMPLED VECTOR SOURCE")
    def crop(x,y,x0,y0,w,h,idx,title,finish):
        heading(board,x,y-29,idx,title,STYLES[list(STYLES)[finish]][1]+"   /   4x",w)
        src = large[SCOPES["AB".index(idx[0])],list(STYLES)[finish]]
        patch = src.crop((x0*4,y0*4,x0*4+w,y0*4+h))
        bar(board,x,y,w,h,"#e0e5e2")
        board.paste(patch,(x,y),patch)
    crop(48,198,85,156,768,268,"A1","长镜筒与双环桥座",0)
    crop(840,198,107,156,768,268,"B1","短镜身与齿环",0)
    crop(48,536,111,209,768,582,"A2","折面、星环与弹匣格纹",1)
    crop(840,536,6,211,768,352,"B3","双梁枪托与托底垫",2)
    crop(840,954,312,218,768,161,"A1","阶梯明暗与双环槽",0)
    crop(48,1188,252,207,768,324,"B2","朝前三连箭纹与斜切槽",1)
    crop(840,1188,311,207,768,324,"A3","折叠脚架与前端间隙",2)
    footer(board,"特写由同一份矢量原稿按四倍尺寸采样。成品的原尺寸与缩略图见第 1 页。","SOURCE STUDIES    /    4:1")
    return board


def quarter_arc(board,ox,oy,start,z):
    # Draw on the registration itself. Both ends and the arc use the coordinates
    # returned by the actual vertex check, with the same transform as all rows.
    proof = geometry()
    def screen(key):
        x,y=proof[key]
        return np.array([ox+x*z,oy+(y-start)*z])
    centre = screen("pivot_xy_px")
    end = screen("folded_end_xy_px")
    bottom = screen("deployed_end_xy_px")
    radius = np.linalg.norm(bottom-centre)
    need(abs(np.linalg.norm(end-centre)-radius)<1.e-8,"Registration scale differs by axis")
    blue,red,ink = "#1d6a91","#b64121","#253c45"
    pos = np.floor(centre-14).astype(int)
    scale=4
    size=math.ceil(radius+30)
    layer=Image.new("RGBA",(size*scale,size*scale))
    d=ImageDraw.Draw(layer)
    def uv(pt):
        return tuple(np.rint((pt-pos)*scale).astype(int))
    def stroke(points,col,weight):
        d.line([uv(q) for q in points],fill=col,width=round(weight*scale),joint="curve")
    def circle_at(pt,r,col):
        d.ellipse((*uv(pt-r),*uv(pt+r)),fill=col)
    arc = [centre+radius*np.array((math.cos(t),math.sin(t)))
           for t in np.linspace(0,math.pi/2,241)]
    stroke(arc,"white",5)
    stroke(arc,ink,2.2)
    for angle in range(15,90,15):
        t=math.radians(angle)
        normal=np.array((math.cos(t),math.sin(t)))
        h=7 if angle==45 else 4
        stroke([centre+normal*(radius-h),centre+normal*(radius+h)],ink,1.7)
    for tip,colour in ((bottom,blue),(end,red)):
        stroke([centre,tip],"white",3.7)
        stroke([centre,tip],colour,1.8)
        circle_at(tip,6.5,"white")
        circle_at(tip,4.7,colour)
        circle_at(tip,1.9,"white")
    for col,w in (("white",4.4),(ink,1.7)):
        stroke([centre+(0,36),centre+(36,36),centre+(36,0)],col,w)
    circle_at(centre,7.5,"white")
    circle_at(centre,5.5,ink)
    circle_at(centre,2.2,"white")
    layer=layer.resize((size,size),Image.Resampling.LANCZOS)
    board.paste(layer,tuple(pos),layer)
    x,y=centre
    label(board,x+50,y+56,"90°",26,"title",ink)
    label(board,x+51,y+84,f"R {proof['folded_length_px']:.1f}",15,"strong",SUB)
    label(board,end[0]+22,y+16,"收折",17,"head",red)
    label(board,end[0]+22,y+42,f"{proof['folded_length_px']:.1f} px",20,"strong",red)
    label(board,x-40,bottom[1]-40,"展开",17,"head",blue,"rm")
    label(board,x-40,bottom[1]-15,f"{proof['deployed_length_px']:.1f} px",20,"strong",blue,"rm")


def ortho_proof(ref,large):
    # Affine registration to the frame, identical horizontal and vertical scale.
    # A single registration is used for all rows, including the extended leg.
    # Verify the actual dark-to-light transition in the original frame.
    scan = np.asarray(ref.convert("L"))[742:774,1144:1157]
    edge = np.flatnonzero(np.median(scan,axis=1)<160)[-1]+743
    need(edge==geometry()["reference_lower_edge_y"],"Frame 04 toe changed")
    width,height = 1280,500
    z = width/N
    start = 161
    factor = 1/(S*z)
    area = ref.convert("RGB").crop((17,185,1570,774))
    off = ORIGIN + (np.array([0,start])-N/2)/S - (17,185)
    cad = area.transform((width,height),Image.Transform.AFFINE,
                         (factor,0,off[0],0,factor,off[1]),
                         resample=Image.Resampling.BICUBIC,fillcolor="white")
    tile_rgba = large["ShortScope","TacticalBlack"].crop((0,4*start,4*N,4*(start+200)))
    art = tile_rgba.resize((width,height),Image.Resampling.LANCZOS)
    normal = Image.new("RGB",cad.size,"white")
    normal.paste(art,(0,0),art)
    # Compare only the painted geometry with the CAD, separate from the rim.
    ca = np.asarray(cad.convert("L"))<160
    rgba = np.asarray(art)
    fg = rgba[:,:,3]>=128
    paint = fg&(rgba[:,:,:3].max(axis=2)>19)
    keys = [("重合","#314850"),("仅贴图色块","#bd4c27"),
            ("仅 CAD","#277da4"),("贴图描边","#bac6c8")]
    code = np.select([paint&ca,paint,ca,fg],[0,1,2,3],default=4)
    delta = Image.fromarray(np.array([rgb(c) for _,c in keys]+[(255,255,255)],np.uint8)[code])
    board = page(width+96,2030,3,"正交叠合   /   旋转等长验证",
                 "SILHOUETTE REGISTRATION     FRAME 04    +X")
    for j,(item,name,tag) in enumerate([(cad,"正侧视参考图   /   脚架展开","CAD   /   04"),
                                        (normal,"短瞄黑铁   /   脚架收折","B1   /   2.5x"),
                                        (delta,"枢轴与等长弧","")]):
        y = 201+574*j
        heading(board,48,y-32,f"0{j+1}",name,tag,width)
        board.paste(item,(48,y))
        for rx in (18,402,841,1245,1568):
            u = 48+round(pixel(rx,352)[0]*z)
            bar(board,u,y,1,11,SUB)
            bar(board,u,y+height-11,1,11,SUB)
        if j==2:
            for i,(caption,c) in enumerate(keys):
                x = width+48-4*155+155*i
                bar(board,x,y-38,17,14,c)
                label(board,x+26,y-32,caption,16,"cn",SUB)
            quarter_arc(board,48,y,start,z)
    info=geometry()
    px,py=info["pivot_xy_px"]
    for x,caption,value in [
        (48,"枢轴坐标",f"({px:.1f}, {py:.2f}) px"),
        (456,"收折端点距前端面",f"492.0 - {info['folded_end_xy_px'][0]:.1f} = {info['end_to_front_face_px']:.1f} px"),
        (956,"两姿态轴长差",f"{info['delta_length_px']:.1f} px    /    90 deg")]:
        label(board,x,1881,caption,17,"head",SUB)
        label(board,x,1922,value,23,"strong",TEXT)
    footer(board,"三行等比叠合。尺寸取自 512 px 原画布的色块边缘，黑色描边单列。","FRAME 04    /    2.5x")
    return board


def comparison(old,pics):
    board=page(1272,1632,4,"两版对照   /   明暗与收折轮廓",
               "REVISION STUDY    MATCHED CROPS    512 PX SOURCE")
    cols=(48,648)
    for i,x in enumerate(cols):
        heading(board,x,166,("V1","V2")[i],("连续渐变与圆角","阶梯平涂与切角")[i],
                ("ARCHIVE","DMS STUDY")[i])
        line(board,x,192,x+576,TEXT)
    for j,opt in enumerate(SCOPES):
        y=193+221*j
        for x,source in zip(cols,(old,pics)):
            label(board,x,y+21,("A1   /   长瞄黑铁","B1   /   短瞄黑铁")[j],16,"head",SUB)
            label(board,x+576,y+21,"512 PX    /    1:1",15,"mono",SUB,"rm")
            paste_centre(board,source[opt,"TacticalBlack"],x+288,y+128)
            line(board,x,y+220,x+576)
    bar(board,635,192,1,443,HAIR)
    sections=(
        ("A1","长瞄与桥座",88,146,"圆弧高光","方形端面与分段明暗"),
        ("B2","机身与护木",125,209,"向左箭纹","朝前三连箭纹"),
        ("A3","收折轮廓",310,214,"旧版端点","等长旋转后的端点"),
    )
    for j,(idx,title,u,v,left,right) in enumerate(sections):
        y=699+304*j
        key=(SCOPES["AB".index(idx[0])],list(STYLES)[int(idx[1])-1])
        for i,(x,source,note) in enumerate(zip(cols,(old,pics),(left,right))):
            heading(board,x,y-32,idx,title,note+"   /   3x",576)
            raw=source[key]
            patch=raw.crop((u,v,u+192,v+80)).resize((576,240),Image.Resampling.NEAREST)
            bar(board,x,y,576,240,"#dfe4e1")
            board.paste(patch,(x,y),patch)
            if j==2:
                data=np.asarray(raw)
                # Last painted column in the free space below the long tube.
                # Explicitly exclude the black border, in both revisions.
                tip=410+np.flatnonzero(np.any(data[259:286,410:466,:3],axis=(0,2)))[-1]+.5
                marker=x+round((tip-u)*3)
                floor=np.nonzero(data[259:290,405:465,3])[0].max()+260
                yy=y+round((floor-v)*3)+4
                bar(board,marker,yy,2,y+230-yy,RUST)
                label(board,marker-12,y+219,f"x {tip:.1f} px",17,"strong",RUST,"rm")
    footer(board,"局部按原像素放大三倍。底排标出脚掌最前一列非黑色像素的中心。","V1    /    V2    +X")
    return board


def lineup(pics,bench,tiles):
    board=page(1272,1428,5,"原图同框   /   DMS 与 CS/LR",
               "DMS CORE 1.7    NATIVE PIXELS    512 x 512    1:1")
    refs=[(cn,Path(rel).name,img) for (cn,rel),img in zip(DMS_TILES,tiles)]
    rows=[
        (refs[0],refs[1]),
        (refs[2],("短瞄黑铁","CS/LR49   V2   /   B1",pics[SCOPES[1],"TacticalBlack"])),
        (refs[3],("长瞄黑铁","CS/LR49   V2   /   A1",pics[SCOPES[0],"TacticalBlack"])),
        (refs[4],("项目参照","CSLR4.png",bench)),
        (refs[5],refs[6]),
    ]
    for j,row in enumerate(rows):
        y=168+237*j
        for i,(cn,tag,src) in enumerate(row):
            x=(48,648)[i]
            need(src.size==(512,512) and src.mode=="RGBA","Lineup needs 512-square PNGs")
            original="CS/LR49" in tag
            label(board,x,y,f"{2*j+i+1:02d}",18,"strong",RUST if original else SUB)
            label(board,x+42,y-1,cn,20,"head",RUST if original else TEXT)
            label(board,x+576,y,tag,16,"mono",SUB,"rm")
            # Only translate. No filtering, recolouring, new borders or fitting
            # individual bounding boxes to a common width.
            bounds=src.getbbox()
            cx=x+288
            cy=y+108+256-(bounds[1]+bounds[3])//2
            paste_centre(board,src,cx,cy)
            if j<4:
                line(board,x,y+207,x+576)
    bar(board,635,157,1,1170,HAIR)
    footer(board,"各图保留原始像素比例，仅做竖向对齐。DMS 原图归原作者所有，限本地对照。","AOBA ET AL.   /   DMS CORE")
    return board


# ----- Checks run on decoded bytes, including both foreground and holes. -----
def sha(data):
    return hashlib.sha256(data).hexdigest()


def packed(obj):
    return (json.dumps(obj,ensure_ascii=False,indent=2,allow_nan=False)+"\n").encode("utf-8")


def analyse(png):
    with Image.open(png) as im:
        need(im.format=="PNG" and im.mode=="RGBA" and im.size==(N,N),png.name+" must be a 512 RGBA PNG")
        pixels = np.array(im)
        bbox = list(im.getbbox())
        thumbs = {}
        for size in (144,96,64):
            small = np.asarray(im.resize((size,size),Image.Resampling.LANCZOS))
            Y = small[:,:,:3] @ np.array([.2126,.7152,.0722])
            opaque = small[:,:,3]>220
            deciles = np.percentile(Y[opaque],[10,90])
            thumbs[str(size)] = {"alpha_gt_220_px":int(opaque.sum()),
                                 "luma_p10_p90":np.round(deciles,2).tolist()}
            need(deciles[1]-deciles[0]>40,"Insufficient tonal separation at "+str(size))
    c,a = pixels[:,:,:3],pixels[:,:,3]
    partial = (a>0)&(a<255)
    coloured = np.any(c!=0,axis=2)
    depth = cv2.distanceTransform(np.uint8(a==255),cv2.DIST_L2,cv2.DIST_MASK_PRECISE)
    _,labels = cv2.connectedComponents(np.uint8(~coloured),connectivity=4)
    black_islands = (~coloured)&~np.isin(labels,np.unique(labels[a==0]))
    errors = {
        "trans_rgb_nonzero":int(np.count_nonzero(coloured&(a==0))),
        "semi_nonblack":int(np.count_nonzero(coloured&partial)),
        "deep_black_interior_px":int(np.count_nonzero((depth>RIM)&~coloured)),
        "isolated_pure_black_px":int(black_islands.sum()),
    }
    need(not any(errors.values()),f"Colour or contour error in {png.name}: {errors}")
    label_maps = {}
    components = {}
    for conn in (4,8):
        components[str(conn)] = {}
        for lower in (1,128,255):
            count = cv2.connectedComponents(np.uint8(a>=lower),connectivity=conn)[0]-1
            n,cc,stats,_ = cv2.connectedComponentsWithStats(np.uint8(a<lower),connectivity=conn)
            components[str(conn)][str(lower)] = {"foreground":count,"enclosed_windows":n-2}
            need(count==1 and n==4, f"Unexpected components in {png.name} at {lower}, {conn}-connected")
            if conn==4 and lower==1:
                label_maps = (cc,stats)
    cc,stats = label_maps
    outside = cc[0,0]
    window = cc[269,202]
    optic = cc[204,196] if "LongScope" in png.name else cc[210,205]
    need(len({0,outside,window,optic})==4,"Missing guard or scope window")
    need(cc[291,111]==outside and cc[276,132]==outside,"Blocked exterior behind grip")
    need(stats[window,4]>150 and stats[optic,4]>=24,"Window too small")
    # Follow both alpha runs over the entire exposed span, including the foot.
    clear = []
    for x in range(384,449):
        ends = np.flatnonzero(np.diff(np.pad(a[:,x]>0,1)))
        need(len(ends)==4 and np.all(cc[ends[1]:ends[2],x]==outside),"Outline join at x="+str(x))
        clear.append(int(ends[2]-ends[1]))
    clearance = min(clear)
    need(clearance>=2,"Check negative space above folded silhouette")
    # Recover the rightmost painted column independently from the decoded PNG.
    toe_pixels = np.flatnonzero(coloured[268:274,410:466].any(axis=0))+410
    last = int(toe_pixels[-1])
    alpha_last = int(np.flatnonzero(a[268:274,410:466].any(axis=0))[-1])+410
    need(last==448 and alpha_last==452,"Folded tip registration")
    # A chevron's centreline reaches farther to the right than either wing.
    arrow_offsets=[]
    for x in (856,878,900):
        source = pixel(x,394)
        x0 = round(source[0])
        rows = np.rint([pixel(x,y)[1]-.5 for y in (385,394,403)]).astype(int)
        run = c[rows,x0:x0+6,:].mean(axis=2)
        # Recover the centre of the dark motif including fractional edges.
        weights = run.max(axis=1,keepdims=True)-run
        need(np.all(weights.sum(axis=1)>0),"Missing chevron contrast")
        centre = (weights@np.arange(6))/weights.sum(axis=1)
        arrow_offsets.append(round(float(centre[1]-(centre[0]+centre[2])*.5),3))
    need(min(arrow_offsets)>1,"Chevrons must point towards +X")
    # First opaque run at the front, independent of the lower folded detail.
    axes = {}
    for x in (407,419,431,454,466,474,481,490):
        active = np.flatnonzero(np.diff(np.pad(a[:,x]>0,1)))
        yt,yb = active[:2]
        axes[str(x)] = float(yt+yb)/2
    need(len(set(axes.values()))==1 and np.all(a[:,454:475]==a[:,454,None]),
         "Front graphic is no longer horizontal")
    bw,bh = bbox[2]-bbox[0],bbox[3]-bbox[1]
    need(.90<=bw/N<=.95 and bbox[0]+bbox[2]==N and bbox[1]>0 and bbox[3]<N,"Unexpected margins")
    need(0<int(partial.sum()) and 3.5<=depth[~coloured].max()<=RIM,"Bad outline or no edge AA")
    lens = (c[:213,:,2].astype(int)-c[:213,:,0]>42)&(c[:213,:,2]>110)
    need(0<lens.sum()<60 and 1<=lens.sum(axis=1).max()<=4,"Check thin glass edge")
    return dict(size=[N,N],mode="RGBA",direction="+x",bytes=png.stat().st_size,
                sha256=sha(png.read_bytes()),alpha_sha256=sha(a.tobytes()),
                rgba_from_row_226_sha256=sha(pixels[226:].tobytes()),
                alpha_from_row_214_sha256=sha(a[214:].tobytes()),
                bbox_xyxy_exclusive=bbox,bbox_wh=[bw,bh],width_pct=round(bw/N*100,5),
                aspect_ratio=round(bw/bh,6),margins_ltrb=[bbox[0],bbox[1],N-bbox[2],N-bbox[3]],
                semi_px=int(partial.sum()),opaque_px=int((a==255).sum()),**errors,
                max_black_depth_px=round(float(depth[~coloured].max()),5),
                cc_alpha_gt_0=components["8"]["1"]["foreground"],
                cc_alpha_ge_128=components["8"]["128"]["foreground"],
                cc_alpha_eq_255=components["8"]["255"]["foreground"],
                connectivity_by_neighbourhood_and_alpha_min=components,
                clear_windows_xywh_area={"guard":stats[window].tolist(),"scope":stats[optic].tolist()},
                gap_behind_grip_connected_to_outside=True,folded_detail_clearance_px=clearance,
                folded_clearance_x_inclusive=[384,448],shaft_clearance_min_px=min(clear[15:40]),
                foot_clearance_min_px=min(clear[56:]),last_foot_paint_column=last,
                last_foot_alpha_column=alpha_last,foot_painted_pixel_center_x=last+.5,
                chevron_middle_minus_wings_px=arrow_offsets,chevron_direction="+x",
                front_center_y_by_column=axes,blue_lens_px=int(lens.sum()),
                thumbnail_measurements=thumbs,passed=True)


def inspect_all(where):
    records = {name:analyse(where/"final"/name) for name in NAMES.values()}
    rows = records.values()
    need(len({r["sha256"] for r in rows})==len(NAMES),"Duplicate textures")
    need(len({r["alpha_from_row_214_sha256"] for r in rows})==1,"Unshared base profile")
    for optic in SCOPES:
        hashes = [records[NAMES[optic,k]]["alpha_sha256"] for k in STYLES]
        need(len(set(hashes))==1,"Finish alters the contour")
    for paint in STYLES:
        hashes = [records[NAMES[v,paint]]["rgba_from_row_226_sha256"] for v in SCOPES]
        need(len(set(hashes))==1,"Base differs between optics")
    return dict(all_passed=True,version=2,leg_rotation=geometry(),
                ssaa_per_axis=SS,nominal_external_outline_px=RIM,
                nominal_cutout_outline_px=CUT,shared_alpha_by_scope=True,
                common_body_alpha_from_y=214,common_body_rgba_by_finish_from_y=226,
                notes=["Image coordinates refer to the 512 px canvas unless marked as frame 04. Pixel indices are zero based.",
                       "Connectivity tests cover 4 and 8 neighbours at alpha >= 1, 128, 255.",
                       "Black is tested for both depth and reachability from a transparent pixel.",
                       "Thumbnail P10 and P90 use Rec.709 coefficients on sRGB bytes where A > 220.",
                       "Two enclosed windows, one inside the guard and one beneath the optic.",
                       "Lenses use B-R > 42, B > 110 and y < 213."],textures=records)


# ----- Isolated rendering and byte-for-byte publication. -----
TEXTURE_SET = tuple("final/"+name for name in NAMES.values())+("texture_metrics.json",)


def write_png(pic,dest):
    pic.save(dest,format="PNG",compress_level=9,optimize=False)


def read_tile(path):
    with Image.open(path) as src:
        need(src.format=="PNG" and src.size==(N,N),path.name+" must use a 512 px PNG canvas")
        return src.convert("RGBA")


def perform(args):
    target = ROOT/"final"
    need(target.resolve().parent==ROOT,"Invalid target")
    target.mkdir()
    pics,large = drawings(not args.textures_only)
    for k,im in pics.items():
        write_png(im,target/NAMES[k])
    (ROOT/"texture_metrics.json").write_bytes(packed(inspect_all(ROOT)))
    if args.textures_only:
        return
    # All native-resolution examples are decoded from the actual delivery files.
    for k,name in NAMES.items():
        with Image.open(target/name) as src:
            pics[k] = src.copy()
    bench = read_tile(args.cslr4)
    write_png(showcase(pics,bench),ROOT/BOARDS[0])
    write_png(details(large),ROOT/BOARDS[1])
    with Image.open(args.refs/ORTHO) as src:
        need(src.size==(1570,920),"Frame 04 must retain its original pixel grid")
        write_png(ortho_proof(src,large),ROOT/BOARDS[2])
    old = {key:read_tile(args.v1/name) for key,name in NAMES.items()}
    tiles = [read_tile(args.dms/DMS_BASE/rel) for _,rel in DMS_TILES]
    write_png(comparison(old,pics),ROOT/BOARDS[3])
    write_png(lineup(pics,bench,tiles),ROOT/BOARDS[4])


def input_hashes(args):
    if args.textures_only:
        return {}
    files = [args.refs/ORTHO,args.cslr4]
    files += [FONTDIR/f for f in ("bahnschrift.ttf","consola.ttf","consolab.ttf","msyh.ttc","msyhbd.ttc")]
    hashes = {f.name:sha(f.read_bytes()) for f in files}
    hashes.update({"v1/"+name:sha((args.v1/name).read_bytes()) for name in NAMES.values()})
    hashes.update({(DMS_BASE/rel).as_posix():sha((args.dms/DMS_BASE/rel).read_bytes())
                   for _,rel in DMS_TILES})
    return hashes


def verified_run(args):
    # An empty directory with just this script per run. Different hash seeds,
    # no imports from the project, identical result paths relative to each run.
    cases = [] if args.textures_only else [("full_a",149,False),("full_b",347,False)]
    cases += [("standalone_a",607,True),("standalone_b",919,True)]
    products = TEXTURE_SET if args.textures_only else TEXTURE_SET+BOARDS
    refs = input_hashes(args)
    source_sha = sha(SCRIPT.read_bytes())
    report = dict(python=platform.python_version(),numpy=np.__version__,opencv=cv2.__version__,
                  pillow=PIL.__version__,generator_sha256=source_sha,
                  reference_and_font_sha256=refs,mode="textures-only" if args.textures_only else "full",
                  method="Isolated child interpreters, one new script-only folder per run. Compare exact file bytes and SHA-256.",
                  runs={},files={})
    with tempfile.TemporaryDirectory(dir=ROOT,prefix=".proof-") as sandbox:
        work = Path(sandbox).resolve()
        need(work.parent==ROOT,"Verification requires a local subdirectory")
        for case,seed,bare in cases:
            path = work/case
            path.mkdir()
            script = path/SCRIPT.name
            shutil.copyfile(SCRIPT,script)
            need(sha(script.read_bytes())==source_sha,"Changed source during verification")
            flags = ["--textures-only"] if bare else ["--refs",str(args.refs.resolve()),
                                                     "--cslr4",str(args.cslr4.resolve()),
                                                     "--v1",str(args.v1.resolve()),
                                                     "--dms",str(args.dms.resolve())]
            need(list(path.iterdir())==[script] and not (work/"cslr49_refs").exists(),
                 "Expected an empty proof folder containing only the script")
            print("Rendering",case,flush=True)
            env = dict(os.environ,PYTHONHASHSEED=str(seed),PYTHONDONTWRITEBYTECODE="1",
                       TEMP=str(path),TMP=str(path))
            subprocess.run([sys.executable,"-B",str(script),"--_one",*flags],cwd=path,env=env,check=True)
            report["runs"][case] = dict(hash_seed=seed,textures_only=bare,started_with_script_only=True)
        for rel in products:
            data = {case:(work/case/rel).read_bytes() for case,_,bare in cases if not bare or rel in TEXTURE_SET}
            first = next(iter(data.values()))
            hashes = {k:sha(b) for k,b in data.items()}
            equal = all(b==first for b in data.values())
            digest_equal = len(set(hashes.values()))==1
            need(len(data)>=2 and equal and digest_equal,"Determinism failure in "+rel)
            report["files"][rel] = dict(sha256=sha(first),bytes=len(first),sha256_by_run=hashes,
                                        byte_identical=equal,sha256_equal=digest_equal)
        need(input_hashes(args)==refs and sha(SCRIPT.read_bytes())==source_sha,"An input changed")
        target = ROOT/"final"
        need(target.resolve().parent==ROOT and not target.is_symlink(),"Bad destination")
        target.mkdir(exist_ok=True)
        # Only named files produced and verified here are published.
        for rel in products:
            (work/cases[0][0]/rel).replace(ROOT/rel)
            need(sha((ROOT/rel).read_bytes())==report["files"][rel]["sha256"],"Publication mismatch")
        need(packed(inspect_all(ROOT))==(ROOT/"texture_metrics.json").read_bytes(),"Published metrics changed")
        report.update(all_byte_identical=True,all_sha256_equal=True,
                      standalone_pair_verified=True,full_matches_standalone=None if args.textures_only else True)
        (work/"determinism_report.json").write_bytes(packed(report))
        (work/"determinism_report.json").replace(ROOT/"determinism_report.json")
    print(f"Verified {len(products)} products in {ROOT}",flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--textures-only",action="store_true",help="Render and verify six PNGs without input images or fonts")
    parser.add_argument("--refs",type=Path,default=REFS,help="Folder containing frame 04")
    parser.add_argument("--cslr4",type=Path,default=BENCH,help="Reference tile shown on plate 01")
    parser.add_argument("--v1",type=Path,default=ROOT/"v1",help="Read-only first edition PNGs")
    parser.add_argument("--dms",type=Path,default=DMS_ROOT,help="Local DMS reference library")
    parser.add_argument("--_one",action="store_true",help=argparse.SUPPRESS)
    args = parser.parse_args()
    (perform if args._one else verified_run)(args)


if __name__=="__main__":
    main()
