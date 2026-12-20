#!/usr/bin/env python3
"""凌月 / Lingyue. Standalone vector art, rendered in the right-hand plate's coordinates.

    python -B generate_lingyue_astra.py --textures-only
    python -B generate_lingyue_astra.py

Drawing uses no image inputs. Only the comparison sheets and registration tests
in a full build read the local reference library. Coordinates are pixels, +Y down.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import os
import platform
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

import cv2
import numpy as np
import PIL
from PIL import Image, ImageDraw, ImageFont

cv2.setNumThreads(1)
cv2.ocl.setUseOpenCL(False)
HERE = Path(__file__).resolve().parent
N, SS, TOP, BOTTOM = 512, 8, 172, 340
S = 478 / 1539
STROKE, LIP = 3.875, 1.00
RIGHT = '03_lingyue_ortho_right.png'
MODELS = ('Standard', 'TacticalBlack', 'OliveTactical')
LABELS = ('凌云双色', '战术黑铁', '橄榄军绿')
TITLES = ('STANDARD', 'TACTICAL BLACK', 'OLIVE TACTICAL')


def X(x):
    return 17 + (x - 71) * S


def Y(y):
    return 256 + (y - 561.5) * S


def bounds(x0, y0, x1, y1):
    return round(X(x0)), round(Y(y0)), round(X(x1)), round(Y(y1))


def name(variant):
    return f'Lingyue_Astra_{variant}.png'


def sha(data):
    return hashlib.sha256(data).hexdigest()


def write_json(path, obj):
    path.write_text(json.dumps(obj, indent=2, ensure_ascii=False) + '\n',
                    encoding='utf-8', newline='\n')


def save(im, path):
    im.save(path, 'PNG', compress_level=9, optimize=False)


# Ramps go from recesses to edge facets. Values are sRGB swatches, no light sweeps.
IRON = '1c1e22 26282c 303237 3b3e43 474a50 56595f 686c73 80858b 9ba2a8'
BLACK = '1b1c1e 242629 303335 404345 494b4e 595c5f 6c6f73 7c8085 969ba0'
STEEL = '1e2024 2a2c30 34373c 41444a 50535a 60646a 73777d 8c9197 a9afb2'
RUBBER = '191b1e 212327 292b2f 323438 3b3e42 484b50 595c61 6c7075 82878c'
TAUPE = '2b2828 3a3534 494440 5c5550 706760 84796f 978c80 a99e92 c2b7a7'
BRONZE = '2e2420 412e27 563c31 6c4939 855b46 9c7056 b38b6b cda685 dac8ac'
SILENCER = '292728 3f3a38 514b48 615b57 746d67 877f77 999188 aaa29a b7afa5'
OD = '22241e 2d3026 393d30 484d39 595e46 6b7053 7e8263 969777 afaf90'
SAGE = '25271f 34362a 444633 54573f 696c50 7c7f60 8e9270 a2a580 babc9f'

# G stock & grip, B lower, F fore-end, U bridge, O sight, S front sleeve,
# M magazine, A exposed steel, K rubber and hardware.
FINISHES = {
    'Standard': (IRON, IRON, IRON, TAUPE, BRONZE, SILENCER, IRON),
    'TacticalBlack': (BLACK, BLACK, BLACK, STEEL, BLACK, BLACK, BLACK),
    'OliveTactical': (OD, OD, OD, SAGE, BLACK, IRON, BLACK),
}


def palette(variant):
    ramps = dict(zip('GBFUOSM', FINISHES[variant]))
    ramps.update(A=STEEL, K=RUBBER)
    sw = {key + str(i): '#' + h for key, colors in ramps.items()
          for i, h in enumerate(colors.split())}
    sw.update(red='#b94637', ivory='#e1d9c7', etch='#b9babb',
              void=(0, 0, 0, 0))
    return sw


class Plate:
    """PIL vector primitives. The supersampled strip contains only painted faces."""
    def __init__(self, variant):
        self.im = Image.new('RGBA', (N * SS, (BOTTOM - TOP) * SS))
        self.d = ImageDraw.Draw(self.im)
        self.ink = palette(variant)

    @staticmethod
    def xy(x, y):
        return round(X(x) * SS - .5), round((Y(y) - TOP) * SS - .5)

    def points(self, coords):
        return [self.xy(x, y) for x, y in zip(coords[::2], coords[1::2], strict=True)]

    def p(self, fill, *points):
        self.d.polygon(self.points(points), fill=self.ink[fill])

    def line(self, fill, w, *points):
        self.d.line(self.points(points), fill=self.ink[fill], width=max(1, round(w * S * SS)))

    def r(self, fill, x, y, end, bottom, bevel=0):
        b = min(bevel, (end - x) / 2, (bottom - y) / 2)
        if b:
            self.p(fill, x+b,y, end-b,y, end,y+b, end,bottom-b,
                   end-b,bottom, x+b,bottom, x,bottom-b, x,y+b)
        else:
            self.d.rectangle((self.xy(x, y), self.xy(end, bottom)), fill=self.ink[fill])

    def dot(self, fill, x, y, radius):
        self.d.ellipse((self.xy(x-radius, y-radius), self.xy(x+radius, y+radius)),
                       fill=self.ink[fill])

    def pin(self, x, y, a=6, light='A4'):
        self.dot('K1', x, y+1, a)
        self.dot(light, x, y, a*.64)
        self.line('A6', 1.8, x-a*.45, y-a*.33, x+a*.24, y-a*.33)

    def recess(self, key, x, y, end, bottom, bevel=3, face=1):
        self.r(key+'5', x,y+2, end,bottom+2, bevel)
        self.r(key+'0', x,y, end,bottom, bevel)
        self.r(key+str(face), x+2,y+3, end-2,bottom, max(1,bevel-1))

    def magazine(self):
        p, l, r = self.p, self.line, self.r
        p('M2', 330,590, 431.5,590, 431.5,781, 330,781)
        p('M4', 338,609, 425,609, 425,775, 340,775)
        p('M5', 338,614, 425,614, 425,620, 342,620)
        p('M3', 331,612, 339,618, 339,772, 331,776)
        for y in [625, 675, 725]:
            r('M5', 337,y, 387,y+45, 5)
            r('M1', 336,y, 387,y+42, 4)
            r('M3', 340,y+4, 385,y+42, 3)
            p('M2', 336,y+2, 340,y+4, 340,y+39, 336,y+42)
        p('M5', 394,638, 407,625, 425,625, 425,772, 406,772, 394,761)
        p('M1', 394,638, 407,625, 425,625, 425,768, 407,768, 394,756)
        p('M3', 399,640, 409,630, 425,630, 425,768, 408,768, 399,759)
        r('M2', 330,771, 431.5,781)
        r('M3', 337,773, 423,777)
        p('K2', 308,608, 327,609, 325,627, 322,639, 310,639, 312,627, 308,622)
        r('K4', 310,611, 325,623, 3)
        r('K3', 246,603, 271,622, 2)
        l('K2', 3, 255,612, 255,622)

    def grip(self):
        p, l = self.p, self.line
        # Guard and the single negative space. The slim curved accent joins at its top.
        p('B2', 535,576, 721,576, 721,589, 702,598, 685,643, 621,653,
          594,650, 581,659, 556,644)
        p('B4', 581,597, 596,590, 699,590, 693,605, 681,638,
          622,648, 592,645)
        p('void', 597,609, 605,600, 613,597, 667,597, 676,600, 682,608,
          682,618, 678,631, 672,636, 622,646, 608,644, 602,638, 597,616)
        p('A3', 625,595, 638,595, 635,608, 636,616, 641,628,
          634,625, 628,620, 625,614)
        p('A6', 625,600, 628,600, 629,614, 634,625, 628,620, 625,614)
        # Angular silhouette with a narrow, broken dark backstrap.
        p('G2', 510,587, 586,587, 599,648, 585,658, 569,748,
          574,756, 574,762, 498,749, 518,661, 527,643,
          529,628, 525,616, 519,608, 510,602)
        p('G4', 513,591, 539,590, 547,603, 581,601, 594,649, 575,663,
          558,754, 506,746, 525,661, 534,643, 535,628, 528,608)
        p('G3', 514,591, 533,591, 545,608, 536,628, 529,611, 514,602)
        p('G5', 532,644, 574,656, 570,667, 528,655)
        p('G3', 527,656, 544,662, 543,682, 537,688, 532,721, 535,729,
          529,741, 506,737)
        p('G2', 519,666, 529,657, 513,738, 504,741)
        p('G3', 561,744, 571,751, 574,759, 558,755)
        l('G5', 3, 561,744, 572,752)
        l('G1', 3.2, 546,610, 581,605, 588,609, 596,649)
        p('B3', 529,581, 619,581, 602,591, 585,604, 546,610, 534,596)
        l('B2', 5, 584,604, 601,588, 705,588)
        l('B5', 2.4, 609,649, 622,651, 681,641)

    def stock(self):
        p, l, r = self.p, self.line, self.r
        # Rubber heel, butt and stepped cheekpiece.
        p('K3', 71,517, 83,502, 91,501, 125,501, 124,663, 94,663,
          87,659, 84,649, 89,615, 85,600, 88,597, 83,586, 85,582, 80,571,
          82,566, 77,555, 79,551, 75,541, 77,537, 72,527, 74,522)
        p('K5', 71,517, 84,502, 110,501, 110,538, 79,538, 77,514)
        p('K2', 79,511, 97,613, 93,658, 86,653, 89,615, 73,522)
        p('K1', 88,615, 109,615, 109,663, 95,663, 86,656, 84,649)
        p('K3', 109,654, 174,654, 169,668, 164,671, 116,671, 109,666)
        for x in (120, 135, 150):
            r('K2', x,664, x+7,673)
        p('G3', 110,501, 482,501, 482,596, 431,600, 334,612,
          207,612, 194,619, 182,640, 171,660, 110,660)
        p('G4', 115,501, 476,501, 466,556, 261,574, 218,598,
          197,614, 115,614)
        p('G5', 110,501, 474,501, 474,537, 110,537)
        r('G6', 112,502, 470,509)
        p('G2', 110,615, 195,615, 181,641, 171,660, 110,660)
        l('G1', 3.5, 110,503, 110,660)
        l('G2', 2.8, 118,502, 118,659)
        l('G2', 3, 117,552, 467,552)
        p('G2', 193,614, 214,595, 230,586, 259,573, 437,573, 437,600,
          335,613, 199,613)
        p('G4', 206,610, 225,594, 260,578, 426,578, 426,598, 332,610)
        p('G3', 227,599, 262,582, 312,582, 316,588, 316,605, 312,609, 231,609, 227,605)
        l('G5', 3, 230,607, 312,607, 317,602)
        r('K2', 265,574, 349,581, 2)
        r('A5', 271,574, 338,577)
        r('K2', 124,571, 159,579, 2)
        self.pin(132,574,8.7)
        p('G2', 334,504, 438,506, 432,518, 340,521, 340,537, 432,537, 437,531,
          467,530, 467,555, 439,574, 430,574, 422,591, 336,591, 305,544,
          203,524, 187,493)
        r('A4', 338,518, 465,543, 4)
        r('A6', 341,523, 435,541, 2)
        l('K2', 3.5, 436,519, 436,541)
        p('G4', 184,486, 189,480, 425,480, 432,486, 439,505,
          339,505, 333,510, 333,536, 349,566, 430,566, 418,585,
          335,585, 308,540, 201,517)
        p('G5', 184,486, 189,480, 425,480, 432,486, 439,505, 337,505,
          330,511, 330,517, 205,517)
        p('G6', 184,486, 189,480, 425,480, 431,486, 203,487, 211,516, 202,516)
        p('G4', 204,487, 418,487, 418,501, 336,501, 325,510, 215,510, 207,502)
        p('G3', 304,524, 307,520, 321,520, 347,566, 341,575, 337,576)
        l('G2', 3, 308,521, 321,521, 347,566)
        p('G3', 358,569, 423,569, 415,582, 350,582)
        for x in range(357,417,10):
            l('G2', 2.4, x+5,570, x-2,581)
        p('B3', 438,575, 467,553, 492,574, 474,592, 438,598)
        p('B4', 439,575, 467,555, 480,568, 463,588, 439,592)
        self.pin(446,577,5)


    def receiver(self):
        p, l, r = self.p, self.line, self.r
        p('B2', 466,512, 776,512, 776,577, 723,588,
          708,596, 487,597, 487,585, 466,573)
        p('B3', 467,521, 716,521, 716,574, 487,574, 467,554)
        p('B4', 467,525, 644,525, 657,537, 714,537, 714,564, 704,571,
          487,571, 467,552)
        p('B3', 467,530, 639,530, 647,537, 647,559, 640,565, 491,565, 467,550)
        p('B1', 466,511, 658,511, 658,536, 643,526, 466,526)
        r('A2', 475,513, 614,522)
        r('K2', 615,514, 639,524)
        l('B5', 2.5, 475,528, 638,528)
        p('B1', 486,571, 707,571, 725,580, 713,588, 597,588, 580,592,
          512,592, 492,597, 464,597)
        p('B2', 494,574, 697,574, 708,581, 598,581, 577,588, 483,588)
        # Two small enamel marks keyed to the face, clear of the seam.
        p('red', 678,544, 689,544, 683,557, 672,557)
        p('ivory', 692,549, 700,549, 700,557, 692,557)
        l('B5', 2.4, 670,563, 701,563)
        l('B5', 2.8, 482,535, 504,535)
        l('B5', 2.8, 511,535, 523,535)

    def fore_end(self):
        p, l, r = self.p, self.line, self.r
        r('K2', 1315,540, 1349,565)
        r('A5', 1317,543, 1328,551)
        p('A3', 1086,508, 1104,508, 1108,514, 1127,514, 1129,508, 1132,508,
          1132,529, 1126,529, 1126,536, 1152,536, 1152,542, 1085,542)
        r('A5', 1100,515, 1131,520)
        r('K1', 1100,525, 1128,531)
        r('A3', 1173,515.5, 1320,546)
        r('A5', 1173,516, 1320,522)
        for y in (527,534):
            r('A2', 1173,y, 1320,y+3)
        p('F3', 714,532, 1104,532, 1104,536, 1320,536, 1320,588.5,
          721,588.5, 708,579, 714,566)
        p('F4', 716,537, 1319,537, 1319,566, 716,566)
        p('F5', 718,537, 1320,537, 1320,544, 730,544, 724,562, 716,562)
        p('F2', 710,570, 717,565, 1320,565, 1320,585, 721,585)
        p('K1', 709,570, 722,565, 1320,565, 1320,570, 726,570, 719,573)
        l('A4', 3.8, 729,574, 1320,574)
        l('F1', 3, 737,580, 1320,580)
        p('F3', 724,546, 729,542, 907,542, 913,546, 913,560, 908,563, 724,563)
        l('F2', 2.6, 724,559, 724,546, 729,542, 907,542, 913,546)
        self.pin(732,552,5.6,'A5')
        self.pin(905,552,5.6,'A5')
        # End slots repeat at one pitch. Their deep floors stay opaque.
        for x in (923,982,1143,1202,1261):
            self.recess('F', x,546, x+48,558, 3)
        p('A2', 1034,547, 1039,542, 1125,542, 1120,564, 1034,564)
        p('A5', 1034,547, 1039,542, 1125,542, 1122,550, 1034,550)
        self.pin(1047,553,5)
        self.pin(1084,553,5)
        p('F3', 1120,563, 1125,544, 1130,540, 1143,540, 1135,563)
        l('F6', 2.3, 1134,540, 1309,540)

    def bridge(self):
        p, l, r = self.p, self.line, self.r
        p('U3', 472,498, 481,488, 483,479, 497,479, 501,486, 510,486,
          510,473, 1127,473, 1132,478, 1100,499, 1100,535.5, 658,535.5,
          657,514, 472,514)
        p('U4', 472,498, 482,487, 510,487, 510,477, 1131,477,
          1100,499, 1100,529, 976,529, 959,514, 738,514, 719,534,
          660,534, 658,513, 472,513)
        p('U5', 472,498, 482,487, 510,487, 510,477, 1131,477, 1100,499,
          980,499, 967,513, 958,514, 738,514, 723,502, 509,502)
        p('U6', 511,477, 1126,477, 1118,483, 975,483, 958,504,
          740,504, 724,483, 511,483)
        p('U3', 471.8,498, 481,487, 511,495, 511,513, 472,513)
        p('U5', 482,487, 511,487, 511,495)
        l('U3', 3.0, 513,494, 513,513)
        l('U3', 2.6, 561,494, 561,513)
        r('A2', 574,484, 710,499, 3)
        r('A3', 578,487, 705,496, 2)
        r('A5', 580,487, 599,496)
        self.pin(679,491,4.8)
        p('U5', 660,511, 666,504, 718,504, 728,513, 711,530, 660,530)
        l('U3', 3, 662,525, 662,510, 667,504, 718,504, 729,514)
        p('U4', 725,536, 743,517, 954,517, 972,536)
        l('U5', 3.5, 740,531, 749,523, 812,523, 818,526, 883,526,
          888,523, 947,523, 955,531)
        l('U3', 3.0, 956,515, 973,534, 1099,534)
        p('U3', 732,486, 743,477, 955,477, 965,486, 965,505,
          954,516, 743,516, 732,505)
        p('U6', 734,502, 963,502, 953,515, 743,515)
        p('void', 739.5,489, 747,481.5, 953,481.5, 960,489, 960,503.5,
          953,511.5, 747,511.5, 739.5,504)
        for x, w in ((985,31),(1027,47)):
            self.recess('U', x,510, x+w,521, 2.6)
        self.pin(1089,504,5.2)
        l('U4', 3.5, 979,490, 983,486, 1109,486)
        p('U4', 976,497, 1083,497, 1080,500, 973,500)
        p('U4', 971,503, 1080,503, 1077,506, 968,506)
        l('U3', 3, 975,527, 1099,527)
        # The dark notches are material. Only the outer contour receives black.
        r('U2', 510,473, 1131,478)
        for i in range(42):
            x = 510.5 + 14.73*i
            if 655 < x < 792:
                continue  # open shadow below the base
            w = 8.2 if i < 41 else 13.6
            p('U4', x,475, x,469, x+1,468, x+w-1,468, x+w,469, x+w,475)
            r('U6', x+1,468.5, x+w-1,471)
        l('U7', 2.4, 526,479, 1117,479)


    def sight(self):
        p, l, r, dot = self.p, self.line, self.r, self.dot
        # Cantilever and two uprights. The slit below the overhang opens to the right.
        p('K2', 510,461, 517,455, 598,451, 606,447, 621,432, 621,397,
          657,397, 657,432, 663,440, 670,442, 742,442, 749,440, 753,433,
          753,397, 790,397, 790,438, 769,457, 667,457, 659,464, 653,474,
          537,474, 537,469, 510,469)
        p('A3', 511,461, 516,456, 599,451, 618,437, 622,429, 656,429,
          657,439, 665,445, 745,445, 753,438, 754,430, 789,430, 789,438,
          768,457, 661,457, 652,464, 511,464)
        p('K2', 615,454, 632,437, 649,437, 652,440, 652,454)
        p('A2', 621,454, 634,441, 648,441, 648,454)
        p('K1', 759,454, 759,438, 782,438, 767,454)
        p('A2', 763,454, 763,442, 778,442, 766,454)
        p('K2', 679,442, 732,442, 728,453, 682,453)
        r('A5', 691,446, 704,449)
        r('A5', 707,446, 715,449)
        r('K2', 537,461, 655,474, 2)
        r('A4', 538,462, 654,467)
        for x in (550, 598, 641):
            self.pin(x,468,4.6)
        # Matte tube in four planes, split by two dark steel rings.
        p('O2', 475.5,373, 478,370.5, 598,370.5, 610,380, 834.5,380,
          834.5,425.5, 610,425.5, 598,435, 475.5,435)
        p('O4', 476,373, 598,373, 610,382, 834,382, 834,406,
          609,406, 598,409, 476,409)
        p('O5', 476,373, 598,373, 610,382, 834,382, 834,392,
          607,392, 598,387, 476,387)
        p('O3', 476,409, 601,409, 609,403, 834,403, 834,419,
          609,419, 597,427, 476,427)
        l('O6', 3.4, 477,373, 597,373, 610,382, 831,382)
        l('O1', 4, 831,381, 831,425)
        l('O6', 3, 824,384, 824,403)
        r('O3', 478,375, 483,431)
        r('K2', 505,370, 585,435, 3)
        r('A4', 508,372, 582,405)
        r('A5', 510,372, 582,380)
        r('A3', 508,395, 582,422)
        r('A2', 513,371, 557,434, 3)
        r('A4', 514,374, 557,394)
        r('A5', 517,373, 555,380)
        for y in (385,397,409,421):
            r('K1', 514,y, 544,y+4)
        p('O2', 598,371, 610,380, 610,425, 598,434)
        p('O4', 598,372, 611,381, 611,394, 598,388)
        r('O1', 585,372, 588,433)
        # Small stepped elevation dial with discrete ivory hash marks.
        r('O2', 681,352, 721,381)
        r('O4', 684,360, 718,377)
        r('K2', 677.5,342.5, 724.5,359, 3)
        r('A5', 680,343, 722,346)
        r('O3', 679,347, 723,356)
        for x in range(684,723,9):
            r('K3', x,347, x+3,356)
        r('O1', 681,359, 721,374)
        for i in range(6):
            x = 683.85 + 2*i/S
            r('ivory' if i%2 == 0 else 'etch', x,362+i%2*3, x+3.2,374)
        r('O2', 673,375, 729,429, 7)
        p('O5', 673,382, 680,375, 722,375, 729,382, 729,401, 673,401)
        r('O3', 677,382, 725,424, 5)
        dot('O1',701,403,22)
        dot('A8',701,402,18)
        dot('O1',701,402,14)
        dot('O3',701,401,10.5)
        l('etch', 3.2, 694,405, 706,399)
        for x in (621,753):
            r('K1', x,368, x+36.5,433)
            r('A3', x+2,372, x+34,412)
            r('A5', x+1,375, x+35,393)
            r('A4', x+2,395, x+34,404)
            r('A3', x+3,419, x+33,425)
            r('A4', x+4,420, x+32,422)
            for off in (0,14,29):
                r('K2', x+off,359.5, x+off+7,370)
                r('A5', x+off,359.5, x+off+7,364)
            for off in (11,25):
                dot('K0',x+off,386,5.4)
        # The opening follows the ring spacing, including the bevels at both ends.
        p('void', 657.5,425.5, 674,425.5, 679,428.5, 722,428.5,
          728,425.5, 753,425.5, 753,433, 748,439, 741,442, 669,442, 661,439, 657.5,434)

    def sleeve(self):
        p, l, r = self.p, self.line, self.r
        p('A2', 1325,522, 1331,515.5, 1385,515.5, 1385,589.5,
          1331,589.5, 1325,583)
        p('A4', 1325,523, 1331,516, 1384,516, 1384,555, 1325,555)
        p('A6', 1325,523, 1332,516, 1383,516, 1383,526, 1325,526)
        r('A1', 1329,524, 1333,582)
        r('K1', 1338,523, 1369,583, 4)
        r('A3', 1341,524, 1367,581, 4)
        for y in (533,571):
            self.dot('K0',1354.5,y,4)
        r('K1', 1372,516, 1381,589)
        r('A6', 1374,517, 1377,582)
        # Longitudinal rear panel, locking collar and titanium front band.
        p('S2', 1379,515.5, 1604,515.5, 1609.5,518, 1609.5,524,
          1605,535, 1605,540, 1609.5,547, 1609.5,557, 1605,566, 1605,572,
          1609.5,581, 1609.5,587, 1605,589.5, 1379,589.5)
        p('S4', 1379,516, 1604,516, 1609,518, 1609,524, 1605,535,
          1605,540, 1609,547, 1609,557, 1605,566, 1605,569, 1379,569)
        p('S5', 1379,516, 1604,516, 1609,518, 1609,524, 1605,535,
          1605,541, 1379,541)
        p('S3', 1379,562, 1606,562, 1605,566, 1605,572, 1609,581, 1379,581)
        r('S6', 1380,516, 1604,521)
        p('S3', 1385,516, 1464,516, 1457,527, 1393,527)
        p('S4', 1393,516, 1458,516, 1454,522, 1397,522)
        p('S1', 1385,589, 1393,577, 1456,577, 1464,589)
        p('S2', 1391,589, 1395,582, 1454,582, 1459,589)
        p('S3', 1385,537, 1464,537, 1464,568, 1385,568)
        p('S2', 1385,537, 1464,537, 1457,544, 1392,544)
        p('S5', 1385,568, 1392,562, 1457,562, 1464,568)
        r('S4', 1392,543, 1457,562)
        r('S5', 1392,543, 1457,551)
        l('S3', 3.3, 1471,518, 1471,587)
        l('S3', 3.3, 1594,518, 1594,587)
        # Clip the flutes analytically at a pair of vertical shoulders.
        # A four-segment profile turns across the cylinder, without a smooth gradient.
        for i in range(-5,6):
            x = 1478 + 21.5*i
            for ya,yb,a,b,c,h in ((522,533,0,25,'S3','S6'),
                                  (533,556,25,67,'S2','S6'),
                                  (556,574,67,100,'S1','S5'),
                                  (574,583,100,121,'S1','S3')):
                u, v = max(x+a,1478.5), min(x+b,1588.5)
                if u >= v:
                    continue
                m = (yb-ya)/(b-a)
                y0, y1 = ya+(u-x-a)*m, yb-(x+b-v)*m
                p(h, u,y0-1.7, v,y1-1.7, v,y1+.3, u,y0+.3)
                p(c, u,y0, v,y1, v,y1+4.3, u,y0+4.3)
        p('S6', 1596,517, 1604,517, 1608,519, 1608,523, 1596,523)

    def folded(self):
        p, l, r = self.p, self.line, self.r
        p('K2', 961,585, 1084,585, 1080,600, 1072,605,
          1072,617, 1038,617, 1038,607, 1009,607, 1009,603, 967,603)
        r('A3', 969,592, 1075,598, 2)
        r('A4', 1009,593, 1072,607)
        r('A2', 1038,611, 1083,633)
        r('A3', 1038,615, 1080,624)
        r('A2', 1071,613, 1108,641, 3)
        r('A5', 1072,614, 1107,624, 2)
        r('A7', 1075,614, 1103,617)
        r('A4', 1078,626, 1103,638)
        p('A2', 1069,635, 1106,635, 1122,638, 1160,638, 1160,633, 1196,633,
          1203,634.5, 1329,634.5, 1335.5,638, 1335.5,655, 1328,662.5,
          1161,662.5, 1157,659, 1102,659, 1093,665, 1083,665, 1076,660, 1069,660)
        p('A4', 1069,636, 1105,636, 1122,638, 1160,638, 1160,633, 1196,633,
          1203,634.5, 1329,634.5, 1335.5,638, 1335.5,652, 1328,655,
          1198,655, 1198,651, 1120,651, 1105,649, 1069,649)
        p('A5', 1203,635, 1328,635, 1335,638, 1335,651, 1203,651)
        r('A6', 1204,635, 1328,639)
        l('A4', 3.2, 1220,650, 1319,650)
        p('A4', 1323,638, 1335,638, 1335,652, 1329,655, 1321,655)
        p('A3', 1105,637, 1121,640, 1121,656, 1105,654)
        r('K1', 1073,641, 1101,647)
        self.dot('K2',1089,643.5,7.6)
        self.dot('A8',1089,643.5,5.7)
        for x in (1131,1140,1149):
            r('A2', x,638, x+4,643)
            r('A3', x,654, x+4,658)
        r('A3', 1159,633, 1200,660, 2)
        r('A5', 1161,634, 1197,649)
        r('A6', 1165,633, 1185,636)
        r('K1', 1164,650, 1188,661)
        r('A5', 1167,653, 1185,660)
        l('A3', 3.3, 1201,636, 1201,658)

    def draw(self):
        self.magazine()
        self.grip()
        self.stock()
        self.receiver()
        self.folded()
        self.fore_end()
        self.bridge()
        self.sight()
        self.sleeve()
        return np.asarray(self.im)


def outline(paint):
    """One black silhouette, with thinner rims on interior negative spaces."""
    outside = 1 - paint[:, :, 3] // 255
    distance = cv2.distanceTransform(outside, cv2.DIST_L2, cv2.DIST_MASK_PRECISE)
    zones = outside.copy()
    cv2.floodFill(zones, None, (0, 0), 2, flags=4)
    border = distance <= round(STROKE * SS)
    border[zones == 1] = distance[zones == 1] <= SS * LIP
    # Protect the narrow, *open* slit under the cantilever as well.
    x0, y0 = Plate.xy(651,457)
    x1, y1 = Plate.xy(813,477)
    slit = np.s_[y0:y1, x0:x1]
    t = np.clip((np.arange(x0, x1) - Plate.xy(775,457)[0]) / (SS*S*38), 0, 1)
    border[slit] = distance[slit] <= SS * (LIP + t*(STROKE-LIP))
    # Keep the open, tapering space below the rear tube. At the exposed end
    # blend back to the same rim width as the unbroken outer perimeter.
    x0, y0 = Plate.xy(475,424)
    x1, y1 = Plate.xy(622,457)
    slit = np.s_[y0:y1, x0:x1]
    t = np.clip((np.arange(x0, x1) - x0) / (SS*S*39), 0, 1)
    end = np.clip((np.arange(x0, x1) - Plate.xy(590,430)[0]) / (SS*S*30), 0, 1)
    border[slit] = distance[slit] <= SS * (STROKE - t*(STROKE-1.25) + end*1.75)
    return cv2.resize(border.astype(np.uint8)*255, (N, BOTTOM-TOP), interpolation=cv2.INTER_AREA)


def render(out):
    out.mkdir(exist_ok=True)
    layers, template, alpha = {}, None, None
    for variant in MODELS:
        vector = Plate(variant).draw()
        if template is None:
            template = vector[:, :, 3].copy()
            alpha = outline(vector)
        elif not np.array_equal(template, vector[:, :, 3]):
            raise ValueError('Variant changed the projected contours')
        rgba = np.zeros((N,N,4), np.uint8)
        band = rgba[TOP:BOTTOM]
        band[:,:,:3] = cv2.resize(vector[:,:,:3], (N, BOTTOM-TOP), interpolation=cv2.INTER_AREA)
        band[:,:,3] = alpha
        # Only ink can touch partial coverage. Deep concave joins turn to charcoal
        # where the two outer margins would otherwise merge into a black stripe.
        rgb = band[:,:,:3]
        rgb[alpha < 255] = 0
        depth = cv2.distanceTransform(np.uint8(alpha == 255), cv2.DIST_L2, cv2.DIST_MASK_PRECISE)
        clear = cv2.distanceTransform(np.uint8(alpha > 0), cv2.DIST_L2, cv2.DIST_MASK_PRECISE)
        joins = (alpha == 255) & ((depth > STROKE) | (clear > 4)) & (np.max(rgb, axis=2) < 23)
        rgb[joins] = (30,32,35)
        im = Image.fromarray(rgba)
        target = out / name(variant)
        save(im, target)
        with Image.open(target) as png:
            png.load()
            if png.mode != 'RGBA' or not np.array_equal(rgba, np.asarray(png)):
                raise ValueError(target)
            layers[variant] = png.copy()
    return layers


def components(binary, conn=8):
    return cv2.connectedComponentsWithStats(binary.astype(np.uint8), connectivity=conn)[:3]


def topology(alpha, threshold, conn):
    mask = alpha >= threshold
    n, _, _ = components(mask, conn)
    m, lab, stats = components(~mask, conn)
    # A seed per opening avoids mistaking a pinhole elsewhere for a valid window.
    windows = {}
    used = {int(lab[0,0])}
    for key, x, y in (('sight',215,216), ('bridge',258,235), ('guard',187,275)):
        i = int(lab[y,x])
        if not i or i in used:
            raise ValueError(f'Opening lost or merged at {key}, t={threshold}, c={conn}')
        used.add(i)
        windows[key] = dict(bbox_xywh=stats[i,:4].tolist(), pixels=int(stats[i,4]))
    if n != 2 or m != 5 or lab[275,201] != lab[275,187] or lab[225,212] != lab[0,0]:
        raise ValueError(f'Unexpected alpha topology at {threshold}/{conn}: {n-1}, {m-2}')
    return dict(foreground=n-1, enclosed=m-2, windows=windows,
                open_below_cantilever=True, one_guard_window=True)


def folded_readback(a):
    alpha, rgb = a[:,:,3], a[:,:,:3]
    gaps = {}
    # Every column across the visible free span, starting beyond the hinge fillet.
    xs = list(range(round(X(1121)), round(X(1320))))
    for x in xs:
        top = np.flatnonzero(alpha[:272,x])
        leg = np.flatnonzero(alpha[272:,x])
        if not len(leg) or not len(top):
            raise ValueError('Break in folded silhouette')
        gaps[x] = int(272 + leg.min() - top.max() - 1)
    if min(gaps.values()) < 4:
        raise ValueError('Insufficient clear space')
    light = np.min(rgb,2) > 145
    cy,cx = np.where(light[278:286,329:338])
    if not len(cx):
        raise ValueError('Pivot highlight missing')
    pivot = [float(np.mean(cx)+329.5), float(np.mean(cy)+278.5)]
    end = int(np.nonzero(np.max(rgb[276:294],2)>15)[1].max())
    end_a = int(np.nonzero(alpha[276:294])[1].max())
    if abs(end+.5-X(1335.5)) > 1 or math.dist(pivot,[X(1089),Y(643.5)]) > 1:
        raise ValueError('Folded landmarks out of registration')
    return {
        'pivot_xy': [round(X(1089),4),round(Y(643.5),4)],
        'pivot_highlight_centroid_xy': [round(v,4) for v in pivot],
        'tip_x': round(X(1335.5),4), 'tip_painted_col_center': end+.5,
        'tip_last_nontransparent_column': end_a,
        'pivot_to_tip_x': round((1335.5-1089)*S,4),
        'clear_span_inclusive': [xs[0],xs[-1]],
        'clearance_min_px': min(gaps.values()), 'clearance_max_px': max(gaps.values()),
        'clearance_by_column_px': list(gaps.values())}


def tone_stats(im):
    pixels = np.asarray(im)
    body = pixels[:,:,:3][(pixels[:,:,3] == 255) & (pixels[:,:,:3].max(2) > 15)]
    Y709 = body[:,0]*.2126 + body[:,1]*.7152 + body[:,2]*.0722
    return dict(luma_p10_p50_p90=[round(float(v),2) for v in np.quantile(Y709,[.1,.5,.9])],
                median_rgb_spread=float(np.median(np.ptp(body,axis=1))))


def measure(im, path):
    a = np.asarray(im)
    alpha = a[:,:,3]
    color = np.max(a[:,:,:3],axis=2)
    edge = (alpha > 0) & (alpha < 255)
    black = (alpha == 255) & (color == 0)
    depth = cv2.distanceTransform(np.uint8(alpha == 255), cv2.DIST_L2, cv2.DIST_MASK_PRECISE)
    # Black must both touch a clear region through ink and stay in the outline band.
    clear = cv2.distanceTransform(np.uint8(alpha > 0), cv2.DIST_L2, cv2.DIST_MASK_PRECISE)
    _, lab, _ = components(color == 0, 4)
    labels = np.unique(lab[alpha == 0])
    isolated = black & ~np.isin(lab,labels)
    checks = dict(
        trans_rgb_nonzero=int(np.count_nonzero(color[alpha == 0])),
        semi_nonblack=int(np.count_nonzero(color[edge])),
        deep_black_interior_px=int((black & (depth > STROKE)).sum()),
        black_beyond_4px_from_clear=int((black & (clear > 4)).sum()),
        isolated_pure_black_px=int(isolated.sum()),
        interior_pure_black=int(((black & ((depth > STROKE) | (clear > 4))) | isolated).sum()))
    if any(checks.values()) or not np.any(edge) or not np.any(black):
        raise ValueError(f'Bad edge in {path.name}: {checks}')
    x,y,x1,y1 = im.getbbox()
    if (im.mode,im.size) != ('RGBA',(N,N)) or not .93 <= (x1-x)/N <= .96:
        raise ValueError(path)
    return dict(file=path.name, sha256=sha(path.read_bytes()),
                alpha_sha256=sha(alpha.tobytes()), mode=im.mode, size=list(im.size),
                bbox_ltrb_exclusive=[x,y,x1,y1], visible_size=[x1-x,y1-y],
                width_fraction=(x1-x)/N, fully_opaque=int((alpha==255).sum()),
                semi_px=int(edge.sum()), opaque_black_outline_px=int(black.sum()),
                max_black_depth_px=round(float(np.max(depth[black])),5),
                max_black_to_clear_px=round(float(np.max(clear[black])),5), **checks,
                topology={f'alpha_ge_{t}_conn_{c}':topology(alpha,t,c)
                          for t in (1,128,255) for c in (4,8)},
                folded=folded_readback(a), **tone_stats(im))


def metrics(layers):
    by_name = {key:measure(im,HERE/'final'/name(key)) for key,im in layers.items()}
    if len({m['alpha_sha256'] for m in by_name.values()}) != 1:
        raise ValueError('Alpha drift')
    report = dict(common_alpha=True, source_frame_xywh=[71,342,1539,439],
                  source_to_texture=[S,0,X(0),0,S,Y(0)], supersampling=SS,
                  exterior_stroke=STROKE, window_stroke=LIP,
                  depth_test='Euclidean distance to alpha < 255 at most 3.875 px and to alpha = 0 at most 4 px',
                  tone_sample='alpha = 255, max(RGB) > 15, Rec.709 on byte values',
                  textures=by_name)
    write_json(HERE/'texture_metrics.json', report)
    return by_name['Standard']


# Proofs are intentionally separated from the renderer above. All reference images
# remain read-only. No reference colors or masks are sampled into the released PNGs.
PAPER = '#f1f0ea'
INK = '#22292b'
ACCENT = '#ad402b'
MUTED = '#505d60'
RULE = '#c1c5bf'
LIGHT = '#e1e4df'
W, M, CW, GAP = 1320, 44, 604, 24
RX = M + CW + GAP
SHEETS = ['Lingyue_Showcase.png', 'Lingyue_Details.png', 'Lingyue_Ortho.png',
          'Lingyue_Family_DMS_Lineup.png']
FONTS = {'cn':'msyh.ttc','bold':'msyhbd.ttc','mono':'consola.ttf',
         'boldmono':'consolab.ttf','latin':'bahnschrift.ttf'}
CACHE = {}


def font(key,size):
    if (key,size) not in CACHE:
        path = Path(os.environ.get('WINDIR',r'C:\Windows'))/'Fonts'/FONTS[key]
        CACHE[key,size] = ImageFont.truetype(str(path),size)
    return CACHE[key,size]


class Sheet:
    def __init__(self, no, title, sub, height):
        self.im = Image.new('RGB',(W,height),PAPER)
        self.d = ImageDraw.Draw(self.im)
        self.no = no
        self.h = height
        self.d.polygon([(M,74),(M+16,30),(M+31,30),(M+15,74)],fill=ACCENT)
        self.box(M+28,59,M+43,74,INK)
        self.type(M+58,51,'凌月',42,'bold')
        self.type(M+169,54,'LINGYUE',33,'latin')
        self.box(394,31,395,77,RULE)
        self.type(426,43,title,25,'bold')
        self.type(427,77,sub,15,'mono',MUTED)
        self.type(W-M-110,42,'ASTRA     /     RIMWORLD',16,'boldmono',MUTED,'rm')
        self.type(W-M-110,72,'512 PX    /    RGBA',15,'mono',MUTED,'rm')
        self.type(W-M,53,f'{no:02d}',47,'latin',ACCENT,'rm')
        self.rule(105)

    def type(self,x,y,text,size=18,face='cn',fill=INK,anchor='lm'):
        self.d.text((x,y),str(text),font=font(face,size),fill=fill,anchor=anchor)

    def box(self,x,y,x1,y1,fill):
        self.d.rectangle((x,y,x1-1,y1-1),fill=fill)

    def rule(self,y,c=INK):
        self.d.line((M,y,W-M,y),fill=c,width=1)

    def place(self,img,x,y):
        self.im.paste(img,(x,y),img.getchannel('A') if img.mode=='RGBA' else None)

    def header(self,x,y,num,title,tag):
        self.type(x,y+1,num,17,'boldmono',ACCENT)
        self.type(x+44,y,title,20,'bold')
        self.type(x+CW,y+1,tag,15,'mono',MUTED,'rm')

    def finish(self,caption):
        self.rule(self.h-64)
        self.type(M,self.h-34,caption,16,'cn',MUTED)
        self.type(W-M,self.h-32,f'LINGYUE   /   {self.no:02d}  OF  04',16,'boldmono',INK,'rm')
        save(self.im,HERE/SHEETS[self.no-1])


def soil(w,h):
    # Two fixed integer fields give the miniature a quiet, pixel-stepped earth backdrop.
    yy,xx = np.indices((h,w),dtype=np.int64)
    def tile(k):
        v = (xx//k)*92837111 ^ (yy//k)*689287499
        return ((v ^ (v >> 11)) * 26729 % 9) - 4
    shade = tile(34) + tile(13) + tile(6)//2 + tile(3)//3
    color = np.array([131,111,87]) + shade[:,:,None]
    return Image.fromarray(color.astype('uint8'))


def showcase(layers):
    sheet = Sheet(1,'配色与缩略图','FINISHES   /   LIGHT UI  +  SOIL',1220)
    earth = soil(CW,265)
    for i,key in enumerate(MODELS):
        im = layers[key]
        y = 143 + i*341
        sheet.type(M,y, '0'+str(i+1),19,'boldmono',ACCENT)
        sheet.type(M+44,y-1, LABELS[i],23,'bold')
        sheet.type(M+170,y, TITLES[i],19,'latin',MUTED)
        sw = palette(key)
        for j,tone in enumerate(('K1','M3','G4','F5','U5','S4','O4')):
            left = W-M-224+j*32
            sheet.box(left,y-7,left+30,y+8,sw[tone])
        y += 29
        for j,x in enumerate((M,RX)):
            ink = MUTED if j == 0 else '#f1ebdf'
            if j:
                sheet.place(earth,x,y)
            else:
                sheet.box(x,y,x+CW,y+265,LIGHT)
            sheet.type(x+17,y+17,'LIGHT UI' if j==0 else 'SOIL',14,'boldmono',ink)
            sheet.type(x+CW-16,y+17,'1 : 1',14,'mono',ink,'rm')
            sheet.place(im.crop((0,175,512,336)), x+(CW-512)//2,y+20)
            sheet.box(x+16,y+184,x+CW-16,y+185,'#bec7c4' if j==0 else '#a08d74')
            for center,side in ((116,144),(315,96),(500,64)):
                thumb = im.resize((side,side),Image.Resampling.LANCZOS)
                half = round(side*.158)
                clip = thumb.crop((0,side//2-half,side,side//2+half))
                sheet.place(clip,x+center-side//2,y+216-half)
                sheet.type(x+center,y+249,f'{side} PX',15,'boldmono',ink,'mm')
        if i < 2:
            sheet.rule(y+283,RULE)
    sheet.finish('上排按原像素展示。下排先缩放完整方形画布，再裁去上下透明边距。')


def details(im):
    sheet = Sheet(2,'局部与透空','STANDARD   /   4X PIXEL STUDIES',1240)
    studies = [
        ('双环镜座与调节塔','OPTIC', (128,177)),
        ('提把长窗与微标','BRIDGE', (174,206)),
        ('钛灰双段与螺旋槽','SLEEVE', (361,219)),
        ('收折两脚架与分离缝','FOLDED PROFILE', (278,234)),
        ('斜切贴腮垫与托底','CHEEKPIECE', (2,214)),
        ('三格弹匣与单窗护圈','MAGAZINE + GUARD', (79,244))]
    tops = (145, 460, 775)
    for i,(title,tag,(left,top)) in enumerate(studies):
        row, col = divmod(i,2)
        x,y = (M,RX)[col],tops[row]
        sheet.header(x,y,f'{i+1:02d}',title,'4X   /   '+tag)
        h = (64,64,89)[row]
        patch = im.crop((left,top,left+CW//4,top+h))
        sheet.box(x,y+26,x+CW,y+26+h*4,LIGHT)
        sheet.place(patch.resize((CW,h*4),Image.Resampling.NEAREST), x,y+26)
    sheet.finish('全部取自凌云双色版成品。每个原始像素显示为 4 × 4 像素，透空处露出灰绿色底。')


def register(file, im):
    """Sample screenshot 03 in the texture frame. A single scale, no per-part fit."""
    src = np.array(Image.open(file).convert('RGB'))
    roi = np.zeros(src.shape[:2],np.uint8)
    roi[325:791,64:1617] = src[325:791,64:1617].max(2) > 8
    _, ids, stats = components(roi)
    subject = ids == (1 + np.argmax(stats[1:,4]))
    # Exclude the overlaid video mark above the forward pad from the comparison.
    subject[615:634,1280:1312] = False
    src[~subject] = 0
    # cv2's origin is the centre of pixel 0. Our coordinates start at its top left.
    hi = 4
    affine = np.float64([[hi*S, 0, hi*X(.5)-.5],
                         [0, hi*S, hi*(Y(.5)-TOP)-.5]])

    def sample(plane):
        result = np.zeros((N,N)+plane.shape[2:],np.uint8)
        warped = cv2.warpAffine(plane,affine,(N*hi,(BOTTOM-TOP)*hi),flags=cv2.INTER_LINEAR)
        result[TOP:BOTTOM] = cv2.resize(warped,(N,BOTTOM-TOP),interpolation=cv2.INTER_AREA)
        return result

    cov = sample(np.uint8(subject)*255)
    photo = sample(src)
    a = np.asarray(im)
    ref, paint = cov >= 128, a[:,:,:3].max(2) > 15
    base = np.array([225,228,223])
    source = np.uint8(np.clip(photo + (255.-cov[:,:,None]) * (base/255.),0,255))
    view = np.uint8(np.floor(source*.5 + np.asarray(composite(im,LIGHT))*.5 + .5))
    diff = np.empty_like(source)
    diff[:] = base
    diff[a[:,:,3] >= 128] = (177,184,181)
    diff[ref & paint] = (60,68,71)
    diff[ref & ~paint] = (22,129,171)
    diff[paint & ~ref] = (208,78,38)
    measures = {
        'ref':file.name, 'ref_sha256':sha(file.read_bytes()),
        'source_mask':'largest 8-connected max(RGB)>8 component in [64,325,1617,791), video mark excluded',
        'test':'projected coverage >= 128 vs max(rendered RGB)>15, empty border excluded',
        'common_scale_xy':S, 'texture_origin_for_source_0_0':[X(0),Y(0)]}
    for label,b in (('whole',(0,0,N,N)),('folded',bounds(948,590,1350,677)),
                    ('sight',bounds(453,328,855,468)),('front',bounds(1323,504,1616,600))):
        x,y,u,v = b
        left, right = ref[y:v,x:u], paint[y:v,x:u]
        counts = dict(intersection=int((left & right).sum()), union=int((left | right).sum()),
                      reference_only=int((left & ~right).sum()), texture_only=int((right & ~left).sum()))
        measures[label] = dict(counts,iou=round(counts['intersection']/counts['union'],6),
                               box_ltrb=list(b))
    return *(Image.fromarray(z) for z in (source,view,diff)),measures


def composite(im, bg):
    result = Image.new('RGB',im.size,bg)
    result.paste(im,mask=im.getchannel('A'))
    return result


def ortho(file, im, info):
    source, blend, diff, stats = register(file,im)
    folded = info['folded']
    sheet = Sheet(3,'正交叠合','RIGHT VIEW   /   SINGLE SCALE   +   TRANSLATION',1226)
    for i,(x,picture,title,tag) in enumerate((
            (M,source,'右视基准','03   /   1 : 1'),
            (RX,blend,'同坐标半透明叠合','50 + 50   /   1 : 1'))):
        sheet.header(x,145,f'0{i+1}',title,tag)
        sheet.box(x,172,x+CW,368,LIGHT)
        sheet.place(picture.crop((0,158,N,354)),x+(CW-N)//2,172)
    sheet.rule(398,RULE)
    sheet.header(M,434,'03','轮廓差异','2X   /   MASK OVERLAY')
    for i,(color,title) in enumerate((('#3c4447','重合'),('#1681ab','仅右视图'),
                                      ('#d04e26','仅贴图'),('#b1b8b5','黑描边'))):
        x = W-M-475+i*119
        sheet.box(x,428,x+14,442,color)
        sheet.type(x+23,434,title,16,'cn',MUTED)
    sheet.box(M,461,W-M,805,LIGHT)
    sheet.place(diff.crop((0,170,512,342)).resize((1024,344),Image.Resampling.NEAREST),
                (W-1024)//2,461)
    sheet.type(M,833,'着色轮廓交并比',17,'bold')
    sheet.type(M+144,834,f"{stats['whole']['iou']:.2%}",20,'boldmono',ACCENT)
    sheet.type(W-M,833,f'X = 17 + (x - 71) x {S:.6f}      Y = 256 + (y - 561.5) x {S:.6f}',
               17,'mono',MUTED,'rm')
    sheet.rule(866,RULE)
    left,top = 276,251
    for i,(x,picture,title) in enumerate(((M,source,'右视图折叠轮廓'),
                                          (RX,composite(im,LIGHT),'贴图折叠轮廓'))):
        sheet.header(x,901,f'0{i+4}',title,'4X   /   SAME FRAME')
        crop = picture.crop((left,top,left+CW//4,top+43))
        sheet.place(crop.resize((CW,172),Image.Resampling.NEAREST), x,927)
        x0 = round(x+(folded['pivot_xy'][0]-left)*4)
        x1 = round(x+(folded['tip_x']-left)*4)
        for start,k in ((x0,1049),(x1,1068)):
            sheet.d.line((start,k,start,1106),fill=ACCENT,width=2)
        sheet.d.line((x0,1098,x1,1098),fill=ACCENT,width=2)
        sheet.type(x0,1126,f'{folded["pivot_xy"][0]:.2f}',17,'boldmono',ACCENT,'mm')
        sheet.type(x1,1126,f'{folded["tip_x"]:.2f}',17,'boldmono',ACCENT,'mm')
        sheet.type((x1+x0)//2,1126,f'{folded["pivot_to_tip_x"]:.2f} PX',17,'boldmono',INK,'mm')
    sheet.finish('底排标注为 512 画布上的横坐标与跨距。交并比按着色面计算，外描边另列。')
    return stats


DMS_BASE = 'DMS-Core/1.7/Textures/Things/'
DMS_FILES = ['Weapons/DMS_AssaultRifle.png', 'Weapons/DMS_BattleRifle.png',
             'Weapons/DMS_MarksmanRifle.png', 'Style/DMS_Weapons/SniperRifle.png',
             'Weapons/DMS_AntiMaterialRifle.png','Weapons/DMS_LightMachineGun.png']
FAMILY = 'Textures/Things/Item/Equipment/WeaponRanged/LingxingBR.png'


def lineup(repo,layers):
    refdir = repo/'ref'
    with (refdir/'manifest.csv').open('r',encoding='utf-8-sig',newline='') as f:
        known = {row['refPath']:row['sha256'].lower() for row in csv.DictReader(f)}
    images,records = {},{}
    for item in DMS_FILES + [FAMILY]:
        rel = DMS_BASE+item if item != FAMILY else item
        path = refdir/rel if item != FAMILY else repo/item
        digest = sha(path.read_bytes())
        if item != FAMILY and digest != known[rel]:
            raise ValueError(f'Not the indexed reference: {rel}')
        im = Image.open(path).convert('RGBA')
        if im.size != (N,N):
            raise ValueError(rel)
        images[item] = im
        records[item] = dict(sha256=digest,source=rel,manifest_verified=item != FAMILY,
                             **tone_stats(im))
    sheet = Sheet(4,'凌星与 DMS 原图对照','FAMILY   /   DMS CORE 1.7   /   NATIVE PIXELS',1430)
    entries = [
        (MODELS[0],'凌月 · 凌云双色'),(FAMILY,'凌星 · 战斗步枪'),
        (DMS_FILES[0],'单兵步枪'),(DMS_FILES[1],'战斗步枪'),
        (DMS_FILES[2],'精确射手步枪'),(MODELS[1],'凌月 · 战术黑铁'),
        (DMS_FILES[3],'狙击步枪'),(MODELS[2],'凌月 · 橄榄军绿'),
        (DMS_FILES[4],'反器材步枪'),(DMS_FILES[5],'轻机枪')]
    sheet.box(W//2,131,W//2+1,1338,RULE)
    expected = []
    for i,(key,title) in enumerate(entries):
        row, col = divmod(i,2)
        x,y = (M,RX)[col],144+row*246
        is_ours = key in layers
        im = layers[key] if is_ours else images[key]
        filename = name(key) if is_ours else Path(key).name
        sheet.header(x,y,f'{i+1:02d}',title,filename)
        if is_ours:
            sheet.type(x+44,y,title,20,'bold',ACCENT)
        _,t,_,b = im.getbbox()
        placed = (x+(CW-N)//2,y+118-(b-t)//2)
        clip = im.crop((0,t,N,b))
        sheet.place(clip,*placed)
        expected.append((filename,placed,clip))
        if col == 0 and row < 4:
            sheet.d.line((M,y+224,W-M,y+224),fill=RULE)
    sheet.finish('仅裁去上下透明边距，保留原图像素。DMS 原图归 AOBA 等作者所有，仅供本地对照。')
    check = Image.open(HERE/SHEETS[3]).convert('RGB')
    positions = {}
    for filename,(x,y),clip in expected:
        box = (x,y,x+clip.width,y+clip.height)
        if check.crop(box).tobytes() != composite(clip,PAPER).tobytes():
            raise ValueError(f'Lineup placement mismatch for {filename}')
        positions[filename] = list(box)
    return dict(references=records, verified_1_to_1_boxes_ltrb=positions)


def verify(repo, registration, catalogue):
    """Repeat builds in clean folders below this draft. Compare raw bytes and hashes."""
    common = ['final/'+name(key) for key in MODELS] + ['texture_metrics.json']
    expected = {rel:(HERE/rel).read_bytes() for rel in common+SHEETS}
    this = Path(__file__).resolve()
    run_list = []
    # Each process sees only its copy of the script on startup. The full builds
    # receive the absolute library root. Neither isolated build gets a ref path.
    for seed,detached in ((173,False),(941,False),(2707,True),(8111,True)):
        with tempfile.TemporaryDirectory(prefix='.proof-',dir=HERE) as tmp:
            home = Path(tmp).resolve()
            if home.parent != HERE:
                raise ValueError('Unexpected build location')
            shutil.copyfile(this,home/this.name)
            args = ['--textures-only'] if detached else ['--repo',str(repo)]
            env = dict(os.environ, PYTHONHASHSEED=str(seed), PYTHONDONTWRITEBYTECODE='1')
            subprocess.run([sys.executable,'-B',this.name,*args],cwd=home,
                           check=True,env=env,stdout=subprocess.PIPE)
            files = common if detached else common+SHEETS
            seen = {p.relative_to(home).as_posix() for p in home.rglob('*') if p.is_file()}
            if seen != set(files+[this.name]):
                raise RuntimeError(f'Unexpected set of files: {seen}')
            actual = {rel:(home/rel).read_bytes() for rel in files}
            tests = {rel:{'bytes_equal':actual[rel]==expected[rel],
                          'sha256':sha(actual[rel]),
                          'sha256_equal':sha(actual[rel])==sha(expected[rel])}
                     for rel in files}
            if not all(row['bytes_equal'] and row['sha256_equal'] for row in tests.values()):
                raise RuntimeError(tests)
            run_list.append(dict(mode='--textures-only' if detached else 'full',
                                 pythonhashseed=seed, script_only_at_start=True, checks=tests))
    report = dict(all_identical=True, comparison='File bytes and SHA-256 against delivered artifacts',
                  generator_sha256=sha(this.read_bytes()),
                  versions=dict(python=platform.python_version(), numpy=np.__version__,
                                pillow=PIL.__version__, opencv=cv2.__version__),
                  delivered={rel:{'bytes':len(data),'sha256':sha(data)}
                             for rel,data in expected.items()},
                  runs=run_list, right_view=registration, lineup=catalogue)
    write_json(HERE/'determinism_report.json', report)
    print('PASS: 2 full + 2 detached builds, byte and SHA-256 equality.')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument('--textures-only',action='store_true',
                       help='Only the three PNGs and pixel metrics. No references or fonts.')
    modes.add_argument('--verify',action='store_true',
                       help='Generate the sheets, rerun 4 clean builds and record their hashes.')
    parser.add_argument('--repo',type=Path,
                        help='Read-only root containing ref, Textures and assets/draft/lingyue_refs.')
    args = parser.parse_args()
    layers = render(HERE/'final')
    info = metrics(layers)
    print('PASS: three RGBA textures, one common silhouette, three clean apertures.')
    if args.textures_only:
        return
    repo = args.repo.resolve() if args.repo else HERE.parents[2]
    showcase(layers)
    details(layers['Standard'])
    reg = ortho(repo/'assets'/'draft'/'lingyue_refs'/RIGHT, layers['Standard'], info)
    catalogue = lineup(repo,layers)
    print('PASS: four proof sheets and all native-size placements.')
    if args.verify:
        verify(repo,reg,catalogue)


if __name__ == '__main__':
    main()

