"""Render the two local A/B proof sheets from the saved RGBA sprites."""
from functools import lru_cache
import json
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from verify import (ROOT, LIVE, RED, CSR, RED_NAMES, RIFLE, REFS, TARGETS, check,
                    sha, output, write_json)

PAPER = '#f2f2ed'
INK = '#1c292c'
FINE = '#50605f'
RULE = '#bac4c0'
UI = '#d3dbd9'
UI2 = '#c5cecc'
TEAL = '#176059'
ACCENT = '#da663c'
WHITE = '#f6f5ed'
MUTED = '#9fb6b2'
A = 'A   现行'
B = 'B   细化'
NAME = ('黑铁', '丛林迷彩', '阅兵迷彩')
CODE = ('BlackIron', 'GreenCamo', 'ParadeCamo')


@lru_cache(None)
def font(family, size):
    name = dict(reg='msyh.ttc', bold='msyhbd.ttc', mono='consola.ttf',
                monob='consolab.ttf', eng='bahnschrift.ttf')[family]
    return ImageFont.truetype('C:/Windows/Fonts/' + name, size)


@lru_cache(None)
def read(path):
    with Image.open(path) as im:
        return im.convert('RGBA')


@lru_cache(None)
def earth(w, h):
    # Identical registration on both sides. The texture is a background only.
    rng = np.random.default_rng(40105)
    base = np.zeros((h, w), np.float32)
    for radius, strength in ((46, 6), (18, 4), (6, 2.2), (2, 1.7), (1, 1.1)):
        z = rng.standard_normal((h//radius+2, w//radius+2)).astype(np.float32)
        base += strength*np.asarray(Image.fromarray(z).resize((w, h), Image.Resampling.BICUBIC))
    base = np.round(base / 2.8) * 2.8
    pixels = [135, 117, 93] + base[..., None] * np.array([1, .96, .85])
    return Image.fromarray(np.uint8(np.clip(pixels, 0, 255)))


class Sheet:
    def __init__(self, width, margin, title, subtitle, sheet_id, size):
        self.w, self.m = width, margin
        self.iw = width - margin * 2
        self.cw = (self.iw - 24) // 2
        self.canvas = Image.new('RGB', (width, 4800), PAPER)
        self.d = ImageDraw.Draw(self.canvas)
        self.proofs = []
        self.plate = sheet_id
        self.rect(0, 0, width, 146, INK)
        for i in range(3):
            x = margin + i*13
            self.d.polygon([(x, 42), (x+7, 26), (x+15, 26), (x+8, 42)], fill=ACCENT)
        self.txt(margin+57, 34, 'STAR CCT   /   TEXTURE REVIEW', 19, MUTED, 'monob')
        self.txt(margin, 90, title, 49, WHITE, 'bold')
        self.txt(width-margin, 41, sheet_id+'   /   '+size+'   RGBA', 22, WHITE, 'mono', right=True)
        self.txt(width-margin, 95, subtitle, 23, MUTED, right=True)
        self.rect(0, 142, width, 4, ACCENT)
        self.y = 146

    def rect(self, x, y, w, h, color):
        self.d.rectangle((x, y, x+w-1, y+h-1), fill=color)

    def txt(self, x, y, text, size=21, color=INK, family='reg', right=False, center=False):
        f = font(family, size)
        b = self.d.textbbox((0, 0), text, font=f)
        if right:
            x -= b[2]
        elif center:
            x -= (b[0]+b[2])//2
        y -= (b[1]+b[3])//2
        self.d.text((x, y), text, font=f, fill=color)

    def heading(self, number, title, note):
        y = self.y + 52
        self.txt(self.m, y, number, 28, TEAL, 'monob')
        self.rect(self.m+49, y-12, 3, 24, ACCENT)
        self.txt(self.m+69, y, title, 29, INK, 'bold')
        self.txt(self.w-self.m, y, note, 20, FINE, right=True)
        self.y += 90

    def plate_label(self, x, y, w, label, detail, version=None):
        col = TEAL if version == B else INK
        if version:
            self.rect(x, y, 106, 37, col)
            self.txt(x+53, y+18, version, 20, WHITE, 'bold', center=True)
            self.txt(x+122, y+18, label, 20, col, 'bold')
        else:
            self.txt(x+1, y+18, label, 20, col, 'bold')
        self.txt(x+w-5, y+18, detail, 18, FINE, 'mono', right=True)

    def place(self, path, x, y, w, h, bg=UI, *, box=None, zoom=1, size=None):
        src = read(path)
        if box is not None:
            piece = src.crop(box)
            if zoom != 1:
                piece = piece.resize((piece.width * zoom, piece.height * zoom), Image.Resampling.NEAREST)
        elif size:
            # Resize the full square, then discard only transparent padding.
            tile = src.resize((size, size), Image.Resampling.LANCZOS)
            piece = tile.crop(tile.getbbox())
        else:
            piece = src.crop(src.getbbox())
        check(piece.width <= w and piece.height <= h, (path, piece.size, w, h))
        if bg == 'mud':
            self.canvas.paste(earth(w, h), (x, y))
        elif bg:
            self.rect(x, y, w, h, bg)
        sx = x + (w-piece.width)//2
        sy = y + (h-piece.height)//2
        bounds = (sx, sy, sx+piece.width, sy+piece.height)
        # Integer straight-alpha composite as an independent readback oracle.
        back = np.asarray(self.canvas.crop(bounds), dtype=np.uint32)
        arr = np.asarray(piece, dtype=np.uint32)
        alpha = arr[..., 3:]
        expected = ((arr[..., :3]*alpha + back*(255-alpha) + 127)//255).astype(np.uint8)
        self.proofs.append((path.name, bounds, sha(expected.tobytes())))
        self.canvas.paste(piece, (sx, sy), piece)

    def doubles(self, files, title, detail, height, bg, box):
        for k, (p, ver) in enumerate(zip(files, (A, B))):
            x = self.m + k*(self.cw+24)
            self.plate_label(x, self.y, self.cw, title, detail, ver)
            self.place(p, x, self.y+37, self.cw, height, bg, box=box)
        self.y += height+54

    def details(self, columns, gap):
        for row, ver in enumerate((A, B)):
            x = self.m
            height = max((box[3]-box[1])*z for files, label, box, z in columns)
            for files, label, box, z in columns:
                w = (box[2]-box[0])*z
                self.plate_label(x, self.y, w, label, str(z)+'x', ver)
                self.place(files[row], x, self.y+37, w, height, UI2, box=box, zoom=z)
                x += w+gap
            check(x-gap == self.w-self.m, x)
            self.y += height + 53

    def thumbnails(self, groups, sizes):
        # Each A/B pair shares a complete soil patch, including the same local noise.
        gap = 20
        wid = (self.iw - (len(groups)-1)*gap)//len(groups)
        for i, (label, pair) in enumerate(groups):
            x, y = self.m + i*(gap+wid), self.y
            self.txt(x, y+14, label, 20, INK, 'bold')
            span = (wid-66)/len(sizes)
            centres = [x+66+round((j+.5)*span) for j in range(len(sizes))]
            for size, cx in zip(sizes, centres):
                self.txt(cx, y+14, str(size)+' px', 19, FINE, 'mono', center=True)
            for k, path in enumerate(pair):
                py = y+40+85*k
                self.canvas.paste(earth(wid, 83), (x, py))
                self.txt(x+30, py+41, 'AB'[k], 23, WHITE, 'monob', center=True)
                for size, cx in zip(sizes, centres):
                    self.place(path, cx-size//2, py, size, 83, None, size=size)
        self.y += 209

    def lineup(self, items, height):
        n = len(items)
        gap = 20 if n != 2 else 24
        wid = (self.iw-gap*(n-1))//n
        for i, (path, label, detail, size) in enumerate(items):
            x = self.m + i*(wid+gap)
            self.plate_label(x, self.y, wid, label, detail)
            self.place(path, x, self.y+37, wid, height, UI, size=size)
        self.y += height+54

    def finish(self, name):
        self.rect(self.m, self.y+18, self.iw, 1, RULE)
        self.txt(self.m, self.y+54, '原图与细化图均取自 PNG。泥地为模拟背景，参考图仅用于本地校样。', 18, FINE)
        self.txt(self.w-self.m, self.y+54, self.plate+'   /   DRAFT', 18, FINE, 'monob', right=True)
        saved = self.canvas.crop((0, 0, self.w, self.y+92))
        path = output(name)
        saved.save(path)
        with Image.open(path) as raw:
            for filename, bounds, ref_hash in self.proofs:
                check(sha(raw.crop(bounds).tobytes()) == ref_hash, (filename, bounds))
        print(name, saved.size, len(self.proofs), 'composites checked')
        return dict(size=list(saved.size), sha256=sha(path.read_bytes()), verified_placements=len(self.proofs))


def red_sheet():
    board = Sheet(2224, 48, '红炮   /   105 mm', '三款涂装  ·  红星与无徽标底图', '01', '1024 x 1024')
    pairs = [(LIVE/n, RED/n) for n in RED_NAMES]
    for block in (0, 1):
        board.heading('01' if not block else '02', '红星涂装' if not block else '无徽标底图',
                      '1∶1 原始像素    /    左侧现行，右侧细化')
        for j in range(3):
            board.doubles(pairs[j+block*3], NAME[j], CODE[j]+('_NoEmblem' if block else ''),
                          208, UI, (0, 402, 1024, 610))
    board.heading('03', '局部切面', '同位置裁切    /    最近邻整数放大')
    board.details([
        (pairs[0], '炮尾与圆形嵌件', (27, 435, 225, 575), 3),
        (pairs[1], '迷彩与红星', (220, 437, 414, 577), 3),
        (pairs[2], '连接段与底托透空', (374, 453, 518, 593), 3),
        (pairs[0], '前端收口', (898, 459, 1013, 564), 4),
    ], 20)
    board.heading('04', '泥地缩略', '标注宽度按整张画布计算    /    A 现行    B 细化')
    board.thumbnails(list(zip(NAME, pairs[:3])), (192, 96, 64))
    board.heading('05', 'DMS 重武器同框', '上两排画布宽 1024 px    /    下排为 512 px 原图')
    board.lineup([(pairs[0][1], '红炮  ·  黑铁细化', '1:1', None),
                  (REFS['2A46'], 'DMS AncientCorps', '2A46    1:1', None)], 220)
    board.lineup([(REFS['RH120L55'], 'DMS Legion', 'RH120L55    0.5x', 1024),
                  (REFS['NorthRedFlag'], 'DMS Legion', 'NorthRedFlag    0.8x', 1024)], 218)
    board.lineup([(REFS['HeavyMachineGun'], 'DMS Core', 'HeavyMachineGun', None),
                  (REFS['Mech_HMG'], 'DMS Core', 'Mech_HMG', None),
                  (REFS['Autocannon'], 'DMS Core', 'Autocannon', None)], 192)
    return board.finish('RedGun_Before_vs_After.png')


def rifle_sheet():
    board = Sheet(1376, 40, 'CS/LR4', '原尺寸  ·  近看细节  ·  泥地缩略', '02', '512 x 512')
    files = (LIVE/RIFLE, CSR/RIFLE)
    board.heading('01', '原尺寸双底色', '1∶1 原始像素    /    两版共用取景与背景')
    for label, bg in [('浅色界面', UI), ('模拟泥地', 'mud')]:
        board.doubles(files, label, '512 px', 176, bg, (0, 170, 512, 346))
    board.heading('02', '泥地缩略', '整张画布等比缩小    /    A 现行    B 细化')
    board.thumbnails([('比例', files)], (256, 144, 96, 64))
    board.heading('03', '局部切面', '同位置裁切    /    最近邻放大 4 倍')
    board.details([(files, '镜身与桥下留白', (117, 194, 283, 245), 4),
                   (files, '收折脚架与前端', (347, 232, 501, 283), 4)], 16)
    board.y += 10
    board.details([(files, '枪托加强筋与握把', (5, 237, 146, 321), 4),
                   (files, '护圈与机身凹槽', (144, 230, 323, 314), 4)], 16)
    board.heading('04', '同系列与 DMS 同框', '全部按 512 px 画布原尺寸展示')
    board.lineup([(files[1], 'CS/LR4  ·  细化', 'CSLR4', None),
                  (REFS['CSLR49'], 'CS/LR49 v2  ·  长镜黑铁', 'Astra', None)], 202)
    board.lineup([(REFS['SniperRifle'], 'DMS Core', 'SniperRifle', None),
                  (REFS['AntiMaterialRifle'], 'DMS Core', 'AntiMaterialRifle', None)], 183)
    board.lineup([(REFS['MarksmanRifle'], 'DMS Core', 'MarksmanRifle', None),
                  (REFS['Lingyue'], '凌月  ·  战术黑铁', 'Astra', None)], 180)
    return board.finish('CSLR4_Before_vs_After.png')


if __name__ == '__main__':
    results = {'RedGun_Before_vs_After.png': red_sheet(), 'CSLR4_Before_vs_After.png': rifle_sheet()}
    path = ROOT/'determinism_report.json'
    if path.exists():
        log = json.loads(path.read_text('utf-8'))
        for n, p in TARGETS.items():
            check(sha(p.read_bytes()) == log['files'][n]['sha256']['delivered'], 'Run verify.py --rebuild first')
        log['sheet_readback'] = results
        log['scripts_sha256'][Path(__file__).name] = sha(Path(__file__).read_bytes())
        write_json('determinism_report.json', log)
