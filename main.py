#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
[ANDROID SÜRÜMÜ — buildozer ile APK yapılır; bilgisayarda da aynı şekilde çalışır]
NOEL ÇİÇEĞİ v17  ·  Düz (pürüzsüz) görüntülü 3 boyutlu yılbaşı odası
===================================================================
Odanın köşesinden bakılan loş, nostaljik bir oda. Görüntü artık noktalardan değil, düz ve pürüzsüz çizilir (en yüksek fps); eski nokta görünümü için --noktali.
Ortada dönen platformda sıfırdan büyüyen pembe-mor çiçek, şömine rafında tek yapraklı "31 EKİM" takvimi, pencerenin solunda mors kitaplığı ("SENİ SEVİYORUM"),
duvarda tablo, şömine + çoraplar, 3B ağaç, kardan adam, hediyeler, katmanlı perdeli pencere ve
"MUTLU YILBAŞLARI LEYLİM" halısı. Ağaçtaki mektuplara tıklayınca notlar açılır.
Hediye kutularına tıklayınca kapak yavaşça aralanır ve her kutudan farklı bir sürpriz çıkar
(hangi kutudan hangisinin çıkacağı her çalıştırmada rastgeledir; 4 kutu): kız ve erkek çocuk (zaman zaman yanaktan öpüşüp
yürümeye devam ederler), tablonun yanına yürüyüp duvara çakılan fotoğraf, kitaplığa tırmanıp sarılan iki kalp, şöminede ısınan ayıcık.

VISUAL STUDIO'DA ÇALIŞTIRMA:
  1) Dosyayı projeye ekle, "Python Environments" penceresinden pygame ve numpy paketlerini kur
     (ya da terminalde: pip install pygame numpy).
  2) F5 ile çalıştır. Video kaydı için ayrıca: pip install imageio imageio-ffmpeg

KOMUTLAR:   python noel_cicegi.py                (varsayılan --dot 3 = 480x286 iç çözünürlük; çok güçlü bilgisayarda --dot 2 daha keskin, takılırsa --dot 4 · --noktali = eski LED-nokta görünümü · --ciceksiz · --foto resim.jpg)
VİDEO:      python noel_cicegi.py --kaydet cicek.mp4 --sure 60
KONTROL:    fare sürükle = döndür · MEKTUBA tıkla = aç/oku (tekrar tıkla = kapat)
            HEDİYE kutusuna tıkla = kapağı aç, sürpriz çıksın (tekrar tıkla = kapat)
            sol duvardaki pirinç KANCAYA tıkla = mors çevirisi ekranın ortasında açılır (tekrar tıkla = kapat)
            boşluk/boş yere tık = yeni çiçek · ← → hız · N geceyi başa sar
            P duraklat · C çiçeği gizle/göster (odayı görmek için) · H yazıları gizle · S ekran görüntüsü · F11 tam ekran · ESC çıkış

NASIL ÇALIŞIR (kısaca): oda ve sabit nesneler açılışta BİR KEZ ışın izlenerek "pişirilir".
Kare başına sadece ışık renkleri, pencere gökyüzü, alevler ve hareketli nesneler yeniden çizilir.
Renk teorisi: soğuk mavi-mor gölgeler + sıcak amber vurgular, film eğrisi.
"""
from __future__ import annotations

import argparse
import base64
import calendar
import heapq
import io
import math
import os
import sys
import time

import numpy as np

os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")


def _dpi_farkindalik():
    """Windows ekran ölçeklemesinde (%125/%150) pencere sonradan yeniden örneklenir; nokta ızgarası kayar, noktalar eksik görünür.
    Pygame başlamadan önce 1:1 piksel iste."""
    if sys.platform != "win32":
        return
    os.environ.setdefault("SDL_WINDOWS_DPI_AWARENESS", "permonitorv2")
    try:
        import ctypes
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(2)
        except Exception:
            ctypes.windll.user32.SetProcessDPIAware()
    except Exception:
        pass


_dpi_farkindalik()
import pygame  # noqa: E402

# ----------------------------------------------------------------------------
# AYARLAR
# ----------------------------------------------------------------------------
WIN_W, WIN_H, FPS = 1440, 860, 60
def _arg(flag, default):
    a = sys.argv
    return int(a[a.index(flag) + 1]) if flag in a[:-1] else default


DOT = 3                                   # iç çözünürlük: her hücre ekranda DOT×DOT px (3 px -> 480x286 hücre; 2 px çok keskin ama yavaş, 4 px daha hızlı)
ANDROID = "ANDROID_ARGUMENT" in os.environ   # APK içinde çalışıyorsa: dokunmatik, tam ekran, telefon için daha seyrek bulut
ANDROID_CELLS = 360                       # telefonda yatay hücre sayısı: küçültürsen (ör. 300) hızlanır, büyültürsen netleşir
SP = 2.0 if ANDROID else max(_arg("--dot", DOT), 1) / 2.0     # hareketli nesnelerde nokta aralığı çarpanı: kaba noktada daha seyrek bulut yeter
PLANT_S = 0.62                            # çiçeğin ekrandaki ölçeği (1 = eski büyüklük; küçüldükçe oda daha çok görünür)
Q = 1.3 / SP ** 0.8                       # bitki nokta yoğunluğu çarpanı
CAM_DIST, CAM_YAW, PITCH, K_SCALE, TARGET_Y = 5.6, 0.95, 0.34, 1.25, 1.1
ROT_SPEED, MAIN_T, HOLD_TIME, FADE_TIME, DAY_LEN = 0.28, 4.2, 42.0, 1.8, 100.0
TAU = 2.0 * math.pi
FLOOR_Y, WALL_Z, WALL_X, CEIL_Y = -0.30, 3.5, -4.0, 4.4          # köşe oda: zemin, pencere duvarı, şömine duvarı, tavan
WX0, WX1, WY0, WY1 = -1.15, 0.65, 1.2, 3.0                       # pencere camı
TIE_Y = WY0 + 0.45 * (WY1 - WY0)
KIND_STEM, KIND_FLOWER, KIND_SOLID, KIND_LIGHT, KIND_PETAL = range(5)

# Ağaçtaki mektupların notları (istediğini değiştir; {yil} yeni yılı yazar). Her mektup bir not açar.
NOTLAR = [
    "Leylim, yılın son günlerinde aklıma en çok seninle geçen sıradan anlar geliyor. Bir sohbet, bir gülüş... {yil}'de bunlardan çok olsun.",
    "Bazı insanlar bir odayı sessizce ısıtır. Sen yanımdayken her yer biraz daha ev gibi geliyor. {yil} sana iyi gelsin.",
    "{yil}'den büyük şeyler beklemiyorum. Sabahları güzel haberler, akşamları uzun sohbetler ve biraz kahkaha yeter.",
    "Bu yıl beni güldürdüğün, dinlediğin ve sabrettiğin her an için teşekkür ederim. Bende hep güzel bir hatıra olarak kalacaklar.",
    "Kış gecesinde pencereden bakınca her şey sessiz ve huzurlu. {yil}'nin sana huzur, sağlık ve küçük güzel sürprizler getirmesini diliyorum.",
]

PALETTE = np.array([[255, 120, 190], [236, 88, 170], [175, 135, 255], [128, 84, 238], [255, 188, 232]], float)
BULB_COLORS = [(255, 60, 60), (80, 255, 110), (255, 210, 80), (90, 160, 255), (255, 110, 220)]
G0, G1 = np.array([48.0, 150.0, 68.0]), np.array([150.0, 230.0, 128.0])     # sap: koyu -> açık yeşil


# ----------------------------------------------------------------------------
# YARDIMCILAR
# ----------------------------------------------------------------------------
def unit(v):
    v = np.asarray(v, float)
    return v / (np.linalg.norm(v, axis=-1, keepdims=True) + 1e-12)


def smooth(x):
    x = np.clip(x, 0.0, 1.0)
    return x * x * (3.0 - 2.0 * x)


def lerp(a, b, t):
    return a + (b - a) * t


def rot_y(P, a):
    c, s = math.cos(a), math.sin(a)
    P = np.asarray(P, float)
    return np.stack([P[..., 0] * c + P[..., 2] * s, P[..., 1], -P[..., 0] * s + P[..., 2] * c], -1)


def disc_pts(rng, n, r):
    """Yarıçapı r olan diskte düzgün dağılmış n nokta (x, z)."""
    rr, a = r * np.sqrt(rng.random(n)), rng.uniform(0, TAU, n)
    return rr * np.cos(a), rr * np.sin(a)


def up_normals(n):
    return np.tile([0.0, 1.0, 0.0], (n, 1))


# ----------------------------------------------------------------------------
# NOKTA BULUTU  (konum + albedo + normal + büyüme/titreşim/parlaklık özellikleri)
# ----------------------------------------------------------------------------
class Cloud:
    """kind: 0 sap/yaprak · 1 çiçek · 2 katı · 3 ışık · 4 taç yaprak.
    Konum = P + off * büyüme(tb, bd). rot=1: platformla birlikte döner. wnd: rüzgârda sallanma."""
    DEFAULTS = dict(tb=-10.0, bd=0.0, kind=KIND_SOLID, shade=1.0, twa=0.0, twf=0.0, twp=0.0,
                    emit=0.0, gloss=0.0, rot=0, wnd=0.0)

    def __init__(self, rng, parts=None, k=1.0):
        self.rng, self.parts, self.k = rng, parts or [], k          # k: şekillerin nokta yoğunluğu (hareketli bulutlarda 1/SP)

    def add(self, P, color, nrm=None, off=None, **kw):
        P = np.asarray(P, float).reshape(-1, 3)
        n = len(P)
        if n == 0:
            return
        d = {"P": P, "col": np.broadcast_to(np.asarray(color, float) / 255.0, (n, 3)),
             "nrm": np.zeros((n, 3)) if nrm is None else np.broadcast_to(np.asarray(nrm, float), (n, 3)),
             "off": np.zeros((n, 3)) if off is None else np.asarray(off, float)}
        for k, v in self.DEFAULTS.items():
            d[k] = np.broadcast_to(np.asarray(kw.pop(k, v), float), (n,))
        if kw:
            raise TypeError(f"bilinmeyen nokta özelliği: {list(kw)}")
        if d["twa"].any() and not d["twf"].any():                      # titreşim hızı/fazı yoksa rastgele
            d["twf"], d["twp"] = self.rng.uniform(0.6, 2.6, n), self.rng.uniform(0, TAU, n)
        self.parts.append(d)

    @staticmethod
    def join(rng, *clouds):
        return Cloud(rng, [p for c in clouds for p in c.parts])

    def pack(self):
        return {k: np.concatenate([p[k] for p in self.parts]) for k in self.parts[0]}

    def move(self, fpos, fdir):
        """Sabit bir bulutu taşı/döndür (konum ve normaller)."""
        for p in self.parts:
            p["P"], p["nrm"] = fpos(p["P"]), fdir(p["nrm"])
        return self

    # ---- şekiller ----
    def sphere(self, c, r, n, color, squash=(1, 1, 1), **kw):
        n = max(8, int(n * self.k * self.k))
        i = np.arange(n) + 0.5
        y = 1 - 2 * i / n
        rad = np.sqrt(np.maximum(0, 1 - y * y))
        d = np.stack([rad * np.cos(i * 2.399963), y, rad * np.sin(i * 2.399963)], 1)
        sq = np.asarray(squash, float)
        self.add(np.asarray(c, float) + d * r * sq, color, nrm=unit(d / sq), **kw)

    def box(self, c, size, color, step=0.03, yaw=0.0, ribbon=None, rib_w=0.07, top=True, **kw):
        """Üst + 4 yan yüz (top=False: üstü açık); ribbon verilirse çapraz kurdele."""
        h = np.asarray(size, float) / 2
        faces = [((-h[0], h[1], -h[2]), (2 * h[0], 0, 0), (0, 0, 2 * h[2]), (0, 1, 0)),
                 ((-h[0], -h[1], -h[2]), (2 * h[0], 0, 0), (0, 2 * h[1], 0), (0, 0, -1)),
                 ((-h[0], -h[1], h[2]), (2 * h[0], 0, 0), (0, 2 * h[1], 0), (0, 0, 1)),
                 ((-h[0], -h[1], -h[2]), (0, 0, 2 * h[2]), (0, 2 * h[1], 0), (-1, 0, 0)),
                 ((h[0], -h[1], -h[2]), (0, 0, 2 * h[2]), (0, 2 * h[1], 0), (1, 0, 0))]
        P, N, C = [], [], []
        for o, ua, va, nr in faces[0 if top else 1:]:
            o, ua, va = map(np.asarray, (o, ua, va))
            nu, nv = (max(2, int(np.linalg.norm(v) / step)) for v in (ua, va))
            a, b = np.meshgrid(np.linspace(0, 1, nu), np.linspace(0, 1, nv))
            a, b = a.reshape(-1, 1), b.reshape(-1, 1)
            P.append(o + a * ua + b * va)
            N.append(np.tile(nr, (len(a), 1)))
            on = ((np.abs(a - 0.5) < rib_w / max(np.linalg.norm(ua), 1e-6)) |
                  (np.abs(b - 0.5) < rib_w / max(np.linalg.norm(va), 1e-6)))
            C.append(np.where(on, np.array(ribbon if ribbon is not None else color, float), np.array(color, float)))
        P, N, C = map(np.concatenate, (P, N, C))
        self.add(rot_y(P, yaw) + np.asarray(c, float), C * self.rng.uniform(0.93, 1.05, (len(P), 1)), nrm=rot_y(N, yaw), **kw)

    def cyl(self, c, r, h, step, color, caps=True, **kw):
        step /= self.k
        n_th, n_h = max(8, int(TAU * r / step)), max(2, int(h / step))
        th, yy = (a.ravel() for a in np.meshgrid(np.linspace(0, TAU, n_th, endpoint=False), np.linspace(0, h, n_h)))
        c = np.asarray(c, float)
        self.add(np.stack([r * np.cos(th), yy, r * np.sin(th)], 1) + c, color,
                 nrm=np.stack([np.cos(th), 0 * th, np.sin(th)], 1), **kw)
        if caps:
            x, z = disc_pts(self.rng, max(6, int(math.pi * r * r / step ** 2)), r)
            self.add(np.stack([x, np.full(len(x), h), z], 1) + c, color, nrm=up_normals(len(x)), **kw)


class Branch:
    """Eğri dal:  p(s) = p0 + d*L*s + bend*s²"""

    def __init__(self, p0, d, L, bend, t0, dur):
        self.p0, self.d, self.L = np.asarray(p0, float), unit(d), float(L)
        self.bend, self.t0, self.dur = np.asarray(bend, float), float(t0), float(dur)

    def pos(self, s):
        s = np.asarray(s, float)[..., None]
        return self.p0 + self.d * self.L * s + self.bend * s * s

    def tan(self, s):
        s = np.asarray(s, float)[..., None]
        return unit(self.d * self.L + 2.0 * self.bend * s)

    @property
    def t_end(self):
        return self.t0 + self.dur


# Gömülü tablo fotoğrafı (104x148 JPEG, base64). Kendi fotoğrafın için:  --foto resim.jpg
FOTO_JPG = (
    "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"
)


# Hediyeden çıkan yürüyen fotoğraf (176x125 JPEG, base64)
FOTO2_JPG = (
    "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"
    "obR7ec/hTA//2Q=="
)


# ----------------------------------------------------------------------------
# BİTKİ  (büyük, beş yapraklı pembe-mor çiçekler)
# ----------------------------------------------------------------------------
H_PT = 0.031 * SP / 1.5                                   # nokta aralığı (dünya birimi): ~0.8 hücre -> yırtık/kırık yok
_PET = {}


def petal_template(size):
    """Boyuta uyarlanmış taç yaprak örnekleri: (t: merkezden uzaklık, lat: yanal konum, s: -1..1).
    Büyük çiçek daha çok nokta alır, böylece her boyutta aralık aynı kalır."""
    key = round(float(size), 2)
    if key not in _PET:
        out = []
        for t in np.linspace(0.12, 0.99, max(7, int(0.87 * key / H_PT))):
            w = 0.35 * math.sqrt(max(0.0, 1 - ((t - 0.58) / 0.46) ** 2))
            n = max(1, round(2 * w * key / H_PT))
            for k in range(n):
                s = 0.0 if n == 1 else (-1 + 2 * k / (n - 1)) * 0.9
                out.append((t, s * w, s))
        _PET[key] = np.array(out)
    return _PET[key]


YELLOW, CENTER_GOLD, STAMEN = np.array([255.0, 176.0, 56.0]), np.array([255.0, 200.0, 70.0]), np.array([255.0, 244.0, 190.0])


def flower_points(rng, anc, out_dir, size, base):
    """Her çiçek için 5 yapraklı taç + altın merkez + organ noktaları. -> (konum ofsetleri, normaller, renkler)"""
    F = len(anc)
    nrm = unit(out_dir * 1.3 + unit(rng.normal(size=(F, 3))) * 0.35 + np.array([0, 0.3, 0]))
    uu = unit(np.cross(nrm, unit(rng.normal(size=(F, 3)))))
    vv = np.cross(nrm, uu)
    ang = TAU * np.arange(10) / 10
    P_all, N_all, C_all = [], [], []
    for f in range(F):
        PT = petal_template(size[f])
        nd = int(np.clip(34 * size[f] / 0.4, 16, 36))                                  # merkez disk yoğunluğu
        kd = np.arange(nd)
        rd = 0.20 * np.sqrt((kd + 0.5) / nd)
        ad = kd * 2.39996
        r0 = rng.uniform(0, TAU)
        pts, nrs, cols = [], [], []
        layers = [(1.0, 0.0, 0.0, 1.0)]                                                # (ölçek, yükseklik, açı kayması, parlaklık)
        if size[f] > 0.27:
            layers.append((0.62, 0.07, TAU / 10, 1.08))                                # ikinci, daha kapalı iç katman: dolgun/kadife görünüm
        for sc_l, lift, a_sh, br_l in layers:
            PTl = PT if sc_l == 1.0 else petal_template(size[f] * sc_l)
            tl, latl, sl = PTl[:, 0:1], PTl[:, 1:2], PTl[:, 2:3]
            cupl = (0.30 * tl ** 2 - 0.16 * np.maximum(0, tl - 0.82) + 0.05 * sl * sl) * (1.0 + 0.9 * (sc_l < 1)) \
                + 0.045 * np.sin(sl * 7.0) * smooth((tl - 0.55) * 2.2) * (sc_l == 1.0)           # dış yaprak ucunda hafif dalgalı kenar
            for i in range(5):
                a = r0 + a_sh + TAU * i / 5 + rng.normal() * 0.05
                dr, lt = math.cos(a) * uu[f] + math.sin(a) * vv[f], -math.sin(a) * uu[f] + math.cos(a) * vv[f]
                pts.append(size[f] * (sc_l * (tl * dr + latl * lt) + (cupl + lift) * nrm[f]))
                nrs.append(unit(nrm[f] - dr * 0.55 * tl + lt * (0.3 * sl) + 0.001))
                c = lerp(np.array([255.0, 228.0, 246.0]), base[f], smooth(tl * 1.35))
                c = lerp(c, YELLOW, 1.0 - smooth(tl / 0.34))                              # sarı boğaz
                rim = smooth((tl - 0.8) * 5)
                c = c * (1 - 0.22 * rim) + np.array([140.0, 80.0, 220.0]) * 0.2 * rim     # uçta mor ton
                cols.append(c * br_l * (1 - 0.38 * smooth((np.abs(sl) - 0.55) / 0.45)) * (1 + 0.14 * (np.abs(sl) < 0.1)) * rng.uniform(0.92, 1.06))
        disc = rd[:, None] * (np.cos(ad)[:, None] * uu[f] + np.sin(ad)[:, None] * vv[f])
        pts.append(size[f] * (disc + 0.10 * nrm[f]))
        nrs.append(np.tile(nrm[f], (nd, 1)))
        cols.append(np.tile(CENTER_GOLD, (nd, 1)) * (0.85 + 0.3 * (rd[:, None] < 0.1)))
        pts.append(size[f] * (0.27 * (np.cos(ang)[:, None] * uu[f] + np.sin(ang)[:, None] * vv[f]) + 0.14 * nrm[f]))
        nrs.append(np.tile(nrm[f], (10, 1)))
        cols.append(np.tile(STAMEN, (10, 1)))
        P_all.append(np.concatenate(pts)); N_all.append(np.concatenate(nrs)); C_all.append(np.concatenate(cols))
    return P_all, N_all, C_all


class Plant:
    def __init__(self, seed):
        rng = np.random.default_rng(seed)
        cl = Cloud(rng)
        H = self.H = float(rng.uniform(2.35, 2.55))
        ph = float(rng.uniform(0, TAU))
        flowers, buds = [], []

        def env(u):
            u = np.clip(u, 0, 1)
            return 0.95 * np.sin(np.pi * u ** 0.8) ** 0.8 * (1 + 0.2 * np.cos(TAU * 2.4 * u + ph))

        def ao_of(P):                                              # içe doğru kararma (kendi gölgesi)
            return np.clip(0.62 + 0.5 * np.hypot(P[:, 0], P[:, 2]) / (env(P[:, 1] / H) + 0.3), 0.62, 1.1)

        def stem(br, c0, c1, step=0.036, strands=((0, 0, 0, 1.0),), amp=0.06):
            n = max(3, int(br.L / (step * 0.85 * SP / 1.5)) + 1)
            s = np.linspace(0, 1, n)
            P, col = br.pos(s), (c0[None] * (1 - s[:, None]) + c1[None] * s[:, None]) * rng.uniform(0.88, 1.1, (n, 1))
            for ox, oy, oz, smax in strands:
                m = s <= smax
                Qp = P[m] + np.array([ox, oy, oz])
                cl.add(Qp, col[m], nrm=unit(np.stack([Qp[:, 0], np.full(len(Qp), 0.35), Qp[:, 2]], 1) + 1e-6),
                       tb=(br.t0 + br.dur * s)[m], kind=KIND_STEM, shade=ao_of(Qp), twa=amp, gloss=0.12, rot=1, wnd=1.0)

        def leaf(br, size=1.0):
            ns, nl = max(10, int(br.L / H_PT * 0.6)), 8
            s = np.linspace(0, 1, ns)
            P, Tn = br.pos(s), br.tan(s)
            side = unit(np.cross(Tn, np.array([0.0, 1.0, 0.1])) + 1e-6)
            up = unit(np.cross(side, Tn))
            w = 0.11 * size * np.sin(np.pi * s ** 0.85) ** 0.8
            for k in np.linspace(-1, 1, nl):
                c = lerp(np.array([22.0, 92.0, 44.0]), np.array([82.0, 178.0, 90.0]), s[:, None])
                cl.add(P + side * (k * w)[:, None] + up * (2.1 * (k * w) ** 2)[:, None],
                       c * (1.25 if abs(k) < 0.01 else 1.0) * rng.uniform(0.9, 1.08, (ns, 1)),
                       nrm=unit(up + side * (k * 0.5)), tb=br.t0 + br.dur * s, kind=KIND_STEM,
                       gloss=0.25, twa=0.04, rot=1, wnd=1.0)

        def spawn(par, sa, d, L, bend, kdur=1.4):
            return Branch(par.pos(sa), d, L, bend, par.t0 + par.dur * sa, 0.45 + kdur * L)

        def add_flower(P, size, t):
            out = np.array([P[0], 0.0, P[2]])
            nr = np.linalg.norm(out)
            flowers.append((np.asarray(P, float), out / nr if nr > 1e-6 else np.array([1.0, 0, 0]), size, t + rng.uniform(0, 0.3)))

        def dirv(az, el):
            return [math.cos(az) * math.cos(el), math.sin(el), math.sin(az) * math.cos(el)]

        def rnd_dir(par, s, w=0.8, lift=0.25):
            return unit(par.tan(s) * 0.5 + unit(rng.normal(size=3)) * w + np.array([0, lift, 0]))

        main = Branch(np.zeros(3), [0.02, 1, -0.015], H, [0.14, 0.0, -0.09], 0.0, MAIN_T)
        stem(main, G0 * 0.8, G1 * 0.8, strands=((0, 0, 0, 1.0), (0.026, 0, 0, 0.85), (0, 0, 0.026, 0.6), (-0.02, 0, -0.02, 0.4)))
        for _ in range(11):                                                       # taban yaprakları
            az, L = float(rng.uniform(0, TAU)), float(rng.uniform(0.55, 0.95))
            hz = np.array([math.cos(az), 0, math.sin(az)])
            leaf(spawn(main, float(rng.uniform(0.02, 0.30)), dirv(az, float(rng.uniform(0, 0.7))), L,
                       hz * 0.12 * L + np.array([0, -0.4 * L, 0]), 0.9), 1.0 + 0.3 * rng.random())
        n1 = 9
        for i in range(n1):                                                       # ana dallar -> alt dallar -> tomurcuklar
            u = float(np.clip(0.22 + 0.76 * (i + rng.uniform(-0.3, 0.3)) / (n1 - 1), 0.2, 0.99))
            az, el = ph + i * 2.39996 + float(rng.uniform(-0.3, 0.3)), float(rng.uniform(0.35, 1.0))
            hz = np.array([math.cos(az), 0, math.sin(az)])
            L = (0.55 * float(env(u)) + 0.18) / max(math.cos(el), 0.35)
            b1 = spawn(main, u, dirv(az, el), L, hz * 0.08 * L + np.array([0, -0.10 * L, 0]))
            stem(b1, G0, G1, 0.04)
            add_flower(b1.pos(1.0), rng.uniform(0.36, 0.44), b1.t_end)
            if rng.random() < 0.7:
                leaf(spawn(b1, 0.12, [hz[0], 0.5, hz[2]], 0.38, [0, -0.15, 0], 0.7), 0.6)
            for sa2 in np.sort(rng.uniform(0.3, 1.0, rng.integers(2, 4))):
                L2 = float(rng.uniform(0.34, 0.6)) * (1.15 - 0.45 * float(sa2))
                b2 = spawn(b1, sa2, rnd_dir(b1, sa2), L2, np.array([rng.normal() * 0.05 * L2, -0.18 * L2, rng.normal() * 0.05 * L2]))
                stem(b2, G0 * 1.05, G1, 0.04)
                add_flower(b2.pos(1.0), rng.uniform(0.29, 0.35), b2.t_end)
                for sa3 in np.sort(rng.uniform(0.4, 1.0, rng.integers(1, 2))):
                    L3 = float(rng.uniform(0.18, 0.34))
                    b3 = spawn(b2, sa3, rnd_dir(b2, sa3, 0.9, 0.2), L3, np.array([rng.normal() * 0.04 * L3, -0.2 * L3, rng.normal() * 0.04 * L3]))
                    stem(b3, G0 * 1.1, G1 * 1.05, 0.035)
                    if rng.random() < 0.55:
                        add_flower(b3.pos(1.0), rng.uniform(0.2, 0.26), b3.t_end)
                    else:
                        buds.append((b3.pos(1.0), b3.t_end))
        for _ in range(9):                                                        # ince sarkan teller
            az, L = float(rng.uniform(0, TAU)), float(rng.uniform(0.9, 1.5))
            hz = np.array([math.cos(az), 0, math.sin(az)])
            bw = spawn(main, float(rng.uniform(0.35, 0.95)), dirv(az, float(rng.uniform(0.05, 0.45))), L,
                       hz * 0.1 * L + np.array([0, -0.35 * L, 0]), 1.1)
            stem(bw, np.array([90.0, 150.0, 100.0]), np.array([150.0, 200.0, 150.0]), 0.04, amp=0.1)
            add_flower(bw.pos(1.0), rng.uniform(0.12, 0.16), bw.t_end)
            buds.append((bw.pos(0.8), bw.t0 + bw.dur * 0.8))

        # çiçekler
        anc, outv, size, tbl = (np.array([f[i] for f in flowers]) for i in range(4))
        pr = np.stack([np.full(len(anc), 0.30), np.full(len(anc), 0.18), 0.22 + 0.2 * np.clip(anc[:, 1] / H, 0, 1),
                       0.22 + 0.1 * np.clip(anc[:, 1] / H, 0, 1), np.full(len(anc), 0.08)], 1)
        pick = np.minimum((rng.random((len(anc), 1)) > np.cumsum(pr / pr.sum(1, keepdims=True), 1)).sum(1), 4)
        base = PALETTE[pick]
        Pf, Nf, Cf = flower_points(rng, anc, outv, size, base)
        NP = np.array([len(p) for p in Pf])                                       # çiçek başına nokta sayısı (boyuta göre)
        cl.add(np.repeat(anc, NP, 0), np.clip(np.concatenate(Cf), 0, 255), nrm=np.concatenate(Nf), off=np.concatenate(Pf),
               tb=np.repeat(tbl, NP), bd=np.repeat(1.3 + rng.uniform(0, 0.6, len(anc)), NP), kind=KIND_FLOWER,
               shade=np.repeat(ao_of(anc), NP), twa=0.12, gloss=0.22, emit=0.1, rot=1, wnd=1.0)
        for P, t0 in buds:                                                        # tomurcuklar + çanak yaprak
            c = np.array([205.0, 130.0, 190.0]) if rng.random() < 0.6 else np.array([150.0, 110.0, 235.0])
            cl.sphere(P + np.array([0, 0.03, 0]), rng.uniform(0.04, 0.065), int(14 * Q), c * rng.uniform(0.9, 1.1),
                      tb=t0, kind=KIND_FLOWER, shade=ao_of(np.array([P]))[0], gloss=0.3, rot=1, wnd=1.0)
            cl.sphere(P - np.array([0, 0.02, 0]), 0.03, 6, np.array([60.0, 150.0, 72.0]), tb=t0, kind=KIND_STEM, rot=1, wnd=1.0)
        self.cloud, self.fl_anchor, self.fl_color, self.fl_n = cl, anc, base / 255.0, len(anc)
        self.t_grow = float((tbl + 1.9).max())


# ----------------------------------------------------------------------------
# PLATFORM  (alçak podyum, dönen üst disk, kenarda renkli Noel ampulleri)
# ----------------------------------------------------------------------------
def make_platform(rng):
    cl = Cloud(rng)
    RP, TH = 1.2, 0.18
    S = SP                                                              # kaba noktada daha seyrek halka/aralık

    def ring(r, y, step, color, shade=1.0, side=False, gloss=0.3, grain=0.0, rot=1):
        n = max(8, int(TAU * r / (step * S)))
        a = np.linspace(0, TAU, n, endpoint=False)
        nr = np.stack([np.cos(a), 0 * a, np.sin(a)], 1) if side else up_normals(n)
        cl.add(np.stack([r * np.cos(a), np.full(n, y), r * np.sin(a)], 1),
               np.array(color, float) * (1 + grain * np.sin(a * 9 + r * 7))[:, None] * rng.uniform(0.96, 1.04, (n, 1)),
               nrm=nr, shade=shade, gloss=gloss, rot=rot)

    for r in np.arange(0.12, RP, 0.03 * S):
        ring(float(r), 0.0, 0.016, (112, 74, 46), grain=0.14)
    ring(RP, 0.0, 0.03, (255, 214, 130), gloss=0.8)
    ring(RP - 0.04, 0.0, 0.03, (235, 178, 100), gloss=0.7)
    for k in range(12):                                                 # dönen desen için ışınlar
        a, r = TAU * k / 12, np.arange(0.1, RP, 0.04)
        cl.add(np.stack([r * math.cos(a), np.full_like(r, 0.004), r * math.sin(a)], 1), np.array([170.0, 118.0, 66.0]),
               nrm=up_normals(len(r)), gloss=0.4, rot=1)
    for j, y in enumerate(np.arange(-0.02, -TH - 0.001, -0.03 * S)):
        ring(RP, float(y), 0.03, (170, 118, 74), max(0.55, 1.0 - 0.1 * j), side=True, gloss=0.35)
    for y in np.arange(-TH - 0.04, FLOOR_Y + 0.02, -0.03 * S):              # alçak podyum gövdesi
        ring(1.04, float(y), 0.03, (122, 86, 58), 0.85, side=True)
    ring(1.04, -TH - 0.05, 0.03, (214, 160, 84), side=True, gloss=0.6)
    for r in np.arange(0.9, 1.16, 0.04 * S):
        ring(float(r), FLOOR_Y + 0.015, 0.04, (110, 80, 54), 0.9)
    ring(1.16, FLOOR_Y + 0.03, 0.03, (150, 108, 70), 0.9, side=True)
    x, z = disc_pts(rng, 260, RP)                                       # yıldız tozu
    cl.add(np.stack([x, np.full(260, 0.01), z], 1), np.array([255.0, 225.0, 170.0]), nrm=up_normals(260), twa=0.9, emit=0.12, rot=1)
    x, z = disc_pts(rng, 110, 0.22)                                     # yosun
    cl.add(np.stack([x, rng.uniform(0.01, 0.07, 110), z], 1), np.array([62.0, 150.0, 74.0]) * rng.uniform(0.7, 1.1, (110, 1)),
           nrm=unit(rng.normal(size=(110, 3)) + [0, 1.5, 0]), rot=1)
    for k in range(20):                                                 # Noel ampulleri
        a = TAU * k / 20
        cx_, cz_ = (RP + 0.03) * math.cos(a), (RP + 0.03) * math.sin(a)
        P = np.array([[cx_, 0.05, cz_], [cx_, 0.085, cz_], [cx_ * 1.02, 0.05, cz_ * 1.02], [cx_, 0.065, cz_ * 1.01]])
        cl.add(P, np.array(BULB_COLORS[k % 5], float), nrm=unit(P * [1, 0.2, 1]), kind=KIND_LIGHT, emit=1.25, twa=0.7, rot=1,
               twf=rng.uniform(1.2, 3.2), twp=rng.uniform(0, TAU))
    return cl


# ----------------------------------------------------------------------------
# SABİT NESNELER  (açılışta bir kez pişirilir)
# ----------------------------------------------------------------------------
TREE_X, TREE_Z, TREE_S = 0.8, 2.45, 0.8
TREE_TOP = FLOOR_Y + 4.25
LAMP_POS = np.array([1.6, 2.0, -1.2])
FP_ZC, FP_S = -1.35, 0.8                       # şöminenin sol duvardaki merkezi ve ölçeği
SNOW_X, SNOW_Z, SNOW_S = 2.05, 2.95, 0.72
CAL_ORG, CAL_W, CAL_H, CAL_Y0 = np.array([-3.55, 0.0, FP_ZC]), 0.52, 0.47, 0.85   # tek yapraklı "31 EKİM" takvimi: şömine rafında, kız portresinin altında
D = 2.6                                        # sabit nesnelerde nokta yoğunluğu çarpanı (açılışta bir kez pişer, kare süresine etkisi yok)
RED, WHITE = np.array([205.0, 30.0, 42.0]), np.array([245.0, 245.0, 245.0])


def tree_radius(y):
    return np.clip((TREE_TOP - 0.55 - y) * 0.29, 0.0, 1.3)


# Ağaçtaki mektuplar: (tepeden aşağı mesafe, kameraya bakan yönden açı kayması)
LETTER_SLOTS = [(1.25, 0.22), (1.9, -0.48), (2.55, 0.5), (3.15, -0.12), (3.7, -0.62)]
_CAM_XZ = (CAM_DIST * math.cos(PITCH) * math.sin(CAM_YAW), -CAM_DIST * math.cos(PITCH) * math.cos(CAM_YAW))
THETA0 = math.atan2(_CAM_XZ[1] - TREE_Z, _CAM_XZ[0] - TREE_X)
TREE_BASE = np.array([TREE_X, FLOOR_Y, TREE_Z])
PAPERS = [(240, 226, 200), (246, 214, 222), (214, 226, 246), (236, 238, 206), (246, 226, 206)]


def letter_centers():
    """Mektupların ağaç yerel koordinatındaki merkezleri (ölçeklenmemiş)."""
    out = []
    for dy, dth in LETTER_SLOTS:
        y = TREE_TOP - dy
        r = tree_radius(y) + 0.14
        out.append((TREE_X + r * math.cos(THETA0 + dth), y, TREE_Z + r * math.sin(THETA0 + dth)))
    return np.array(out)


LETTER_WORLD = TREE_BASE + TREE_S * (letter_centers() - TREE_BASE)        # tıklama için dünya konumları


def add_letters(cl, rng):
    """Dallardan ipekle sarkan, kırmızı mühürlü zarflar (mühürler yanıp söner: tıklanabilir)."""
    rgt, nq = np.array([math.cos(CAM_YAW), 0, math.sin(CAM_YAW)]), np.array([math.sin(CAM_YAW), 0, -math.cos(CAM_YAW)])
    w, h, st = 0.36, 0.24, 0.011
    gu, gv = np.meshgrid(np.arange(-w / 2, w / 2 + st, st), np.arange(-h / 2, h / 2 + st, st))
    u, v = gu.ravel(), gv.ravel()
    edge = h / 2 - 0.58 * h * (1 - np.abs(u) / (w / 2))                         # kapak ucu çizgisi
    low = -h / 2 + 0.45 * h * (1 - np.abs(u) / (w / 2))                         # alt köşelerden gelen çizgiler
    border = (np.abs(u) > w / 2 - st) | (np.abs(v) > h / 2 - st)
    lines = (np.abs(v - edge) < 0.8 * st) | ((np.abs(v - low) < 0.8 * st) & (v < edge))
    for c, paper in zip(letter_centers(), PAPERS):
        a = rng.uniform(-0.18, 0.18)
        uu, vv = u * math.cos(a) - v * math.sin(a), u * math.sin(a) + v * math.cos(a)
        col = np.tile(np.array(paper, float), (len(u), 1)) * np.where(v > edge, 0.92, 1.0)[:, None]
        col[lines] = (150, 110, 80)
        col[border] = (200, 170, 120)
        cl.add(c + uu[:, None] * rgt + vv[:, None] * [0, 1, 0], col, nrm=nq, gloss=0.05)
        sx, sy = disc_pts(rng, 70, 0.035)                                        # kırmızı mühür
        sa = np.array([0.0, -0.02])
        cl.add(c + (sx[:, None]) * rgt + (sy[:, None] + sa[1]) * [0, 1, 0] + nq * 0.012, (200, 28, 44), nrm=nq, kind=KIND_LIGHT,
               emit=0.9, twa=0.6, twf=rng.uniform(1.3, 2.0), twp=rng.uniform(0, TAU))
        t = np.linspace(0, 0.2, 20)                                              # altın ip
        cl.add(c + [0, h / 2, 0] + t[:, None] * [0, 1, 0], (230, 190, 90), nrm=nq, emit=0.1)


def make_tree(rng):
    cl = Cloud(rng)
    cx, cz, y0 = TREE_X, TREE_Z, FLOOR_Y
    for k in range(5):                                                         # 5 katlı dal koniler
        ya, h, R = TREE_TOP - 0.5 - 0.62 * k, 1.02 + 0.03 * k, 0.5 + 0.17 * k
        n = int((1500 * R / 1.2 + 500) * D)
        u, th = np.sqrt(rng.random(n)), rng.uniform(0, TAU, n)
        rr = R * u * (1 + 0.12 * np.sin(7 * th + k * 1.3) * u)
        col = np.array([24.0, 94.0, 48.0]) * rng.uniform(0.84, 1.16, (n, 1))
        snow = (u > 0.72) & (rng.random(n) < 0.14)
        col[snow] = np.array([225.0, 233.0, 246.0]) * rng.uniform(0.85, 1.05, (snow.sum(), 1))
        cl.add(np.stack([cx + rr * np.cos(th), ya - u * h - 0.06 * u ** 3, cz + rr * np.sin(th)], 1), col,
               nrm=unit(np.stack([np.cos(th) * h, np.full(n, R), np.sin(th) * h], 1) + rng.normal(size=(n, 3)) * 0.2),
               shade=0.5 + 0.55 * u, gloss=0.05)
    cl.cyl((cx, y0, cz), 0.14, 0.45, 0.025, (98, 62, 36), caps=False)
    n = 900
    rr, th = 0.45 + 0.9 * np.sqrt(rng.random(n)), rng.uniform(0, TAU, n)       # ağaç eteği
    cl.add(np.stack([cx + rr * np.cos(th), np.full(n, y0 + 0.03), cz + rr * np.sin(th)], 1),
           np.where((rr > 1.2)[:, None], [240.0, 240.0, 245.0], [172.0, 28.0, 38.0]) * rng.uniform(0.9, 1.05, (n, 1)), nrm=up_normals(n))
    for s in range(2):                                                         # altın tel + minik ışıklar
        n = 600
        t = np.linspace(0.04, 0.97, n)
        y, th = TREE_TOP - 0.6 - t * 3.55, TAU * 7.2 * t + s * math.pi
        r = tree_radius(y) + 0.07
        P, N = np.stack([cx + r * np.cos(th), y, cz + r * np.sin(th)], 1), unit(np.stack([np.cos(th), np.full(n, 0.3), np.sin(th)], 1))
        cl.add(P, np.array([255.0, 205.0, 95.0]), nrm=N, emit=0.12, gloss=0.8)
        idx = np.arange(5 + 4 * s, n, 11)
        cl.add(P[idx] + N[idx] * 0.02, np.array([BULB_COLORS[i % 5] for i in range(len(idx))], float), nrm=N[idx],
               kind=KIND_LIGHT, emit=1.5, twa=0.85, twf=rng.uniform(0.8, 2.6, len(idx)), twp=rng.uniform(0, TAU, len(idx)))
    pal = [(220, 30, 40), (240, 190, 60), (60, 110, 230), (230, 80, 190), (210, 215, 230), (40, 170, 110)]
    for i in range(30):                                                        # camlı süsler
        y = TREE_TOP - 0.6 - rng.uniform(0.1, 0.93) * 3.55
        th = rng.uniform(math.pi * 1.1, math.pi * 1.9) if rng.random() < 0.75 else rng.uniform(0, TAU)
        r = tree_radius(y) * rng.uniform(0.82, 1.0) + 0.03
        cl.sphere((cx + r * math.cos(th), y, cz + r * math.sin(th)), 0.085, 70, np.array(pal[i % 6], float), gloss=1.0)
    ro, ri, pts = 0.27, 0.115, []                                              # tepe yıldızı
    while len(pts) < 260:
        a, rad = rng.uniform(0, TAU), 0.27 * math.sqrt(rng.random())
        if rad <= ro - (ro - ri) * abs(((a - math.pi / 2) % (TAU / 5)) - TAU / 10) / (TAU / 10):
            pts.append((rad * math.cos(a), rad * math.sin(a)))
    pts = np.array(pts)
    for dz in (-0.04, 0.04):
        cl.add(np.stack([cx + pts[:, 0], TREE_TOP + 0.12 + pts[:, 1], np.full(len(pts), cz + dz)], 1), np.array([255.0, 228.0, 130.0]),
               nrm=[0, 0, -1], kind=KIND_LIGHT, emit=1.6, twa=0.35, twf=1.3, twp=0.0)
    add_letters(cl, rng)
    return cl.move(lambda P: TREE_BASE + TREE_S * (P - TREE_BASE), lambda V: V)


def make_snowman(rng):
    cl = Cloud(rng)
    sx, sz, y0 = SNOW_X, SNOW_Z, FLOOR_Y
    snow, coal, wood = np.array([238.0, 242.0, 252.0]), np.array([22.0, 22.0, 28.0]), np.array([92.0, 60.0, 34.0])
    yb, ym = y0 + 0.56, y0 + 1.36
    yh = ym + 0.64
    for cy_, r, n in ((yb, 0.58, 3600), (ym, 0.42, 2100), (yh, 0.30, 1100)):       # üç kar topu
        i = np.arange(n) + 0.5
        yy = 1 - 2 * i / n
        rad = np.sqrt(1 - yy * yy)
        d = np.stack([rad * np.cos(i * 2.399963), yy, rad * np.sin(i * 2.399963)], 1)
        cl.add(np.array([sx, cy_, sz]) + d * r, snow * rng.uniform(0.9, 1.04, (n, 1)), nrm=unit(d + rng.normal(size=(n, 3)) * 0.12), gloss=0.18)
    for dx in (-0.11, 0.11):                                                       # gözler, gülümseme, düğmeler
        cl.sphere((sx + dx, yh + 0.07, sz - 0.275), 0.035, 26, coal, gloss=0.9)
    for k in range(6):
        a = -0.9 + k * 0.36
        cl.sphere((sx + 0.21 * math.sin(a), yh - 0.1 + 0.075 * (1 - math.cos(a)), sz - 0.27), 0.022, 10, coal)
    for k in range(3):
        cl.sphere((sx, ym + 0.17 - k * 0.17, sz - 0.405), 0.04, 26, coal, gloss=0.9)
    t, a = rng.random(160), rng.uniform(0, TAU, 160)                               # havuç burun
    cl.add(np.stack([sx + 0.045 * (1 - t) * np.cos(a), yh + 0.045 * (1 - t) * np.sin(a) - 0.02, sz - 0.28 - 0.3 * t], 1),
           np.array([255.0, 128.0, 30.0]), nrm=unit(np.stack([np.cos(a), np.sin(a), -0.4 * np.ones(160)], 1)), gloss=0.2)
    n = 1000                                                                       # atkı + sarkan ucu
    th, ph_ = rng.uniform(0, TAU, n), rng.uniform(0, TAU, n)
    Nn = np.stack([np.cos(th) * np.cos(ph_), np.sin(ph_), np.sin(th) * np.cos(ph_)], 1)
    C_ = np.stack([sx + 0.28 * np.cos(th), np.full(n, yh - 0.27), sz + 0.28 * np.sin(th)], 1)
    cl.add(C_ + Nn * 0.075, np.where((np.floor(th / TAU * 14) % 2 == 0)[:, None], RED, WHITE), nrm=Nn)
    gx, gy = (a.ravel() for a in np.meshgrid(np.linspace(0, 0.14, 11), np.linspace(0, -0.55, 36)))
    cl.add(np.stack([sx + 0.12 + gx, yh - 0.3 + gy, sz - 0.36 - 0.05 * np.abs(gy)], 1),
           np.where((np.floor(-gy / 0.055) % 2 == 0)[:, None], RED, WHITE), nrm=[0, 0, -1])
    cl.cyl((sx, yh + 0.2, sz), 0.19, 0.3, 0.025, (24, 24, 30), gloss=0.6)          # şapka
    cl.cyl((sx, yh + 0.2, sz), 0.33, 0.015, 0.025, (24, 24, 30), gloss=0.6)
    cl.cyl((sx, yh + 0.23, sz), 0.195, 0.06, 0.025, (180, 30, 40), caps=False)
    for sgn in (-1, 1):                                                            # dal kollar + parmaklar
        t = np.linspace(0, 1, 90)
        for off_ in (0.0, 0.012, -0.012):
            cl.add(np.stack([sx + sgn * (0.38 + 0.55 * t), ym + 0.1 + 0.32 * t * t + off_, np.full(90, sz)], 1), wood, nrm=[0, 0.5, -1])
        for br in (0.5, 0.78):
            tt = np.linspace(0, 0.22, 18)
            cl.add(np.stack([sx + sgn * (0.38 + 0.55 * br) + sgn * 0.15 * tt / 0.22, ym + 0.1 + 0.32 * br * br + tt * 1.3, np.full(18, sz)], 1), wood, nrm=[0, 0.5, -1])
    c0 = np.array([sx, FLOOR_Y, sz])
    return cl.move(lambda P: c0 + SNOW_S * rot_y(P - c0, -CAM_YAW), lambda V: rot_y(V, -CAM_YAW))   # kameraya dönük


def make_fireplace(rng):
    """Arka duvara göre kurulur, sonra sol duvara döndürülür (derinlik -> +x, genişlik -> +z)."""
    cl = Cloud(rng)
    zf, X0, X1, XO0, XO1, YT, YM = 2.9, -4.0, -1.4, -3.4, -2.0, 0.5, 0.95
    step = 0.024

    def bricks(xa, xb, ya, yb):
        gx, gy = (a.ravel() for a in np.meshgrid(np.linspace(xa, xb, int((xb - xa) / step)), np.linspace(ya, yb, int((yb - ya) / step))))
        row = np.floor((gy - FLOOR_Y) / 0.125)
        bx = (gx + 0.14 * (row % 2) - X0) / 0.3
        mortar = ((((gy - FLOOR_Y) / 0.125) % 1) < 0.14) | ((bx % 1) < 0.07)
        var = rng.uniform(0.8, 1.15, len(gx)) * (0.9 + 0.2 * np.sin(np.floor(bx) * 3.7 + row * 1.9))
        cl.add(np.stack([gx, gy, np.full(len(gx), zf)], 1),
               np.where(mortar[:, None], [135.0, 120.0, 106.0], np.array([150.0, 62.0, 46.0]) * var[:, None]),
               nrm=unit(np.tile([0.0, 0, -1], (len(gx), 1)) + rng.normal(size=(len(gx), 3)) * 0.06), shade=np.where(mortar, 0.8, 1.0), gloss=0.05)

    bricks(X0, XO0, FLOOR_Y, YM); bricks(XO1, X1, FLOOR_Y, YM); bricks(XO0, XO1, YT, YM)
    cl.box((-2.7, 1.025, 3.0), (3.5, 0.15, 1.0), (116, 72, 44), step=0.026, gloss=0.45)               # raf
    for k, (lx, rad) in enumerate(((-3.0, 0.075), (-2.55, 0.07))):                                    # kütükler
        n, t, a = 380, rng.random(380), rng.uniform(0, TAU, 380)
        cl.add(np.stack([lx - 0.45 + 0.9 * t, FLOOR_Y + 0.1 + 0.07 * k + rad * np.sin(a), 3.15 + 0.1 * k - rad * np.cos(a)], 1),
               np.array([88.0, 56.0, 32.0]) * rng.uniform(0.7, 1.2, (n, 1)), nrm=unit(np.stack([np.zeros(n), np.sin(a), -np.cos(a)], 1)))
    n = 1500                                                                                          # alevler
    x = np.clip(-2.7 + rng.normal(0, 0.28, n), -3.3, -2.1)
    h = rng.random(n) ** 1.3 * np.clip(0.95 - 1.0 * np.abs(x + 2.7), 0.12, 1)
    f = np.clip(h / 0.9, 0, 1)[:, None]
    col = lerp(lerp(np.array([255.0, 235.0, 130.0]), np.array([255.0, 130.0, 30.0]), np.clip(f * 2, 0, 1)), np.array([200.0, 30.0, 10.0]), np.clip(f * 2 - 1, 0, 1))
    cl.add(np.stack([x, FLOOR_Y + 0.13 + h, 3.2 + rng.normal(0, 0.05, n)], 1), col, nrm=[0, 0.2, -1], kind=KIND_LIGHT,
           emit=1.35, twa=0.8, twf=rng.uniform(5, 13, n), twp=rng.uniform(0, TAU, n))
    for cx_ in (-3.85, -1.55):                                                                        # mumlar
        cl.cyl((cx_, 1.1, 3.1), 0.05, 0.3, 0.02, (240, 232, 205), caps=False)
        m, a, hh = 60, rng.uniform(0, TAU, 60), rng.random(60)
        cl.add(np.stack([cx_ + 0.022 * (1 - hh) * np.cos(a), 1.42 + 0.14 * hh, 3.1 + 0.022 * (1 - hh) * np.sin(a)], 1),
               lerp(np.array([255.0, 240.0, 150.0]), np.array([255.0, 140.0, 40.0]), hh[:, None]), nrm=[0, 0, -1], kind=KIND_LIGHT,
               emit=1.7, twa=0.8, twf=rng.uniform(6, 11, m), twp=rng.uniform(0, TAU, m))
    n = 800                                                                                           # çelenk
    t = np.linspace(0, 1, n)
    P = np.stack([-4.38 + 3.4 * t, 0.9 - 0.13 * np.sin(np.pi * ((t * 3) % 1)) + rng.normal(0, 0.012, n), 2.4 + rng.normal(0, 0.03, n)], 1)
    cl.add(P, np.array([28.0, 100.0, 52.0]) * rng.uniform(0.7, 1.25, (n, 1)), nrm=unit(rng.normal(size=(n, 3)) + [0, 0, -1.5]), shade=0.9)
    for i in range(0, n, 17):
        cl.sphere(P[i] + [0, 0, -0.04], 0.03, 14, np.array([200.0, 30.0, 40.0]), gloss=1.0)
    for xc, base, pat in ((-3.7, (192, 32, 44), "stripe"), (-2.7, (30, 122, 64), "patch"), (-1.7, (122, 52, 150), "diamond")):   # çoraplar
        st = 0.015
        gx, gy = (a.ravel() for a in np.meshgrid(np.arange(-0.16, 0.46, st), np.arange(-0.66, 0.0, st)))
        leg = (np.abs(gx) <= 0.15) & (gy >= -0.64)
        foot = (gy <= -0.38) & (gx > -0.16) & (gx <= 0.30) & (gy >= -0.64)
        toe = (gx > 0.30) & (((gx - 0.30) / 0.15) ** 2 + ((gy + 0.51) / 0.13) ** 2 <= 1)
        m = leg | foot | toe
        gx, gy = gx[m], gy[m]
        col = np.tile(np.array(base, float), (len(gx), 1))
        if pat == "stripe":
            col[np.floor((gy + 0.7) / 0.07) % 2 == 0] = WHITE
        elif pat == "patch":
            col[((gx > 0.12) & (gy < -0.3)) | ((gx < -0.05) & (gy < -0.5))] = [190, 32, 44]
        else:
            col[(((gx / 0.07 + gy / 0.07) % 2) < 0.5) & (gy > -0.36)] = [230, 190, 80]
        cuff = gy > -0.1
        col[cuff] = [246, 246, 250]
        zz = 2.4 - 0.05 * (1 - np.clip(np.abs(gx) / 0.2, 0, 1) ** 2) - 0.03 * cuff
        N = unit(np.stack([np.clip(gx / 0.2, -1, 1) * 0.9 + rng.normal(0, 0.05, len(gx)), np.zeros(len(gx)), -np.ones(len(gx))], 1)
                 + rng.normal(size=(len(gx), 3)) * np.where(cuff, 0.5, 0.05)[:, None])
        cl.add(np.stack([xc + gx, 0.92 + gy, zz], 1), col * rng.uniform(0.92, 1.05, (len(gx), 1)), nrm=N, gloss=0.08)
    return cl.move(lambda P: np.stack([WALL_X + FP_S * (WALL_Z - P[..., 2]), FLOOR_Y + FP_S * (P[..., 1] - FLOOR_Y), FP_ZC + FP_S * (P[..., 0] + 2.7)], -1),
                   lambda V: np.stack([-V[..., 2], V[..., 1], V[..., 0]], -1))


# (x, z, genişlik, yükseklik, derinlik, dönüş, renk, kurdele)
GIFTS = [(0.05, 1.45, .62, .5, .62, .4, (190, 35, 45), (240, 200, 80)),
         (0.95, 1.2, .5, .38, .5, -.3, (40, 100, 170), (232, 232, 240)),
         (-0.55, 2.25, .42, .66, .42, .2, (30, 130, 80), (220, 60, 60)),
         (1.75, 1.75, .6, .32, .78, .7, (150, 60, 160), (250, 210, 100))]


def make_gifts(rng):
    """Kutu gövdeleri: üstü açık, içi sıcak ışıklı. Kapak + fiyonk hareketli olduğundan c2_actors.py'de."""
    cl = Cloud(rng)
    for x, z, sx, sy, sz, yaw, col, rib in GIFTS:
        cl.box((x, FLOOR_Y + sy / 2, z), (sx, sy, sz), col, step=0.02, yaw=yaw, ribbon=rib, gloss=0.2, top=False)
        a, b = np.meshgrid(np.arange(-(sx - 0.05) / 2, (sx - 0.05) / 2, 0.02), np.arange(-(sz - 0.05) / 2, (sz - 0.05) / 2, 0.02))
        P = np.stack([a.ravel(), np.full(a.size, FLOOR_Y + sy - 0.07), b.ravel()], 1)           # iç taban: içeriden ışık sızar
        cl.add(rot_y(P, yaw) + [x, 0.0, z], (255, 196, 110), nrm=up_normals(len(P)), emit=0.6)
    return cl




# ----------------------------------------------------------------------------
# KİTAPLIK  (pencerenin soluna asılı; ortadaki rafın sırtlarında mors ile "SENİ SEVİYORUM")
# ----------------------------------------------------------------------------
SH_X0, SH_X1, SH_Z0, SH_Z1 = -3.72, -1.70, 3.20, 3.50                  # dış ölçüler (arka duvar z=3.5)
SH_Y = (0.52, 1.14, 2.04, 2.70)                                       # raf tahtalarının orta yüksekliği (kalınlık 0.04)
SH_TOP = [y + 0.02 for y in SH_Y]                                     # tahtaların üst yüzü: kitaplar/kalpler buraya oturur
MORSE = {"S": "...", "E": ".", "N": "-.", "İ": "..", "V": "...-", "Y": "-.--", "O": "---", "R": ".-.", "U": "..-", "M": "--"}
SPINE_Z = SH_Z0 + 0.06                                                # kitap sırtlarının (kameraya bakan yüz) z'si
WOOD, DARK_SPINES = (98, 62, 36), [(96, 28, 36), (30, 52, 92), (34, 74, 54), (70, 42, 84), (110, 70, 30), (52, 54, 70)]
SPINES = DARK_SPINES + [(150, 108, 44), (128, 128, 96), (168, 92, 52), (60, 90, 110)]


def make_bookshelf(rng):
    """Ahşap kitaplık: 3 bölme. Altta ve üstte rastgele kitaplar (üstte sağ taraf boş: kalpler orada oturur),
    ortada 13 kitap: her sırtta bir harfin mors karşılığı (çizgi uzun, nokta kısa işaret) -> SENİ SEVİYORUM."""
    cl = Cloud(rng)
    zc, d = (SH_Z0 + SH_Z1) / 2, SH_Z1 - SH_Z0
    xc, w = (SH_X0 + SH_X1) / 2, SH_X1 - SH_X0
    ym0, ym1 = SH_Y[0] - 0.02, SH_Y[-1] + 0.02
    cl.box((xc, (ym0 + ym1) / 2, SH_Z1 - 0.015), (w, ym1 - ym0, 0.03), (46, 30, 22), step=0.03)             # sırt paneli (koyu: kitaplar öne çıkar)
    for x in (SH_X0 + 0.02, SH_X1 - 0.02):
        cl.box((x, (ym0 + ym1) / 2, zc), (0.04, ym1 - ym0, d), WOOD, step=0.025, gloss=0.25)                # yan paneller
    for y in SH_Y:
        cl.box((xc, y, zc), (w, 0.04, d), WOOD, step=0.025, gloss=0.25)                                       # raflar
    xa, xb = SH_X0 + 0.05, SH_X1 - 0.05

    def book(x, w_, h, y_top_floor, col):
        cl.box((x + w_ / 2, y_top_floor + h / 2, SPINE_Z + 0.07), (w_ - 0.006, h, 0.14), col, step=0.02, gloss=0.15)
        for yb in (y_top_floor + 0.06, y_top_floor + h - 0.06):                                                # altın bantlar
            P = quad((x + 0.01, yb, SPINE_Z - 0.004), (w_ - 0.026, 0, 0), (0, 0.012, 0), 0.01)
            cl.add(P, (204, 172, 92), nrm=(0, 0, -1), emit=0.12, gloss=0.4)

    def row(i, x_end, wr, hr):
        x = xa
        while x < x_end - wr[0]:
            w_ = min(float(rng.uniform(*wr)), x_end - x)
            book(x, w_, float(rng.uniform(*hr)), SH_TOP[i], SPINES[int(rng.integers(len(SPINES)))])
            x += w_

    row(0, SH_X1 - 0.35, (0.06, 0.13), (0.36, 0.52))
    row(2, -2.86, (0.06, 0.12), (0.4, 0.54))                                                                 # üst raf: sağ yarısı boş
    words, bw = ["SENİ", "SEVİYORUM"], 0.135
    n = sum(map(len, words))
    x = xa + ((xb - xa) - (n * bw + 0.1)) / 2
    for wi, word in enumerate(words):
        for ch in word:
            h = 0.66 + 0.03 * float(rng.random())
            book(x, bw, h, SH_TOP[1], DARK_SPINES[int(rng.integers(len(DARK_SPINES)))])
            y = SH_TOP[1] + h - 0.07                                                                          # işaretler sırtın üstünden aşağı dizilir
            for m in MORSE[ch]:                                                                               # nokta çok kısa, çizgi 5 kat uzun; boşluk büyük (nokta 2x2 hücre yer kaplar)
                ln = 0.075 if m == "-" else 0.015
                cl.add(quad((x + bw / 2 - 0.04, y, SPINE_Z - 0.006), (0.04, 0, 0), (0, -ln, 0), 0.012), (255, 236, 196),
                       nrm=(0, 0, -1), emit=0.45, gloss=0.1)
                y -= ln + 0.085
            x += bw
        x += 0.1
    return cl


def make_calendar_base(rng):
    """Takvimin ahşap ayağı (raf üstünde); sayfanın kendisi odanın ışın izlemesinde (e_room)."""
    cl = Cloud(rng)
    cl.box((CAL_ORG[0], CAL_Y0 - 0.016, CAL_ORG[2]), (0.15, 0.03, CAL_W + 0.1), (112, 70, 42), step=0.012, gloss=0.4)
    return cl


HOOK_POS = np.array([WALL_X + 0.075, 1.82, 1.9])                        # sol duvardaki kanca (mors çevirisini açar); tıklama noktası


def make_hook(rng):
    """Duvara çakılı küçük pirinç elbise kancası: arka plaka + dışarı uzanan gövde + geri kıvrılan uç. Bilerek gösterişsiz."""
    cl = Cloud(rng)
    y0, z0, br, dk = HOOK_POS[1], HOOK_POS[2], (168, 130, 66), (112, 84, 44)
    n = int(60 * D)
    cl.sphere((WALL_X + 0.012, y0, z0), 1.0, n * 2, dk, squash=(0.012, 0.034, 0.034), gloss=0.4)             # arka plaka
    for t in np.linspace(0.0, 1.0, 7):                                                                       # gövde
        cl.sphere((WALL_X + 0.02 + 0.055 * t, y0, z0), 0.0105, n, br, gloss=0.5)
    for a in np.linspace(-math.pi / 2, 0.62 * math.pi, 10):                                                  # kıvrılan uç
        cl.sphere((WALL_X + 0.075 + 0.032 * math.cos(a), y0 + 0.032 + 0.032 * math.sin(a), z0), 0.0105, n, br, gloss=0.5)
    return cl


def make_world(rng):
    return Cloud.join(rng, make_tree(rng), make_snowman(rng), make_fireplace(rng), make_gifts(rng), make_bookshelf(rng),
                      make_calendar_base(rng), make_hook(rng))


# ----------------------------------------------------------------------------
# HAREKETLİ HEDİYELER  (kapak yavaşça açılır; her kutudan farklı bir sürpriz çıkar, sıra her açılışta rastgele)
# ----------------------------------------------------------------------------
UP = np.array([0.0, 1.0, 0.0])
BOUNDS = (-3.1, 2.4, -2.3, 3.1)                                  # yürüyüş alanı: x0, x1, z0, z1 (ön zemin kameraya görünür)
FIG_SCALE = 1.3                                                   # karakter boyu çarpanı
OBST = ([(0.0, 0.0, 1.45), (TREE_X, TREE_Z, 0.62), (SNOW_X, SNOW_Z, 0.5), (-3.9, -1.35, 0.8)]
        + [(g[0], g[1], 0.78 * max(g[2], g[4])) for g in GIFTS])    # platform, ağaç, kardan adam, takvim, şömine, kutular
WALK_SPEED = 0.38


def quad(o, ua, va, step):
    """Paralelkenar yüzey üzerinde düzgün nokta ızgarası."""
    nu, nv = (max(2, int(np.linalg.norm(v) / step) + 1) for v in (ua, va))
    a, b = np.meshgrid(np.linspace(0, 1, nu), np.linspace(0, 1, nv))
    return np.asarray(o, float) + a.reshape(-1, 1) * np.asarray(ua, float) + b.reshape(-1, 1) * np.asarray(va, float)


def path_clear(a, b, margin=0.1):
    """a'dan b'ye düz yol hiçbir engele (daire) değmiyor mu?"""
    abx, abz = b[0] - a[0], b[1] - a[1]
    for ox, oz, r in OBST:
        t = min(max(((ox - a[0]) * abx + (oz - a[1]) * abz) / (abx * abx + abz * abz + 1e-9), 0.0), 1.0)
        if math.hypot(a[0] + abx * t - ox, a[1] + abz * t - oz) < r + margin:
            return False
    return True


def make_roadmap(rng, n=110):
    """Yürünebilir zeminde rastgele düğümler + aralarında engelsiz düz yollar (karakterler engellerin etrafından dolaşsın)."""
    pts = []
    while len(pts) < n:
        p = (rng.uniform(BOUNDS[0], BOUNDS[1]), rng.uniform(BOUNDS[2], BOUNDS[3]))
        if all(math.hypot(p[0] - ox, p[1] - oz) > r + 0.2 for ox, oz, r in OBST) and all(math.hypot(p[0] - q[0], p[1] - q[1]) > 0.3 for q in pts):
            pts.append(p)
    adj = [[(j, math.dist(p, q)) for j, q in enumerate(pts) if j != i and path_clear(p, q)] for i, p in enumerate(pts)]
    return np.array(pts), adj


def reach(nodes, adj, p):
    """p'den görünen en yakın düğümden Dijkstra: (başlangıç düğümü, mesafeler, önceki düğümler)."""
    order = np.argsort(np.linalg.norm(nodes - p, axis=1))
    s = int(next((i for i in order if path_clear(p, nodes[i], 0.04)), order[0]))
    dist, prev, heap = {s: 0.0}, {}, [(0.0, s)]
    while heap:
        d, i = heapq.heappop(heap)
        if d > dist.get(i, 1e9):
            continue
        for j, w in adj[i]:
            if d + w < dist.get(j, 1e9):
                dist[j], prev[j] = d + w, i
                heapq.heappush(heap, (d + w, j))
    return s, dist, prev


def make_lid(rng, g, cam_xz):
    """Kapak yerel koordinatlarda: x menteşeden serbest kenara, y yukarı, z kutu genişliği boyunca.
    Menteşe kameradan uzak kenardadır; böylece kapak açılınca kutunun içi kameraya görünür."""
    x, z, sx, sy, sz, yaw, col, rib = g
    ex, ez = rot_y([1.0, 0.0, 0.0], yaw), rot_y([0.0, 0.0, 1.0], yaw)
    away = unit(np.array([x - cam_xz[0], 0.0, z - cam_xz[1]]))
    f, L, W = max([(ex, sx, sz), (-ex, sx, sz), (ez, sz, sx), (-ez, sz, sx)], key=lambda c: float(c[0] @ away))
    h, t, hw = 0.05, 0.012, W / 2 + 0.012                          # kalınlık, taşma, yarı genişlik
    base, dark, P, N, C, U = np.array(col, float) * 1.06, np.array(col, float) * 0.45, [], [], [], []

    def face(o, ua, va, nr, color, step=0.02, ribbon=True, under=False):
        pts = quad(o, ua, va, step * SP)
        c = np.tile(np.asarray(color, float), (len(pts), 1))
        if ribbon:
            c[(np.abs(pts[:, 2]) < 0.06) | (np.abs(pts[:, 0] - L / 2) < 0.06)] = rib
        P.append(pts), N.append(np.tile(nr, (len(pts), 1))), C.append(c), U.append(np.full(len(pts), under))

    face((-t, h, -hw), (L + 2 * t, 0, 0), (0, 0, 2 * hw), (0, 1, 0), base)                          # üst
    face((-t, 0, -hw), (L + 2 * t, 0, 0), (0, 0, 2 * hw), (0, -1, 0), dark, 0.03, False, True)      # alt (açılınca görünür)
    face((L + t, 0, -hw), (0, h, 0), (0, 0, 2 * hw), (1, 0, 0), base, 0.015)                         # etek: serbest kenar
    face((-t, 0, -hw), (0, h, 0), (0, 0, 2 * hw), (-1, 0, 0), base, 0.015)                           # etek: menteşe
    for s in (-1, 1):
        face((-t, 0, s * hw), (L + 2 * t, 0, 0), (0, h, 0), (0, 0, s), base, 0.015)
    bow = Cloud(rng, k=1 / SP)                                                                      # fiyonk
    for s in (-1, 1):
        bow.sphere((L / 2, h + 0.035, s * 0.065), 0.07, 90, rib, squash=(1.0, 0.55, 0.8), gloss=0.3)
    bow.sphere((L / 2, h + 0.045, 0), 0.035, 30, rib, gloss=0.3)
    d = bow.pack()
    P.append(d["P"]), N.append(d["nrm"]), C.append(d["col"] * 255.0), U.append(np.zeros(len(d["P"]), bool))
    return dict(P=np.concatenate(P), N=np.concatenate(N), col=np.concatenate(C), under=np.concatenate(U),
                hinge=np.array([x, FLOOR_Y + sy, z]) + f * L / 2, u=-f, w=np.array([f[2], 0.0, -f[0]]))


def lid_angle(s):
    """İlerleme 0..1 -> açı: önce hafifçe aralanır (≈20°), bir an bekler, sonra yavaşça tamamen açılır."""
    return 0.34 * float(smooth(min(s / 0.35, 1.0))) + 1.61 * float(smooth(np.clip((s - 0.5) / 0.5, 0, 1)))


def lid_pose(L, th):
    c, s = math.cos(th), math.sin(th)

    def world(V):
        q = np.stack([V[:, 0] * c - V[:, 1] * s, V[:, 0] * s + V[:, 1] * c, V[:, 2]], 1)
        return q[:, :1] * L["u"] + q[:, 1:2] * UP + q[:, 2:3] * L["w"]
    return L["hinge"] + world(L["P"]), world(L["N"])


KINDS = ("cocuk", "foto", "kalp", "ayi")                            # dört hediye = dört sürpriz (kutulara rastgele dağıtılır)
STEP = 0.0133 * SP                                                    # dinamik yüzeylerde nokta aralığı
SIT_Y, HZ_WALL, HZ_SIT = SH_TOP[2], SH_Z0 - 0.06, SH_Z0 + 0.16           # kalpler: rafın üst yüzü, duvarda tırmanış z'si, raf içindeki oturma z'si
PIC2_Z, PIC2_Y = 0.14, 1.94                                               # ikinci tablonun duvardaki yeri




def rod(c, a, b, r, color, **kw):
    """a'dan b'ye ince silindir (çubuk uzuvlar için)."""
    a, b = np.asarray(a, float), np.asarray(b, float)
    L = float(np.linalg.norm(b - a))
    d = (b - a) / L
    u = unit(np.cross(d, [0.0, 0.0, 1.0] if abs(d[2]) < 0.9 else [1.0, 0.0, 0.0]))
    v = np.cross(d, u)
    step = 0.01 / c.k
    t, th = np.meshgrid(np.linspace(0, 1, max(2, int(L / step))), np.linspace(0, TAU, max(6, int(TAU * r / step)), endpoint=False))
    ring = np.cos(th)[..., None] * u + np.sin(th)[..., None] * v
    c.add((a + d * L * t[..., None] + r * ring).reshape(-1, 3), color, nrm=ring.reshape(-1, 3), **kw)


class Rig:
    """Uzuvlara bağlı nokta bulutu. Her noktanın: menteşesi (pv), yürüme sallanması (sw), sabit pozu (st, ör. oturma),
    iki jest kanalı (wa, wb: z ekseninde dönüş, ör. el sallama), yer gölgesi bayrağı (grd) ve grup etiketi (tag) vardır."""

    def __init__(self, rng, base=FIG_SCALE):
        self.rng, self.base, self.parts = rng, base, []

    def add(self, build, pivot=(0.0, 0.0, 0.0), sw=0.0, st=0.0, wa=0.0, wb=0.0, grd=0.0, emit=0.0, tag=0, keep=None):
        c = Cloud(self.rng, k=1 / SP)
        build(c)
        d = c.pack()
        m = np.ones(len(d["P"]), bool) if keep is None else keep(d["P"])
        n = int(m.sum())
        part = dict(P=d["P"][m], N=d["nrm"][m], col=d["col"][m] * 255.0, pv=np.tile(pivot, (n, 1)),
                    emit=np.maximum(d["emit"][m], emit), gl=d["gloss"][m])
        part.update({k: np.full(n, float(v)) for k, v in dict(sw=sw, st=st, wa=wa, wb=wb, grd=grd, tag=tag).items()})
        self.parts.append(part)

    def shadow(self, r, tag=0):
        x, z = disc_pts(self.rng, max(40, int(160 / SP ** 2)), r)
        self.add(lambda c: c.add(np.stack([x, 0 * x, z], 1), (10, 8, 14), nrm=up_normals(len(x))), grd=1.0, tag=tag)

    def done(self):
        F = {k: np.concatenate([p[k] for p in self.parts]) for k in self.parts[0]}
        F["base"] = self.base
        return F


def make_kid(rng, boy):
    """Yaklaşık 0.5 birim boyunda minyatür çocuk (ayak y=0, yüz +z): erkek (mavi mont) ya da kız (pembe elbise), Noel şapkalı."""
    skin, shoe, white, red = (243, 207, 180), (58, 38, 34), (246, 246, 250), (200, 30, 42)
    hair = (88, 56, 36) if boy else (226, 174, 76)
    top = (54, 98, 178) if boy else (236, 100, 154)
    legs = (46, 48, 72) if boy else (250, 244, 240)
    R = Rig(rng)
    for s in (-1, 1):
        R.add(lambda c, s=s: c.cyl((s * 0.03, 0.02, 0), 0.027, 0.09, 0.011, legs, gloss=0.1), (s * 0.03, 0.11, 0), sw=s)                 # bacak
        R.add(lambda c, s=s: c.sphere((s * 0.03, 0.018, 0.012), 1.0, 50, shoe, squash=(0.032, 0.02, 0.045), gloss=0.2), (s * 0.03, 0.11, 0), sw=s)
        R.add(lambda c, s=s: c.sphere((s * 0.088, 0.225, 0), 1.0, 70, top, squash=(0.022, 0.065, 0.022)), (s * 0.088, 0.285, 0), sw=-s)     # kol
        R.add(lambda c, s=s: c.sphere((s * 0.088, 0.158, 0), 0.022, 24, skin), (s * 0.088, 0.285, 0), sw=-s)                              # el
    if boy:
        R.add(lambda c: c.sphere((0, 0.205, 0), 1.0, 380, top, squash=(0.07, 0.09, 0.055), gloss=0.1))                                    # mont
    else:
        def dress(c):                                                                                                                      # elbise (koni)
            t, a = np.meshgrid(np.linspace(0, 1, 12), np.linspace(0, TAU, 36, endpoint=False))
            r, y = 0.062 + 0.05 * t, 0.27 - 0.2 * t
            c.add(np.stack([r * np.cos(a), y, r * np.sin(a)], -1).reshape(-1, 3), top,
                  nrm=unit(np.stack([np.cos(a), 0.35 + 0 * a, np.sin(a)], -1).reshape(-1, 3)), gloss=0.1)
        R.add(dress)
        for s in (-1, 1):                                                                                                                  # saç lastikleri
            R.add(lambda c, s=s: c.sphere((s * 0.095, 0.3, -0.01), 1.0, 70, hair, squash=(0.03, 0.05, 0.03), gloss=0.2))
    R.add(lambda c: c.sphere((0, 0.335, 0), 0.085, 520, skin, gloss=0.1))                                                                  # kafa
    for s in (-1, 1):
        R.add(lambda c, s=s: c.sphere((s * 0.032, 0.34, 0.077), 0.012, 14, (30, 24, 28), gloss=0.5))                                       # göz
        R.add(lambda c, s=s: c.sphere((s * 0.052, 0.318, 0.064), 0.014, 14, (246, 150, 150)))                                              # yanak
    low = 0.3 if boy else 0.27
    R.add(lambda c: c.sphere((0, 0.338, -0.006), 0.09, 700, hair, gloss=0.15), keep=lambda P: (P[:, 1] > 0.355) | ((P[:, 2] < -0.03) & (P[:, 1] > low)))

    def hat(c):                                                                                                                            # Noel şapkası
        t, a = np.meshgrid(np.linspace(0, 1, 12), np.linspace(0, TAU, 36))
        r = 0.092 * (1 - t) ** 0.85
        P = np.stack([r * np.cos(a), 0.395 + 0.12 * t, -0.012 - 0.055 * t ** 1.5 + r * np.sin(a)], -1).reshape(-1, 3)
        c.add(P, red, nrm=unit(np.stack([np.cos(a), 0.6 + 0 * a, np.sin(a)], -1).reshape(-1, 3)))
        c.cyl((0, 0.388, -0.004), 0.094, 0.028, 0.011, white, caps=False)
        c.sphere((0, 0.512, -0.066), 0.024, 30, white)
    R.add(hat)
    R.shadow(0.1)
    return R.done()






def make_teddy(rng):
    """Kırmızı atkılı küçük oyuncak ayı. st=1 olan uzuvlar oturunca öne uzanır."""
    fur, lite, dark, pink, red = (186, 124, 72), (236, 206, 164), (34, 24, 22), (240, 156, 166), (214, 34, 46)
    R = Rig(rng, base=1.6)
    for s in (-1, 1):
        R.add(lambda c, s=s: c.sphere((s * 0.04, 0.05, 0.012), 1.0, 90, fur, squash=(0.034, 0.055, 0.04)), (s * 0.04, 0.1, 0), sw=s, st=1)
        R.add(lambda c, s=s: c.sphere((s * 0.04, 0.03, 0.05), 1.0, 30, lite, squash=(0.022, 0.02, 0.012)), (s * 0.04, 0.1, 0), sw=s, st=1)
        R.add(lambda c, s=s: c.sphere((s * 0.098, 0.2, 0.008), 1.0, 80, fur, squash=(0.026, 0.06, 0.03)), (s * 0.09, 0.26, 0), sw=-s, st=1)
        R.add(lambda c, s=s: c.sphere((s * 0.052, 0.385, -0.005), 0.026, 40, fur))                                                              # kulak
        R.add(lambda c, s=s: c.sphere((s * 0.052, 0.385, 0.014), 0.016, 20, pink))
        R.add(lambda c, s=s: c.sphere((s * 0.028, 0.335, 0.062), 0.009, 12, dark, gloss=0.6))                                                   # göz
    R.add(lambda c: c.sphere((0, 0.2, 0), 1.0, 420, fur, squash=(0.078, 0.09, 0.068)))                                                          # gövde
    R.add(lambda c: c.sphere((0, 0.195, 0.045), 1.0, 160, lite, squash=(0.05, 0.06, 0.03)))                                                     # karın
    R.add(lambda c: c.sphere((0, 0.32, 0.0), 0.072, 520, fur))                                                                                  # kafa
    R.add(lambda c: c.sphere((0, 0.305, 0.058), 0.028, 80, lite))                                                                               # burun çevresi
    R.add(lambda c: c.sphere((0, 0.314, 0.083), 0.0105, 14, dark, gloss=0.6))                                                                   # burun
    R.add(lambda c: c.cyl((0, 0.243, 0), 0.062, 0.028, 0.008, red, caps=False))                                                                 # atkı
    R.add(lambda c: c.sphere((0.04, 0.215, 0.05), 1.0, 40, red, squash=(0.016, 0.04, 0.012)))
    R.shadow(0.1)
    return R.done()


def heart_pts(rng, h):
    """Kalp yüzeyi (x²+2.25y²+z²-1)³ - x²z³ - 0.1125y²z³ = 0 (y derinlik, z dikey): rastgele noktalar Newton ile yüzeye
    oturtulur, h boyutlu hücrelerde seyreltilir. Döner: noktalar, normaller."""
    q = rng.uniform((-1.3, -0.9, -1.2), (1.3, 0.9, 1.45), (40000, 3))
    for _ in range(7):
        x, y, z = q.T
        a = x * x + 2.25 * y * y + z * z - 1
        f = a ** 3 - x * x * z ** 3 - 0.1125 * y * y * z ** 3
        g = np.stack([6 * a * a * x - 2 * x * z ** 3, 13.5 * a * a * y - 0.225 * y * z ** 3,
                      6 * a * a * z - 3 * x * x * z * z - 0.3375 * y * y * z * z], 1)
        q = q - (f / (np.sum(g * g, 1) + 1e-9))[:, None] * g
    x, y, z = q.T
    a = x * x + 2.25 * y * y + z * z - 1
    f = a ** 3 - x * x * z ** 3 - 0.1125 * y * y * z ** 3
    g = np.stack([6 * a * a * x - 2 * x * z ** 3, 13.5 * a * a * y - 0.225 * y * z ** 3,
                  6 * a * a * z - 3 * x * x * z * z - 0.3375 * y * y * z * z], 1)
    ok = (np.abs(f) < 1e-5) & (np.linalg.norm(g, axis=1) > 0.05) & (np.abs(q) < [1.4, 1.0, 1.6]).all(1)
    q, g = q[ok], g[ok]
    _, idx = np.unique(np.floor(q / h).astype(int), axis=0, return_index=True)
    return q[idx], unit(g[idx])


def heart_depth(x, z):
    """Kalbin ön yüzünün (x, z) noktasındaki derinliği (Newton)."""
    y = 0.6
    for _ in range(30):
        a = x * x + 2.25 * y * y + z * z - 1
        f = a ** 3 - x * x * z ** 3 - 0.1125 * y * y * z ** 3
        y -= f / (13.5 * a * a * y - 0.225 * y * z ** 3 + 1e-9)
    return y


def make_heart(rng, left):
    """Minik kalp karakteri: gözlü, yanaklı, kısa bacaklı. Kol jestleri: +x kolu kanal A, -x kolu kanal B."""
    s, LEG = 0.1, 0.055
    cream, shoe = (250, 226, 206), (130, 24, 44)
    R = Rig(rng, base=1.6)
    pts, nr = heart_pts(rng, STEP / (1.6 * s))
    body = lambda c: c.add(np.stack([pts[:, 0] * s, LEG + (pts[:, 2] + 1.0) * s, pts[:, 1] * s], 1), (255, 84, 134),
                           nrm=np.stack([nr[:, 0], nr[:, 2], nr[:, 1]], 1), gloss=0.4, emit=0.3)
    R.add(body)

    def face(c):
        for sx in (-1, 1):
            y = heart_depth(sx * 0.33, 0.3)
            c.sphere((sx * 0.33 * s, LEG + 1.3 * s, y * s), 0.011, 14, (28, 20, 26), gloss=0.7)                                              # göz
            y = heart_depth(sx * 0.66, -0.05)
            c.sphere((sx * 0.66 * s, LEG + 0.95 * s, y * s * 0.95), 0.014, 14, (255, 150, 176))                                              # yanak
        for x in np.linspace(-0.2, 0.2, 5):
            z = -0.12 - 0.12 * (1 - (x / 0.2) ** 2)
            c.sphere((x * s, LEG + (z + 1.0) * s, heart_depth(x, z) * s), 0.006, 8, (120, 14, 40))                                           # gülümseme
    R.add(face)
    for sx in (-1, 1):
        R.add(lambda c, sx=sx: rod(c, (sx * 0.035, LEG + 0.02, 0), (sx * 0.05, 0.008, 0), 0.013, cream), (sx * 0.035, LEG + 0.02, 0), sw=sx)
        R.add(lambda c, sx=sx: c.sphere((sx * 0.05, 0.012, 0.016), 1.0, 30, shoe, squash=(0.024, 0.014, 0.03)), (sx * 0.035, LEG + 0.02, 0), sw=sx)
        sh = (sx * 0.095, LEG + 1.05 * s, 0.0)
        ch = dict(wa=1.0) if sx > 0 else dict(wb=-1.0)
        R.add(lambda c, sx=sx, sh=sh: rod(c, sh, (sx * 0.125, sh[1] - 0.065, 0.0), 0.012, cream), sh, sw=-sx, **ch)                          # kol
        R.add(lambda c, sx=sx, sh=sh: c.sphere((sx * 0.125, sh[1] - 0.07, 0.0), 0.016, 20, cream), sh, sw=-sx, **ch)                          # el
    R.shadow(0.09)
    return R.done()


def make_photo(rng, tex):
    """Bacaklı, kollu fotoğraf çerçevesi: duvardaki tablonun aynısı (altın çerçeve, kenar boşluğu, vinyet, lamba) tam boyutta
    kurulur (köken ayak tabanı); yürürken küçültülür. tag 1 = bacak/kol/gölge (asılınca gizlenir), tag 2 = lamba."""
    W, H, FR, MAT, Z0, BK = PIC_W, PIC_H, 0.16, 0.06, 0.03, -0.045             # duvardaki tabloyla birebir aynı ölçüler
    h0, w0 = tex.shape[:2]
    crop = min(1.0, (W / H) * h0 / w0)                                          # fotoğrafı bozmadan ortadan kırp (yatay fotoğraf -> dikey çerçeve)
    LL = 0.62
    cy = LL + H / 2 + FR
    ox, oy = W / 2 + FR, H / 2 + FR
    R = Rig(rng, base=1.0)

    def front(c):
        pts = quad((-ox, cy - oy, Z0), (2 * ox, 0, 0), (0, 2 * oy, 0), STEP)
        x, y = pts[:, 0], pts[:, 1] - cy
        dfr = np.minimum(ox - np.abs(x), oy - np.abs(y))
        gold = np.array([206.0, 158.0, 74.0]) * np.where(dfr < 0.03, 1.15, np.where(dfr < 0.07, 0.8, np.where(dfr < 0.11, 1.0, 0.7)))[:, None]
        inpic, inmat = (np.abs(x) < W / 2) & (np.abs(y) < H / 2), (np.abs(x) < W / 2 + MAT) & (np.abs(y) < H / 2 + MAT)
        u, v = np.clip(0.51 + (0.5 - x / W - 0.5) * crop, 0, 1), np.clip(0.5 - y / H, 0, 1)
        vg = np.clip(1 - 0.38 * ((u - 0.5) ** 2 + (v - 0.5) ** 2) * 4, 0.5, 1.0)
        ph = 255.0 * (np.clip(bilinear(tex, u, v), 0, 255) / 255.0) ** 0.6 * (1.15 * vg * (0.85 + 0.3 * v ** 0.8))[:, None]       # karanlık fotoğrafı aç
        col = np.where(inpic[:, None], ph, np.where(inmat[:, None], [196.0, 178.0, 140.0], gold))
        c.add(pts, col, nrm=(0, 0, 1), gloss=np.where(inpic, 0.35, np.where(inmat, 0.0, 0.5)), emit=np.where(inpic, 0.16, 0.0))

    def sides(c):
        gold = np.array([206.0, 158.0, 74.0]) * 0.7
        for o, ua, va, nr in (((-ox, cy + oy, BK), (2 * ox, 0, 0), (0, 0, Z0 - BK), (0, 1, 0)), ((-ox, cy - oy, BK), (2 * ox, 0, 0), (0, 0, Z0 - BK), (0, -1, 0)),
                              ((ox, cy - oy, BK), (0, 2 * oy, 0), (0, 0, Z0 - BK), (1, 0, 0)), ((-ox, cy - oy, BK), (0, 2 * oy, 0), (0, 0, Z0 - BK), (-1, 0, 0))):
            c.add(quad(o, ua, va, STEP), gold, nrm=nr, gloss=0.3)
    R.add(front)
    R.add(sides)
    R.add(lambda c: c.add(quad((-0.32, cy + oy + 0.04, 0.02), (0.64, 0, 0), (0, 0.06, 0), STEP), (210, 160, 70), nrm=(0, 0, 1)), tag=2)       # lamba
    skin, shoe, limb = (243, 207, 180), (190, 40, 50), (70, 52, 44)
    for s in (-1, 1):
        R.add(lambda c, s=s: rod(c, (s * 0.32, LL, 0), (s * 0.34, 0.07, 0), 0.05, limb), (s * 0.32, LL, 0), sw=s, tag=1)
        R.add(lambda c, s=s: c.sphere((s * 0.34, 0.05, 0.07), 1.0, 160, shoe, squash=(0.09, 0.055, 0.13), gloss=0.2), (s * 0.32, LL, 0), sw=s, tag=1)
        sh = (s * (ox + 0.01), cy + 0.1, 0.0)
        R.add(lambda c, s=s, sh=sh: rod(c, sh, (s * (ox + 0.08), cy - 0.38, 0.0), 0.045, limb), sh, sw=-s, tag=1)
        R.add(lambda c, s=s: c.sphere((s * (ox + 0.08), cy - 0.42, 0.0), 0.07, 120, skin), sh, sw=-s, tag=1)
    R.shadow(0.75, tag=1)
    F = R.done()
    gx, gy = np.rint(F["P"][:, 0] / STEP), np.rint(F["P"][:, 1] / STEP)
    F["rnd"] = ((gx * 0.7548776662 + gy * 0.5698402910) % 1.0).astype(np.float32)    # ızgarada düzgün dağılan eşik: seyreltilince çerçeve delinmez
    F["cy"] = cy
    F["fr"] = (np.abs(F["P"][:, 0]) > W / 2) | (np.abs(F["P"][:, 1] - cy) > H / 2)     # çerçeve/kenar noktaları: asla seyreltilmez
    return F


def load_foto2():
    try:
        return _rgb(pygame.image.load(io.BytesIO(base64.b64decode("".join(FOTO2_JPG))), "foto2.jpg").convert(24))
    except Exception as e:
        print("İkinci fotoğraf okunamadı:", e)
        return np.full((125, 176, 3), (150, 120, 100), np.float32)


def pose_rig(F, x, z, y0, psi, phase=0.0, amp=0.0, hop=0.0, pose=0.0, ga=0.0, gb=0.0, lean=0.0, sc=1.0):
    """Rig'i dünyaya yerleştirir: yürüme sallanması + sabit poz (x ekseni), jestler (z ekseni), eğilme, ölçek, yön (psi)."""
    P, n, pv = F["P"], F["N"], F["pv"]
    th = amp * np.sin(phase) * F["sw"] + pose * F["st"]
    c, s = np.cos(th), np.sin(th)
    dx, dy, dz = P[:, 0] - pv[:, 0], (P[:, 1] - pv[:, 1]) * c - (P[:, 2] - pv[:, 2]) * s, (P[:, 1] - pv[:, 1]) * s + (P[:, 2] - pv[:, 2]) * c
    nx, ny, nz = n[:, 0], n[:, 1] * c - n[:, 2] * s, n[:, 1] * s + n[:, 2] * c
    if ga or gb:
        g = ga * F["wa"] + gb * F["wb"]
        c, s = np.cos(g), np.sin(g)
        dx, dy, nx, ny = dx * c - dy * s, dx * s + dy * c, nx * c - ny * s, nx * s + ny * c
    X, Y, Z = pv[:, 0] + dx, pv[:, 1] + dy, pv[:, 2] + dz
    if lean:
        c, s = math.cos(lean), math.sin(lean)
        X, Y, nx, ny = X * c - Y * s, X * s + Y * c, nx * c - ny * s, nx * s + ny * c
    k = sc * F["base"]
    X, Y, Z = X * k, Y * k + hop + y0, Z * k
    cp, sp = math.cos(psi), math.sin(psi)
    return (np.stack([X * cp + Z * sp + x, np.where(F["grd"] > 0.5, FLOOR_Y + 0.012, Y), -X * sp + Z * cp + z], 1),
            np.stack([nx * cp + nz * sp, ny, -nx * sp + nz * cp], 1))


def ang(a):
    return (a + math.pi) % TAU - math.pi


class Actors:
    """Kapaklar + beş sürpriz. Hangi hediyeden hangi sürprizin çıkacağı her çalıştırmada rastgele karışır (sira: test için sabit sıra).
    Nokta bulutu ana bulutun sonuna eklenir; her karede yalnızca hareket eden noktalar yazılır."""

    def __init__(self, rng, cam_xz, sira="", kiss_now=False):
        self.rng, self.cam_xz, self.t, self.dirty = np.random.default_rng(21), cam_xz, 0.0, True
        self.nodes, self.adj = make_roadmap(self.rng)
        cam = Cam(160, 96)                                                                             # oran olarak çözünürlükten bağımsız
        col, row, _ = cam.project(np.c_[self.nodes[:, 0], np.full(len(self.nodes), FLOOR_Y), self.nodes[:, 1]])
        _, head, _ = cam.project(np.c_[self.nodes[:, 0], np.full(len(self.nodes), FLOOR_Y + 0.55), self.nodes[:, 1]])
        self.vis = (col > 0.10 * 160) & (col < 0.90 * 160) & (row < 0.85 * 96) & (head > 0.12 * 96)   # kameranın gördüğü yer (alt yazı çubuğunun üstü)
        kinds = list(KINDS)
        np.random.default_rng().shuffle(kinds)                                                      # her açılışta farklı dağılım
        want = [k.strip() for k in sira.split(",") if k.strip()]
        if want and all(k in KINDS for k in want):
            kinds = (want * len(GIFTS))[:len(GIFTS)]
        self.kinds = (kinds * len(GIFTS))[:len(GIFTS)]
        self.done = [False] * len(GIFTS)
        cx, cz = cam_xz
        cl, n = Cloud(rng), 0
        self.lids, self.rigs = [], []
        for g in GIFTS:
            L = make_lid(rng, g, cam_xz)
            cl.add(L["P"], L["col"], nrm=L["N"], gloss=0.25)
            self.lids.append(dict(L, sl=slice(n, n + len(L["P"])), s=0.0, goal=0.0, th=-1.0))
            n += len(L["P"])
        tex = load_foto2()
        spec = dict(cocuk=[(make_kid(rng, True), {}), (make_kid(rng, False), {})],
                    foto=[(make_photo(rng, tex), dict(spot=(-3.4, PIC2_Z), fl=True, sc=0.2, scw=0.28, spd=1.2, bill=True))],
                    kalp=[(make_heart(rng, True), dict(spot=(-2.58, HZ_WALL), fl=True, sc=1.0, scw=1.0, spd=1.4, delay=0.0)),
                          (make_heart(rng, False), dict(spot=(-2.26, HZ_WALL), fl=True, sc=1.0, scw=1.0, spd=1.4, delay=0.8))],
                    ayi=[(make_teddy(rng), dict(spot=(-2.95, -1.35), sc=1.0, scw=1.0, spd=1.25))])
        for kind in KINDS:
            for j, (F, o) in enumerate(spec[kind]):
                cl.add(F["P"], F["col"], nrm=F["N"], tb=1e9, gloss=F["gl"], emit=F["emit"] * (F["tag"] != 2))
                F.update(sl=slice(n, n + len(F["P"])), kind=kind, k=j, on=False, mode="idle", p=np.zeros(2), tgt=np.zeros(2), psi=0.0,
                         phase=0.0, amp=0.0, wait=0.0, hop=0.0, y0=FLOOR_Y, t=0.0, src=0, meet=False, chat=False, trav=0.0, path=[],
                         pr=dict(ga=0.0, gb=0.0, pose=0.0, lean=0.0), sc=1.0, scw=1.0, spd=1.0, bill=False, free=False, freelast=False, fl=False,
                         ta=0.0, hide1=False, hide2=True, lamp=0.0, static=False, delay=0.0, spot=np.zeros(2))
                F.update(o)
                F["spot"], F["sc0"] = np.asarray(F["spot"], float), F["sc"]
                F["m1"], F["m2"] = F["tag"] == 1, F["tag"] == 2
                F["rnd"] = self.rng.random(len(F["P"]))                       # küçükken seyreltmek için
                self.rigs.append(F)
                n += len(F["P"])
        self.kids = [F for F in self.rigs if F["kind"] == "cocuk"]
        self.kids[0]["mate"], self.kids[1]["mate"] = self.kids[1], self.kids[0]
        self.kiss_t = 0.5 if kiss_now else 12.0                                                     # ilk öpüşmeye kadar süre (sn)
        self.packed = {k: v.astype(np.float32) for k, v in cl.pack().items()}

    # ---- kapaklar --------------------------------------------------------------------------------
    def toggle(self, i):
        L = self.lids[i]
        L["goal"] = 1.0 - round(L["goal"])

    def face_cam(self, F):
        return math.atan2(self.cam_xz[0] - F["p"][0], self.cam_xz[1] - F["p"][1])

    def release(self, i):
        """Kapak ilk kez açılınca bu kutuya düşen sürpriz çıkar: önce kutuda yükselir, sonra zıplayıp kameraya doğru yere iner."""
        x, z, sx, sy, sz = GIFTS[i][:5]
        to_cam = unit(np.array([self.cam_xz[0] - x, 0.0, self.cam_xz[1] - z]))[[0, 2]]
        side = np.array([-to_cam[1], to_cam[0]])
        grp = [F for F in self.rigs if F["kind"] == self.kinds[i]]
        for j, F in enumerate(grp):
            off = (0.25 if j else -0.25) if len(grp) > 1 else 0.0
            land = np.array([x, z]) + to_cam * (max(sx, sz) / 2 + 0.45) + side * off
            land = self.nodes[int(np.argmin(np.linalg.norm(self.nodes - land, axis=1)))]
            F.update(on=True, mode="emerge", t=-1.1 * j, src=i, p=np.array([x, z]), land=land, psi=math.atan2(to_cam[0], to_cam[1]),
                     amp=0.0, trav=0.0, sc=F["sc0"], static=False)

    # ---- yürüyüş ---------------------------------------------------------------------------------
    def pick(self, F, other):
        """Yeni gezinti hedefi: engellere değmeden düz yürünebilen bir nokta (ya da arkadaşının yanı)."""
        p, N = F["p"], self.nodes
        s, dist, prev = reach(N, self.adj, p)
        ids = np.array(sorted(dist))
        far = ids[np.linalg.norm(N[ids] - p, axis=1) > 0.8]
        F["meet"] = bool(other["on"] and other["mode"] == "walk" and self.rng.random() < 0.35)
        if F["meet"]:
            goal = int(ids[np.argmin(np.linalg.norm(N[ids] - other["p"], axis=1))])
        else:
            pool = far[N[far, 1] < 1.0] if (len(far) and self.rng.random() < 0.75 and (N[far, 1] < 1.0).any()) else far
            goal = int(self.rng.choice(pool if len(pool) else ids))
        self.follow(F, s, prev, goal)

    def follow(self, F, s, prev, goal, last=None, free_last=False):
        path, i = [goal], goal
        while i != s:
            i = prev[i]
            path.append(i)
        F["path"] = [self.nodes[i] for i in reversed(path)] + ([] if last is None else [last])
        F["tgt"], F["trav"], F["free"], F["freelast"] = F["path"].pop(0), 0.0, False, free_last

    def route(self, F, spot, free_last):
        """Engellerin etrafından dolaşıp spot'a yürü (spot duvar dibinde olabilir: son adım serbest)."""
        s, dist, prev = reach(self.nodes, self.adj, F["p"])
        ids = np.array(sorted(dist))
        near = ids[np.argsort(np.linalg.norm(self.nodes[ids] - spot, axis=1))]
        goal = int(next((i for i in near if path_clear(self.nodes[i], spot, 0.05)), near[0]))
        self.follow(F, s, prev, goal, spot, free_last)

    def face(self, F, dt, target, rate=5.0):
        F["psi"] += float(np.clip(ang(target - F["psi"]), -rate * dt, rate * dt))

    def ease(self, F, dt, rate=8.0, **tg):
        k = min(1.0, rate * dt)
        for key, v in tg.items():
            box = F if key == "amp" else F["pr"]
            box[key] += (v - box[key]) * k

    def step(self, F, dt):
        """tgt'ye yürür; vardıysa (ya da takıldıysa) True."""
        p = F["p"]
        to = F["tgt"] - p
        d = float(np.linalg.norm(to))
        F["trav"] += dt
        if d < 0.07:
            if F["path"]:
                F["tgt"], F["trav"], F["free"] = F["path"].pop(0), 0.0, False
                F["free"] = F["freelast"] and not F["path"]
                return False
            return True
        v = to / d
        err = ang(math.atan2(v[0], v[1]) - F["psi"])
        if F["bill"]:
            self.face(F, dt, self.face_cam(F), 6.0)
        else:
            F["psi"] += float(np.clip(err, -6 * dt, 6 * dt))
        sp = F["spd"] * WALK_SPEED * (1.0 if F["bill"] else float(np.clip(1.0 - abs(err) / 1.2, 0.15, 1.0)))
        p += v * sp * dt
        if not F["free"]:
            for ox, oz, r in OBST:
                dv = p - np.array([ox, oz])
                l = float(np.linalg.norm(dv)) + 1e-6
                if l < r + 0.05:
                    p[:] = np.array([ox, oz]) + dv / l * (r + 0.05)
            p[0], p[1] = np.clip(p[0], BOUNDS[0], BOUNDS[1]), np.clip(p[1], BOUNDS[2], BOUNDS[3])
        F["phase"] += dt * 28.0 * sp / max(F["spd"], 0.1) * (F["sc"] ** 0.3)
        F["amp"] += (0.7 - F["amp"]) * min(1.0, 6 * dt)
        F["hop"] = 0.02 * abs(math.sin(F["phase"] * 0.5)) if F["bill"] else 0.0
        return F["trav"] > 16.0

    def walk(self, F, other, dt):
        """Çocukların gezintisi: dur, bazen arkadaşıyla sohbet et, sonra yeni hedefe git."""
        if F["wait"] > 0:
            F["wait"] -= dt
            F["amp"] += (0.0 - F["amp"]) * min(1.0, 8 * dt)
            if F["chat"]:
                v = other["p"] - F["p"]
                self.face(F, dt, math.atan2(v[0], v[1]), 5.0)
                F["hop"] = 0.035 * abs(math.sin(self.t * 7.0))
            else:
                F["hop"] = 0.0
            if F["wait"] <= 0:
                F["hop"] = 0.0
                self.pick(F, other)
            return
        if self.step(F, dt):
            F["chat"] = F["meet"] and other["on"] and float(np.linalg.norm(other["p"] - F["p"])) < 1.2
            F["wait"] = self.rng.uniform(1.4, 2.2) if F["chat"] else self.rng.uniform(0.7, 2.0)

    def emerging(self, F, dt):
        F["t"] += dt
        t = F["t"]
        x, z, sx, sy, sz = GIFTS[F["src"]][:5]
        top = FLOOR_Y + sy
        if t < 0:                                                                                    # henüz çıkmadı: kutuda gizli
            F["y0"], F["p"][:] = top - 0.8, (x, z)
            return
        if t < 0.9:                                                                                  # kutudan yükselir
            F["y0"] = top - 0.8 + 0.8 * float(smooth(t / 0.9))
            F["p"][:] = (x, z)
        elif t < 1.6:                                                                                # zıplayıp yere iner
            s = (t - 0.9) / 0.7
            e = float(smooth(s))
            F["p"][:] = np.array([x, z]) * (1 - e) + F["land"] * e
            F["y0"] = top * (1 - s) + FLOOR_Y * s + 0.2 * math.sin(math.pi * s)
            F["sc"] = F["sc0"] + (F["scw"] - F["sc0"]) * e
        else:
            F.update(y0=FLOOR_Y, wait=0.6, chat=False, hop=0.0, sc=F["scw"])
            if F["kind"] == "cocuk":
                F["mode"] = "walk"
                self.pick(F, F["mate"])
            else:
                F.update(mode="go", ta=0.0)
                self.route(F, F["spot"], F["fl"])
        F["hop"] = 0.0

    # ---- kız ile erkek arada bir yanaktan öpüşür ---------------------------------------------------
    def kiss_ctl(self, dt):
        """Ara sıra iki çocuğu aynı noktaya yürütür (yan yana, kameraya dönük); ikisi de varınca öpüşme oynar, sonra yürümeye devam ederler."""
        boy, girl = self.kids
        if boy["mode"] == "kwait" and girl["mode"] == "kwait":
            for F in self.kids:
                F.update(mode="kiss", ta=0.0)
        self.kiss_t -= dt
        if self.kiss_t > 0 or not all(F["on"] and F["mode"] == "walk" for F in self.kids):
            return
        mid = (boy["p"] + girl["p"]) / 2
        s, dist, _ = reach(self.nodes, self.adj, boy["p"])
        ids = np.array(sorted(dist))
        dm = np.linalg.norm(self.nodes[ids] - mid, axis=1)
        ok = self.vis[ids] & (dm > 0.5) & (np.array([dist[i] for i in ids]) < 4.5)                       # ekranda tam görünen, yürüyerek yakın yer
        ids = ids[ok]
        if not len(ids):
            self.kiss_t = 4.0
            return
        S = self.nodes[int(self.rng.choice(ids[np.argsort(np.linalg.norm(self.nodes[ids] - mid, axis=1))[:8]]))]
        psi = math.atan2(self.cam_xz[0] - S[0], self.cam_xz[1] - S[1])
        xdir = np.array([math.cos(psi), -math.sin(psi)])                                              # çocuğun yerel x ekseni (dünyada)
        for F, side in ((boy, -1.0), (girl, 1.0)):
            F.update(mode="kgo", kpsi=psi, trav=0.0)
            self.route(F, S + xdir * side * 0.19, True)
        self.kiss_t = 99.0                                                                              # süre, öpücük bitince başlar

    def act_kiss(self, F, dt):
        """Erkek kıza doğru eğilir, yanağına öper; kız hafifçe eğilip güler (zıplar); sonra yeniden yürürler."""
        ta, boy = F["ta"], F["k"] == 0
        F["ta"] += dt
        F["amp"] += (0.0 - F["amp"]) * min(1.0, 8 * dt)
        self.face(F, dt, F["kpsi"], 6.0)
        k = float(smooth(np.clip(ta / 0.7, 0, 1)) * (1 - smooth(np.clip((ta - 2.3) / 0.6, 0, 1))))     # eğilme: 0 -> 1 -> 0
        peck = 0.5 + 0.5 * math.sin(ta * 9.0) if 0.9 < ta < 2.0 else 0.0                                # küçük "öpücük" hareketleri
        F["hop"] = 0.0 if boy else 0.035 * abs(math.sin(ta * 7.0)) * float(smooth(np.clip((ta - 1.5) / 0.4, 0, 1)) * (1 - smooth(np.clip((ta - 2.8) / 0.4, 0, 1))))
        sep = float(np.hypot(*(np.asarray(F["p"]) - np.asarray(F["mate"]["p"]))))                       # baş boyu ~0.5: iki baş da yarım aralık kadar eğilir
        tilt = float(np.clip(math.asin(min(0.8, sep * 0.5 / 0.5)) + 0.08, 0.2, 0.55))
        self.ease(F, dt, 10, lean=(-1.0 if boy else 1.0) * k * (tilt + 0.03 * peck * boy), pose=0.0,
                  ga=0.0 if boy else 0.7 * k, gb=0.0 if boy else 0.7 * k)
        if ta > 3.2:
            F.update(mode="walk", wait=0.3, chat=False, hop=0.0)
            self.ease(F, 1.0, 1.0, lean=0.0, ga=0.0, gb=0.0)
            self.pick(F, F["mate"])
            self.kiss_t = self.rng.uniform(14.0, 24.0)

    # ---- sürpriz sahneleri (varış noktasında oynanan animasyonlar) --------------------------------
    def act(self, F, dt):
        F["ta"] += dt
        ta = F["ta"]
        getattr(self, "act_" + F["kind"])(F, dt, ta)

    def act_foto(self, F, dt, ta):
        """Fotoğraf duvara yürür, arkasını dönüp sıçrar ve tablonun yanına 'çakılır'; lamba yanar."""
        tx = -3.945
        yend = PIC2_Y - F["cy"]
        F["amp"] += (0.0 - F["amp"]) * min(1.0, 8 * dt)
        F["hop"] = 0.0
        if ta < 1.6:
            self.face(F, dt, math.pi / 2, 4.5)
            F["bill"] = False
            return
        s = (ta - 1.6) / 0.8
        if s < 1.0:                                                                                  # sıçrayış (yay çizerek)
            e = float(smooth(s))
            F["p"][:] = (-3.4 + (tx + 3.4) * e, PIC2_Z)
            F["y0"] = FLOOR_Y + (yend - FLOOR_Y) * e + 0.35 * math.sin(math.pi * s)
            F["sc"] = F["scw"] + (1.0 - F["scw"]) * e
            F["psi"] = math.pi / 2
            F["hide1"] = s > 0.55
            return
        tau = ta - 2.4                                                                               # çarpma: sönümlü sarsıntı
        F.update(hide1=True, hide2=False, psi=math.pi / 2, y0=yend, lamp=float(np.clip(tau / 1.2, 0, 1)))
        F["p"][:] = (tx, PIC2_Z)
        F["sc"] = 1.0 + 0.06 * math.exp(-5 * tau) * math.sin(22 * tau)
        F["static"] = tau > 2.2
        if F["static"]:
            F["sc"] = 1.0

    def act_kalp(self, F, dt, ta):
        """Kalpler duvara, oradan kitaplığa tırmanır; üst rafın boş köşesine geçip sarılarak kar yağışını izler."""
        t = ta - F["delay"]
        x = F["spot"][0]
        F["p"][:] = (x, HZ_WALL)
        if t < 0:
            self.face(F, dt, 0.0, 6.0)
            return
        Tc = 7.0
        s = float(np.clip(t / Tc, 0, 1))
        F["y0"] = FLOOR_Y + (SIT_Y - FLOOR_Y) * s
        if s < 1.0:                                                                                  # tırmanış: kollar sırayla yukarı uzanır
            F["phase"] += dt * 7.0
            self.face(F, dt, 0.0, 6.0)
            self.ease(F, dt, 10, ga=2.3 + 0.6 * math.sin(F["phase"]), gb=2.3 + 0.6 * math.sin(F["phase"] + math.pi), amp=0.9, lean=0.0)
            F["hop"] = 0.0
            return
        w = t - Tc
        h = float(np.clip(w / 0.8, 0, 1))                                                            # rafın içine adım atıp zıplar
        F["p"][:] = (x, HZ_WALL + (HZ_SIT - HZ_WALL) * float(smooth(h)))
        F["y0"] = SIT_Y + 0.14 * math.sin(math.pi * h)
        self.face(F, dt, 0.35, 2.0)                                                                  # sarılma
        sg = -1.0 if F["k"] == 0 else 1.0
        arm = dict(ga=1.5, gb=0.45) if F["k"] == 0 else dict(ga=0.45, gb=1.5)
        self.ease(F, dt, 3, amp=0.0, lean=sg * (0.22 + 0.02 * math.sin(1.3 * ta)), **arm)
        F["sc"] = 1.0 + 0.03 * math.sin(3.2 * ta)                                                    # kalp atışı
        F["hop"] = 0.0

    def act_ayi(self, F, dt, ta):
        """Ayıcık şöminenin önüne gelir, ateşe dönüp oturur ve ellerini ısıtır."""
        F["amp"] += (0.0 - F["amp"]) * min(1.0, 8 * dt)
        F["hop"] = 0.0
        self.face(F, dt, -2.0, 4.0)                                                                  # ateşe doğru, hafif kameraya dönük
        pf = float(smooth((ta - 0.9) / 1.5))
        F["y0"] = FLOOR_Y - 0.09 * pf
        self.ease(F, dt, 10, pose=-1.4 * pf, lean=0.025 * math.sin(1.7 * ta) * pf)

    # ---- kare ------------------------------------------------------------------------------------
    def update(self, dt, A, x0):
        dt = min(dt, 0.1)
        self.t += dt
        self.kiss_ctl(dt)
        for i, L in enumerate(self.lids):
            L["s"] += float(np.clip(L["goal"] - L["s"], -dt / 2.5, dt / 4.5))                         # açılış ~4.5 sn, kapanış ~2.5 sn
            th = lid_angle(L["s"])
            if self.dirty or abs(th - L["th"]) > 1e-4:
                L["th"] = th
                sl = slice(x0 + L["sl"].start, x0 + L["sl"].stop)
                A["P"][sl], A["nrm"][sl] = lid_pose(L, th)
                A["tb"][sl] = np.where(L["under"] & (th < 0.12), 1e9, -10.0)
            if th > 1.2 and not self.done[i]:
                self.done[i] = True
                self.release(i)
        for F in self.rigs:
            sl = slice(x0 + F["sl"].start, x0 + F["sl"].stop)
            if not F["on"]:
                A["tb"][sl] = 1e9
                continue
            if F["mode"] == "emerge":
                self.emerging(F, dt)
            elif F["mode"] == "walk":
                self.walk(F, F["mate"], dt)
            elif F["mode"] == "go":
                if self.step(F, dt):
                    F.update(mode="act", ta=0.0, amp=0.0)
            elif F["mode"] == "kgo":
                if self.step(F, dt):
                    F["mode"] = "kwait"
            elif F["mode"] == "kwait":
                F["amp"] += (0.0 - F["amp"]) * min(1.0, 8 * dt)
                self.face(F, dt, F["kpsi"], 6.0)
            elif F["mode"] == "kiss":
                self.act_kiss(F, dt)
            else:
                self.act(F, dt)
            if F["static"] and not self.dirty:
                continue
            pr = F["pr"]
            A["P"][sl], A["nrm"][sl] = pose_rig(F, F["p"][0], F["p"][1], F["y0"], F["psi"], F["phase"], F["amp"], F["hop"],
                                                 pr["pose"], pr["ga"], pr["gb"], pr["lean"], F["sc"])
            tb = np.full(len(F["P"]), -10.0)
            if F["mode"] == "emerge" and F["t"] < 0:
                tb[:] = 1e9
            tb[F["m1"] & F["hide1"]] = 1e9
            tb[F["m2"] & F["hide2"]] = 1e9
            if F["kind"] == "foto":                                                         # fotoğraf gereğinden yoğun: küçükken ve duvardayken seyrelt
                tb[(F["rnd"] > (max(0.3, F["sc"] ** 2 * 2.5) if F["sc"] < 0.95 else 0.7)) & ~(F["fr"] & (F["sc"] >= 0.95))] = 1e9
            A["tb"][sl] = tb
            if F["kind"] == "foto":
                A["emit"][sl] = np.where(F["m2"], 0.5 * F["lamp"], F["emit"])
        self.dirty = False


# ----------------------------------------------------------------------------
# DOKULAR  (takvim, halı yazısı, tablo fotoğrafı)
# ----------------------------------------------------------------------------
def _font(px):
    pygame.font.init()
    return pygame.font.SysFont("arialblack,arial,segoeui,dejavusans,liberationsans,freesans", px, bold=True)


def _rgb(surf):
    return np.transpose(pygame.surfarray.array3d(surf), (1, 0, 2)).astype(np.float32)


def load_photo(path=None):
    """Tablo fotoğrafı (H, W, 3) float 0..255: --foto ile verilen resim ya da gömülü bebek fotoğrafı."""
    for src in ((path,) if path else ()) + (None,):
        try:
            im = pygame.image.load(src) if src else pygame.image.load(io.BytesIO(base64.b64decode(FOTO_JPG)), "foto.jpg")
            w, h = im.get_size()
            tw = int(h * 104 / 148)                                      # tablo oranına ortadan kırp
            im = im.subsurface(((w - tw) // 2, 0, tw, h)) if tw <= w else im.subsurface((0, (h - int(w * 148 / 104)) // 2, w, int(w * 148 / 104)))
            return _rgb(pygame.transform.smoothscale(im.convert(24), (104, 148)))
        except Exception as e:                                           # bozuk dosya -> gömülüye dön
            print("Fotoğraf okunamadı:", e) if src else print("Gömülü fotoğraf yok, düz renk kullanılıyor")
    return np.full((148, 104, 3), (150, 120, 100), np.float32)


def text_mask(text, px_h=72):
    t = _font(px_h).render(text, True, (255, 255, 255))
    s = pygame.Surface((t.get_width() + 12, t.get_height() + 12))
    s.blit(t, (6, 6))
    return _rgb(s)[..., 0] / 255.0


GUN_ADLARI = ("PAZARTESİ", "SALI", "ÇARŞAMBA", "PERŞEMBE", "CUMA", "CUMARTESİ", "PAZAR")


def calendar_texture(year):
    """Tek yapraklı masa takvimi: kırmızı EKİM şeridi, dev 31, haftanın günü ve yıl."""
    w, h = 330, 300
    s = pygame.Surface((w, h))
    s.fill((250, 244, 230))
    pygame.draw.rect(s, (176, 30, 50), (0, 0, w, 96))
    for i in range(7):                                                       # spiral halkalar
        x = 30 + i * 45
        pygame.draw.circle(s, (40, 30, 30), (x, 14), 9)
        pygame.draw.circle(s, (232, 206, 120), (x, 12), 6)
    for txt, px, y, col in (("EKİM", 70, 22, (255, 240, 226)), ("31", 190, 82, (176, 30, 50)),
                            (GUN_ADLARI[calendar.weekday(year, 10, 31)], 38, 232, (70, 60, 56)),
                            (str(year), 30, 266, (150, 120, 90))):
        t = _font(px).render(txt, True, col)
        s.blit(t, ((w - t.get_width()) // 2, y))
    pygame.draw.rect(s, (92, 58, 34), (0, 0, w, h), 8)                       # ahşap çerçeve
    return _rgb(pygame.transform.smoothscale(s, (110, 100)))                 # önceden süzülmüş (hücre başına ~6 texel)


def bilinear(img, u, v):
    h, w = img.shape[:2]
    x, y = np.clip(u * w - 0.5, 0, w - 1.001), np.clip(v * h - 0.5, 0, h - 1.001)
    x0, y0 = x.astype(int), y.astype(int)
    fx, fy = (x - x0)[..., None], (y - y0)[..., None]
    return (img[y0, x0] * (1 - fx) * (1 - fy) + img[y0, x0 + 1] * fx * (1 - fy) + img[y0 + 1, x0] * (1 - fx) * fy + img[y0 + 1, x0 + 1] * fx * fy)


# ----------------------------------------------------------------------------
# KAMERA + ÖNCELİK (z-buffer)
# ----------------------------------------------------------------------------
class Cam:
    """Sabit köşe kamerası. dirs: her hücrenin dünya ışını (t = kamera derinliği)."""

    def __init__(self, C, R):
        self.C, self.R, self.K = C, R, K_SCALE * R
        self.cx, self.cyy = 0.47 * C, 0.44 * R
        rr, cc = np.mgrid[0:R, 0:C]
        cy, sy, cp, sp = math.cos(CAM_YAW), math.sin(CAM_YAW), math.cos(PITCH), math.sin(PITCH)
        self.cy, self.sy, self.cp, self.sp = cy, sy, cp, sp
        self.pos = np.array([CAM_DIST * cp * sy, CAM_DIST * sp + TARGET_Y, -CAM_DIST * cp * cy])
        self.right = np.array([cy, 0.0, sy])
        self.up = np.array([-sp * sy, cp, sp * cy])
        self.fwd = np.array([-cp * sy, -sp, cp * cy])
        U, V = (cc - self.cx) / self.K, (self.cyy - rr) / self.K
        self.dirs = self.fwd + U[..., None] * self.right + V[..., None] * self.up

    def project(self, P):
        P = np.asarray(P)
        x = P[:, 0] * self.cy + P[:, 2] * self.sy
        z = -P[:, 0] * self.sy + P[:, 2] * self.cy
        y = P[:, 1] - TARGET_Y
        Zc = -y * self.sp + z * self.cp + CAM_DIST
        zz = np.maximum(Zc, 0.1)
        return self.cx + self.K * x / zz, self.cyy - self.K * (y * self.cp + z * self.sp) / zz, Zc


def zpick(c0, r0, Zc, R, C, limit=None):
    """Her hücre için en yakın noktayı seç (2x2'lik sprite). -> (hücre indeksleri, o hücrenin noktası).
    limit: sabit sahnenin derinliği; ondan uzaktaki noktalar görünmez. Sadece noktaların kapladığı kutuda çalışır."""
    sub = np.flatnonzero((c0 >= -1) & (c0 < C) & (r0 >= -1) & (r0 < R))
    if len(sub) == 0:
        return np.zeros(0, np.int64), np.zeros(0, np.int64)
    c0, r0, z = c0[sub], r0[sub], Zc[sub]
    cl, rl, ch, rh = max(c0.min(), 0), max(r0.min(), 0), min(c0.max() + 1, C - 1), min(r0.max() + 1, R - 1)
    W, H = ch - cl + 1, rh - rl + 1
    lim = None if limit is None else limit.reshape(R, C)
    order = np.argsort(-z, kind="stable")                         # uzaktan yakına; en yakın en son yazılır
    zo = z[order][:, None]
    c = c0[order][:, None] + np.array([0, 1, 0, 1])               # her noktanın 2x2 hücresi (N, 4)
    r = r0[order][:, None] + np.array([0, 0, 1, 1])
    ok = (c >= cl) & (c <= ch) & (r >= rl) & (r <= rh)
    if lim is not None:
        ok &= zo < lim[np.clip(r, rl, rh), np.clip(c, cl, ch)] + 0.03
    win = np.full(W * H, -1, np.int64)
    win[((r - rl) * W + (c - cl))[ok]] = np.broadcast_to(order[:, None], ok.shape)[ok]   # tekrarda son yazılan (en yakın) kalır
    cells = np.flatnonzero(win >= 0)
    return (cells // W + rl) * C + cells % W + cl, sub[win[cells]]


# ----------------------------------------------------------------------------
# IŞIKLAR
# ----------------------------------------------------------------------------
LIGHT_POS = np.array([[-1.6, 2.6, 3.0],                 # 0 pencere: ay / şafak
                      [WALL_X + 0.9, 0.2, FP_ZC],       # 1 şömine
                      LAMP_POS,                         # 2 tablo lambası
                      [0.0, 0.15, 0.0],                 # 3 platform ampulleri
                      [4.0, 4.0, -4.0],                 # 4 soğuk dolgu
                      [TREE_X, 1.4, TREE_Z - 0.6]], np.float32)   # 5 ağaç ışıkları
LIGHT_RAD = np.array([7.5, 3.4, 4.8, 2.4, 12.0, 3.2], np.float32)
N_LIGHT = len(LIGHT_POS)
LIGHT_RAD2 = (LIGHT_RAD ** 2).astype(np.float32)
LUMA = np.array([0.30, 0.59, 0.11], np.float32)


def light_colors(G, d, p):
    """Kare başına ışık renkleri (N_LIGHT+1, 3); sonuncusu pencerenin zemine düşen ışık lekesi.
    Renk teorisi: soğuk mavi ay/dolgu ışığına karşı sıcak turuncu şömine/lamba/ağaç (tamamlayıcı)."""
    moon, sun = np.array([0.20, 0.34, 0.95]), np.array([1.0, 0.62, 0.38])
    moonf = (1 - d) * (1 - 0.8 * float(smooth((p - 0.55) / 0.3)))
    sunf = d * float(smooth(d * 1.3))
    dip = 1 - 0.3 * math.exp(-((d - 0.45) / 0.18) ** 2)
    key = (moon * moonf + sun * sunf) * dip + 0.05
    hue = (G * 0.12) % 5
    i, f = int(hue), hue - int(hue)
    bulb = lerp(np.array(BULB_COLORS[i % 5]) / 255, np.array(BULB_COLORS[(i + 1) % 5]) / 255, float(smooth(f)))
    flick = 0.9 + 0.16 * math.sin(G * 9.0) + 0.1 * math.sin(G * 23.1)
    cols = [key * 1.25, np.array([1.0, 0.42, 0.14]) * 1.5 * flick, np.array([1.0, 0.78, 0.46]) * 0.7 * (1 + 0.12 * math.sin(G * 1.7)),
            bulb * 0.9, lerp(np.array([0.50, 0.50, 0.85]), np.array([0.7, 0.55, 0.5]), d),
            np.array([1.0, 0.74, 0.42]) * 0.6 * (1 + 0.1 * math.sin(G * 2.3)), (moon * 0.62 * moonf + sun * sunf) * dip]
    return np.array(cols, np.float32)


def grade(lin, vig, dim=1.0):
    """Renk düzenleme: film eğrisi + soğuk mavi-mor gölge / sıcak amber vurgu (tamamlayıcı) + hafif doygunluk + vinyet."""
    y = 1.0 - np.exp(-1.55 * dim * lin)
    L = (y @ LUMA)[:, None]
    y += np.clip(1.0 - 2.2 * L, 0, 1) ** 1.5 * SHADOW_TINT + np.clip(2.0 * L - 0.75, 0, 1) * HIGHLIGHT_TINT
    y = L + (y - L) * 1.12
    y *= vig[:, None]
    return (np.clip(y, 0, 1) * 255).astype(np.uint8)


SHADOW_TINT = np.array([0.012, 0.022, 0.07], np.float32)
HIGHLIGHT_TINT = np.array([0.07, 0.04, -0.03], np.float32)


# ----------------------------------------------------------------------------
# ODA  (köşe oda ışın izleme + sabit nesneler -> açılışta bir kez "pişirilir")
# ----------------------------------------------------------------------------
RUG_A0, RUG_A1, RUG_B0, RUG_B1 = -3.55, -1.25, -1.4, 1.4          # halı (kameraya hizalı; a: ekranda sağ, b: uzak)
PIC_W, PIC_H, PIC_Y1 = 1.10, 1.56, 2.72                           # tablo: genişlik, yükseklik, üst kenar
BLOBS = [(0, 0, 1.5, 0.45), (TREE_X, TREE_Z, 1.25, 0.55), (SNOW_X, SNOW_Z, 0.6, 0.5), (0.05, 1.45, 0.62, 0.45),
         (0.95, 1.2, 0.5, 0.4), (-0.55, 2.25, 0.4, 0.4), (1.75, 1.75, 0.6, 0.4), (1.9, 0.2, 0.4, 0.35)]
RUG_TEXT = (("MUTLU", 1.25, 0.6, 0.80), ("YILBAŞLARI", 1.85, 0.6, 0.04), ("LEYLİM", 1.35, 0.62, -0.74))
GOLD, CREAM = np.array([218.0, 168.0, 80.0]), np.array([236.0, 226.0, 200.0])


def dilate(m, r):
    out = m.copy()
    for dy in range(-r, r + 1):
        for dx in range(-r, r + 1):
            if dx * dx + dy * dy <= r * r + 1:
                out = np.maximum(out, np.roll(np.roll(m, dy, 0), dx, 1))
    return out


class Room:
    def __init__(self, cam, world, foto, year):
        self.cam, self.C, self.R = cam, cam.C, cam.R
        ph = load_photo(foto) / 255.0
        lum = (ph @ np.array([0.3, 0.55, 0.15]))[..., None]
        ph = (lum + (ph - lum) * 0.95) * np.array([1.06, 0.97, 0.88])                 # sıcak, hafif solmuş ton
        self.photo = ph.astype(np.float32)
        self.cal = calendar_texture(year)
        self.txt = [(m, dilate(m, 2), wd, hd, b0) for t, wd, hd, b0 in RUG_TEXT for m in [text_mask(t)]]
        self.trace()
        self.stamp(world.pack())
        self.prelight()
        self.make_sky()

    # ---- 1) ışın izleme: zemin, iki duvar, tavan + üstüne boyanan her şey ------------------------
    @np.errstate(all="ignore")
    def trace(self):
        R, C, cam = self.R, self.C, self.cam
        O, dx, dy, dz = cam.pos, cam.dirs[..., 0], cam.dirs[..., 1], cam.dirs[..., 2]

        def hit(num, den, ok):
            return np.where(ok, num / np.where(ok, den, 1.0), 1e9)

        ts = np.stack([hit(FLOOR_Y - O[1], dy, dy < -1e-6), hit(WALL_Z - O[2], dz, dz > 1e-6),
                       hit(WALL_X - O[0], dx, dx < -1e-6), hit(CEIL_Y - O[1], dy, dy > 1e-6)])
        surf, t = ts.argmin(0), np.minimum(ts.min(0), 60.0)
        X, Y, Z = O[0] + dx * t, O[1] + dy * t, O[2] + dz * t
        isf, wb, wlf, ce = (surf == i for i in range(4))
        wl = wb | wlf
        A = np.where(wb, X, Z)                                          # duvar boyunca (ekranda sağa doğru artar)
        alb, shd, gloss, emis = np.zeros((R, C, 3)), np.ones((R, C)), np.zeros((R, C)), np.zeros((R, C, 3))
        nrm = np.zeros((R, C, 3))
        nrm[isf], nrm[wb], nrm[wlf], nrm[ce] = (0, 1, 0), (0, 0, -1), (1, 0, 0), (0, -1, 0)

        def paint(m, color, gl=None, sh=None):
            alb[m] = np.broadcast_to(color, (R, C, 3))[m]
            if gl is not None:
                gloss[m] = gl
            if sh is not None:
                shd[m] = np.broadcast_to(sh, (R, C))[m]

        # -- zemin: tahta + halı
        pl, fz = np.floor((Z + 9) / 0.42), ((Z + 9) / 0.42) % 1
        xo = X + pl * 0.37
        fcol = np.array([124.0, 82.0, 52.0]) * ((0.88 + 0.1 * np.sin(xo * 7 + pl * 2.3) + 0.06 * np.sin(xo * 26 + pl)) * (0.88 + 0.2 * np.abs(np.sin(pl * 12.9))))[..., None]
        fcol = np.where(((fz < 0.07) | ((xo % 1.7) < 0.04))[..., None], fcol * 0.42, fcol)
        crr, srr = math.cos(CAM_YAW), math.sin(CAM_YAW)
        ra, rb = X * crr + Z * srr - (RUG_A0 + RUG_A1) / 2, -X * srr + Z * crr
        hw = (RUG_A1 - RUG_A0) / 2
        edge = np.minimum(np.minimum(ra + hw, hw - ra), np.minimum(rb - RUG_B0, RUG_B1 - rb))
        pa, pb = ra * 2.4, rb * 2.4
        rcol = np.where((((pa + pb) % 1.0 < 0.08) | ((pa - pb) % 1.0 < 0.08))[..., None], [168.0, 54.0, 66.0], [118.0, 22.0, 38.0])
        rcol = np.where(((np.abs(((ra * 1.7) % 1.0) - 0.5) < 0.07) & (np.abs(((rb * 1.7) % 1.0) - 0.5) < 0.07))[..., None], [226.0, 176.0, 84.0], rcol)
        zig = np.abs(((ra + rb) * 3.4) % 2.0 - 1.0) > 0.5
        for lo, hi, c in ((0.26, 0.34, [28.0, 96.0, 62.0]), (0.14, 0.26, None), (0.07, 0.14, [34.0, 100.0, 66.0]), (-9, 0.07, GOLD)):
            m = ((edge > lo) & (edge <= hi))[..., None]
            rcol = np.where(m, np.where(zig[..., None], CREAM, [190.0, 40.0, 56.0]) if c is None else c, rcol)
        for layer, color, thr in ((1, [52.0, 8.0, 22.0], 0.3), (0, [255.0, 224.0, 140.0], 0.5)):   # halı yazıları: önce kontur, sonra dolgu
            for line in self.txt:
                wd, hd, b0 = line[2:]
                u, v = ra / wd + 0.5, (b0 + hd / 2 - rb) / hd
                ins = (u >= 0) & (u < 1) & (v >= 0) & (v < 1)
                a = np.where(ins, bilinear(line[layer][..., None], u, v)[..., 0], 0.0)
                rcol = np.where((a > thr)[..., None], color, rcol)
        rug = edge > 0
        alb[isf] = (np.where(rug[..., None], rcol, fcol) * 0.62)[isf]
        gloss[isf] = np.where(rug, 0.0, 0.25)[isf]
        shd = np.where(isf, shd * (1 - 0.35 * np.exp(-(X - WALL_X) / 0.45)) * (1 - 0.35 * np.exp(-(WALL_Z - Z) / 0.45)), shd)
        for bx, bz, br_, st in BLOBS:                                   # nesnelerin zemindeki yumuşak gölgesi
            shd *= np.where(isf, 1 - st * np.exp(-(((X - bx) ** 2 + (Z - bz) ** 2) / (br_ * br_)) * 1.6), 1.0)
        # pencere ışığının zemine düşen lekesi
        d0 = unit(np.array([-0.3, 0.8, 0.55]))
        s_ = (WALL_Z - Z) / d0[2]
        xw_, yw_ = X + d0[0] * s_, FLOOR_Y + d0[1] * s_
        xm, ym = (WX0 + WX1) / 2, WY0 + 0.56 * (WY1 - WY0)
        pm = smooth((xw_ - WX0) / 0.1) * smooth((WX1 - xw_) / 0.1) * smooth((yw_ - WY0) / 0.1) * smooth((WY1 - yw_) / 0.1)
        self.patch = np.where(isf, pm * (np.abs(xw_ - xm) > 0.06) * (np.abs(yw_ - ym) > 0.06) * (s_ > 0), 0.0)

        # -- duvarlar: desenli kağıt, lambri, korkuluk, süpürgelik, kartonpiyer; tavan: tahta + kiriş
        pu, pv = (A * 2.4) % 1, (Y * 2.4) % 1
        dd = np.abs(pu - 0.5) + np.abs(pv - 0.5)
        pap = (np.abs(dd - 0.5) < 0.09) | (dd < 0.13) | ((np.abs(pu - 0.5) < 0.05) & (pv > 0.3) & (pv < 0.7))
        paint(wl, np.array([36.0, 48.0, 74.0]) * ((0.9 + 0.2 * np.sin(A * 3.1 + Y * 1.7)) * np.where(pap, 1.25, 0.8))[..., None])
        px_, py_ = (A * 0.9) % 1, ((Y - FLOOR_Y) * 1.1) % 1
        groove = (px_ < 0.05) | (px_ > 0.95) | (py_ < 0.06) | (py_ > 0.94)
        paint(wl & (Y < 0.72), np.array([30.0, 62.0, 48.0]) * np.where(groove, 0.5, 0.95 + 0.12 * np.sin(A * 11 + Y * 3))[..., None], 0.2)
        paint(wl & (Y >= 0.72) & (Y < 0.82), [150.0, 112.0, 62.0])
        paint(wl & (Y < FLOOR_Y + 0.2), [130.0, 90.0, 60.0])
        paint(wl & (Y > CEIL_Y - 0.3), [140.0, 100.0, 62.0])
        ao = (1 - 0.40 * np.exp(-np.where(wb, X - WALL_X, WALL_Z - Z) / 0.35)) * (1 - 0.35 * np.exp(-(CEIL_Y - Y) / 0.6)) * (1 - 0.3 * np.exp(-(Y - FLOOR_Y) / 0.35))
        shd = np.where(wl, shd * ao, shd)
        cpl = ((X + 20) / 0.5) % 1
        ccol = np.array([66.0, 44.0, 32.0]) * (0.85 + 0.2 * np.sin(np.floor((X + 20) / 0.5) * 7.1))[..., None]
        ccol = np.where((cpl < 0.06)[..., None], ccol * 0.5, ccol)
        ccol = np.where((np.abs(((X + 2.6) % 3.4) - 1.7) < 0.2)[..., None], np.array([44.0, 28.0, 20.0]) * (0.9 + 0.2 * np.sin(Z * 9))[..., None], ccol)
        paint(ce, ccol, sh=0.8)

        # -- şömine içi (kor), tablo (bebek fotoğrafı), tablo lambası
        fb = wlf & (np.abs(Z - FP_ZC) < 0.7 * FP_S) & (Y < FLOOR_Y + FP_S * (0.5 - FLOOR_Y))
        paint(fb, [34.0, 20.0, 16.0])
        emis[fb] = (np.array([1.0, 0.36, 0.1]) * (0.3 * np.exp(-((Y - FLOOR_Y) / 0.5)))[..., None])[fb]
        pa0, pa1, py0, fr_o, mat = FP_ZC - PIC_W / 2, FP_ZC + PIC_W / 2, PIC_Y1 - PIC_H, 0.16, 0.06
        box = lambda e: wlf & (Z > pa0 - e) & (Z < pa1 + e) & (Y > py0 - e) & (Y < PIC_Y1 + e)
        in_out, in_mat, in_pic = box(fr_o), box(mat), box(0.0)
        dfr = np.minimum(np.minimum(Z - (pa0 - fr_o), (pa1 + fr_o) - Z), np.minimum(Y - (py0 - fr_o), (PIC_Y1 + fr_o) - Y))
        paint(in_out, np.array([206.0, 158.0, 74.0]) * np.where(dfr < 0.03, 1.15, np.where(dfr < 0.07, 0.8, np.where(dfr < 0.11, 1.0, 0.7)))[..., None], 0.5)
        paint(in_mat, [196.0, 178.0, 140.0], 0.0)
        pu_, pv_ = np.clip((Z - pa0) / PIC_W, 0, 1), np.clip((PIC_Y1 - Y) / PIC_H, 0, 1)
        vg = np.clip(1 - 0.38 * ((pu_ - 0.5) ** 2 + (pv_ - 0.5) ** 2) * 4, 0.5, 1.0)       # kenarlarda vinyet
        paint(in_pic, np.clip(bilinear(self.photo, pu_, pv_), 0, 1) ** 0.72 * 255.0 * (1.05 * vg)[..., None], 0.35, shd * (0.82 + 0.34 * pv_ ** 0.8))
        lamp = wlf & (Z > FP_ZC - 0.32) & (Z < FP_ZC + 0.32) & (Y > PIC_Y1 + fr_o + 0.04) & (Y < PIC_Y1 + fr_o + 0.1)
        paint(lamp, [210.0, 160.0, 70.0])
        emis[lamp] = np.array([1.0, 0.8, 0.45]) * 0.5

        # -- pencere: cam (gökyüzü her karede), çerçeve, denizlik, perdeler (arka yeşil + ön kırmızı kadife), valans
        inglass = wb & (X > WX0) & (X < WX1) & (Y > WY0) & (Y < WY1)
        frame = wb & (X > WX0 - 0.16) & (X < WX1 + 0.16) & (Y > WY0 - 0.16) & (Y < WY1 + 0.16) & ~inglass
        mull = inglass & ((np.abs(X - xm) < 0.045) | (np.abs(Y - ym) < 0.045))
        glass = inglass & ~mull
        paint(frame | mull, np.array([112.0, 74.0, 44.0]) * np.where((X < WX0) | (Y > WY1), 0.8, 1.05)[..., None], 0.3)
        sill = wb & (Y > WY0 - 0.3) & (Y < WY0 - 0.15) & (X > WX0 - 0.32) & (X < WX1 + 0.32)
        paint(sill, [186.0, 128.0, 80.0], 0.4)
        nrm[sill] = (0, 0.6, -0.8)
        under = wb & (X > WX0 - 0.4) & (X < WX1 + 0.4) & (Y < WY0 - 0.3) & (Y > WY0 - 1.1)
        shd = np.where(under, shd * (0.55 + 0.45 * smooth((WY0 - 0.3 - Y) / 0.8)), shd)
        sway, hem = 0.13 * np.sin(Y * 0.8), FLOOR_Y + 0.04 + 0.04 * np.sin(X * 9)
        for side in (-1, 1):
            for oo, ib, tp, cc_, fq, ph0 in ((1.15, 0.45, 0.85, (26.0, 78.0, 56.0), 12.0, 1.3), (0.85, 0.85, 1.0, (122.0, 20.0, 34.0), 15.0, 0.0)):
                pull = tp * np.exp(-((Y - TIE_Y) / 0.55) ** 2)
                if side < 0:
                    s_, m = X - (WX0 - oo), wb & (X > WX0 - oo) & (X < WX0 + ib - pull)
                else:
                    s_, m = (WX1 + oo) - X, wb & (X < WX1 + oo) & (X > WX1 - ib + pull)
                m &= (Y < WY1 + 0.3) & (Y > hem)
                phi = s_ * fq + 0.8 * np.sin(Y * 1.6 + s_ * 2.0 + ph0) + sway * (1.5 - 0.2 * Y)
                nf = 0.5 + 0.5 * np.cos(phi)
                c = np.array(cc_) * (0.62 + 0.55 * nf)[..., None]
                c = np.where((np.abs(Y - TIE_Y) < 0.05)[..., None], [236.0, 176.0, 72.0], c)           # bağ ipi
                c = np.where((Y < hem + 0.07)[..., None], [226.0, 168.0, 70.0], c)                      # saçak
                paint(m, c, 0.25, 0.55 + 0.45 * nf)
                nrm[m] = unit(np.stack([0.85 * np.sin(phi) * side, np.zeros((R, C)), -np.ones((R, C))], -1))[m]
                glass &= ~m
        edge_ = (WY1 - 0.05) - 0.14 * np.sin(np.pi * (((X - (WX0 - 0.95)) / 0.95) % 1))
        val = wb & (X > WX0 - 0.95) & (X < WX1 + 0.95) & (Y > edge_) & (Y < WY1 + 0.32)
        nfv = 0.5 + 0.5 * np.cos(X * 22 + Y * 2)
        vc = np.array([150.0, 24.0, 40.0]) * (0.65 + 0.5 * nfv)[..., None]
        vc = np.where((np.abs(Y - edge_) < 0.05)[..., None], [236.0, 176.0, 72.0], vc)
        vc = np.where((Y > WY1 + 0.28)[..., None], [220.0, 170.0, 70.0], vc)
        paint(val, vc, sh=0.6 + 0.45 * nfv)
        nrm[val] = (0, 0, -1)
        glass &= ~val

        # -- takvim: raftaki masa takvimi: duvara paralel sayfa (z artınca ekranda sağa gider)
        tq = (CAL_ORG[0] - O[0]) / dx
        u_, y_ = O[2] + dz * tq - CAL_ORG[2], O[1] + dy * tq
        near, pg_v = (tq > 0) & (tq < t), (CAL_Y0 + CAL_H - y_) / CAL_H
        page = near & (np.abs(u_) < CAL_W / 2) & (y_ > CAL_Y0) & (y_ < CAL_Y0 + CAL_H)
        frame = near & ~page & (np.abs(u_) < CAL_W / 2 + 0.012) & (y_ > CAL_Y0 - 0.012) & (y_ < CAL_Y0 + CAL_H + 0.012)
        hq = page | frame
        t = np.where(hq, tq, t)
        X, Y, Z = np.where(hq, O[0] + dx * tq, X), np.where(hq, y_, Y), np.where(hq, O[2] + dz * tq, Z)
        nrm[hq] = (1.0, 0.0, 0.0)
        paint(page, bilinear(self.cal, u_ / CAL_W + 0.5, pg_v) * 0.72, 0.05, 1.0)
        paint(frame, [96.0, 60.0, 36.0], 0.3, 0.9)
        shd[hq] = 1.0
        emis[hq] = 0.0

        self.t, self.nrm, self.alb, self.shd, self.gloss, self.emis = t, nrm, alb / 255.0, shd, gloss, emis
        self.pos = np.stack([X, Y, Z], -1)
        self.glass = glass & ~hq
        self.gX, self.gY = X[self.glass], Y[self.glass]
        self.gi = np.flatnonzero(self.glass.ravel())

    # ---- 2) sabit nesneleri (ağaç, kardan adam, şömine, hediyeler) hücrelere işle -------------------
    def stamp(self, W):
        R, C = self.R, self.C
        col_f, row_f, Zc = self.cam.project(W["P"])
        c0, r0 = np.floor(col_f).astype(np.int64), np.floor(row_f).astype(np.int64)
        keep = Zc > 1.0
        idx = np.flatnonzero(keep)
        cells, wi = zpick(c0[idx], r0[idx], Zc[idx], R, C, limit=self.t.ravel())
        g = idx[wi]
        for name, src in (("pos", W["P"]), ("nrm", W["nrm"]), ("alb", W["col"])):
            a = getattr(self, name).reshape(R * C, 3)
            a[cells] = src[g]
        for name, key in (("shd", "shade"), ("gloss", "gloss")):
            getattr(self, name).reshape(-1)[cells] = W[key][g]
        self.t.reshape(-1)[cells] = Zc[g]
        em = W["col"][g] * W["emit"][g][:, None]
        twk = W["twa"][g] > 0
        e = self.emis.reshape(R * C, 3)
        e[cells] = np.where(twk[:, None], 0.0, em)                     # titreşmeyenler sabit parlar
        self.tw_cell, self.tw_col = cells[twk & (W["emit"][g] > 0)], em[twk & (W["emit"][g] > 0)]
        sel = g[twk & (W["emit"][g] > 0)]
        self.tw_a, self.tw_f, self.tw_p = W["twa"][sel], W["twf"][sel], W["twp"][sel]
        self.fill_static(cells)
        self.glass.reshape(-1)[cells] = False
        self.gi = np.flatnonzero(self.glass.ravel())
        self.gX, self.gY = self.pos[..., 0].ravel()[self.gi], self.pos[..., 1].ravel()[self.gi]

    def fill_static(self, cells):
        """Sabit nesnelerde kalan tek hücrelik delikleri (üç yanı dolu ya da iki karşı yanı dolu) komşularının ortalamasıyla doldur."""
        R, C = self.R, self.C
        o = np.zeros(R * C, bool)
        o[cells] = True
        o = o.reshape(R, C)
        up, dn, lf, rt = (np.zeros_like(o) for _ in range(4))
        up[1:], dn[:-1], lf[:, 1:], rt[:, :-1] = o[:-1], o[1:], o[:, :-1], o[:, 1:]
        cnt = up.astype(np.uint8) + dn + lf + rt
        hole = ~o & ((cnt >= 3) | (up & dn) | (lf & rt))
        hy, hx = np.nonzero(hole)
        if len(hy) == 0:
            return
        nb = [(hy + dy, hx + dx) for dy, dx in ((-1, 0), (1, 0), (0, -1), (0, 1))]
        w = np.stack([o[y, x] for y, x in nb], 1).astype(np.float32)
        n = w.sum(1, keepdims=True)
        for name in ("pos", "nrm", "alb"):
            a = getattr(self, name)
            a[hy, hx] = sum(a[y, x] * w[:, i:i + 1] for i, (y, x) in enumerate(nb)) / n
        for name in ("shd", "gloss", "t"):
            a = getattr(self, name)
            a[hy, hx] = sum(a[y, x] * w[:, i] for i, (y, x) in enumerate(nb)) / n[:, 0]
        self.nrm[hy, hx] /= np.linalg.norm(self.nrm[hy, hx], axis=1, keepdims=True) + 1e-6
        self.glass[hy, hx] = False

    # ---- 3) her ışığın difüz/parlak katkısını bir kez hesapla ------------------------------------
    def prelight(self):
        R, C = self.R, self.C
        pos, nrm = self.pos.reshape(-1, 3).astype(np.float32), self.nrm.reshape(-1, 3).astype(np.float32)
        gl = self.gloss.reshape(-1).astype(np.float32)
        view = self.cam.pos.astype(np.float32) - pos
        view /= np.linalg.norm(view, axis=1, keepdims=True) + 1e-6
        self.D = np.zeros((R * C, N_LIGHT + 1), np.float32)
        self.S = np.zeros((R * C, N_LIGHT), np.float32)
        for i in range(N_LIGHT):
            dv = LIGHT_POS[i] - pos
            dist2 = (dv * dv).sum(1) + 1e-6
            l = dv / np.sqrt(dist2)[:, None]
            ndl = (nrm * l).sum(1)
            att = 1.0 / (1.0 + dist2 / LIGHT_RAD[i] ** 2)
            self.D[:, i] = np.clip((ndl + 0.35) / 1.35, 0, 1) * att
            h = l + view
            h /= np.linalg.norm(h, axis=1, keepdims=True) + 1e-6
            self.S[:, i] = np.clip((nrm * h).sum(1), 0, 1) ** 28 * att * gl * (ndl > -0.1) * 1.4
        self.D[:, N_LIGHT] = self.patch.reshape(-1)
        self.albshd = (self.alb * self.shd[..., None]).reshape(-1, 3).astype(np.float32)
        self.emis = self.emis.reshape(-1, 3).astype(np.float32)
        yy, xx = np.mgrid[0:R, 0:C]
        self.vig = np.clip(1.12 - 0.85 * (((xx / C - 0.5) * 1.5) ** 2 + ((yy / R - 0.5) * 1.7) ** 2), 0.3, 1.0).astype(np.float32).ravel()

    def base(self, cols, amb, sel=slice(None)):
        """Seçili hücrelerin (dilim ya da indeks) ışıklı rengi: albedo * (ortam + Σ ışık·difüz) + parlama + öz ışık."""
        return self.albshd[sel] * (amb + self.D[sel] @ cols) + self.S[sel] @ cols[:N_LIGHT] + self.emis[sel]

    # ---- 4) pencere gökyüzü (yalnızca cam hücreleri, her kare) --------------------------------------
    def make_sky(self):
        rng = np.random.default_rng(3)
        N = 750
        self.st = (np.sqrt(rng.uniform(0, 1, N) * (4.9 ** 2 - 1.1 ** 2) + 1.1 ** 2), rng.uniform(0, TAU, N), rng.uniform(0.3, 1.0, N),
                   rng.uniform(0, TAU, N), rng.uniform(0.8, 3.0, N))                      # yarıçap, açı, parlaklık, faz, hız
        self.flk = np.stack([rng.uniform(0, 1, 90), rng.uniform(0, 1, 90), rng.uniform(0.04, 0.12, 90), rng.uniform(0, TAU, 90)], 1)
        X, Y = self.gX, self.gY
        self.uu, self.vv = np.clip((X - WX0) / (WX1 - WX0), 0, 1), np.clip((Y - WY0) / (WY1 - WY0), 0, 1)
        uu, vv = self.uu, self.vv
        self.hh = 0.11 + 0.05 * np.sin(uu * 7 + 1) + 0.03 * np.sin(uu * 17 + 2)
        pine = np.zeros(len(uu), bool)
        for u0, hp in ((0.12, 0.30), (0.31, 0.22), (0.60, 0.34), (0.82, 0.25), (0.94, 0.31)):
            h0 = 0.11 + 0.05 * math.sin(u0 * 7 + 1) + 0.03 * math.sin(u0 * 17 + 2) - 0.02
            pine |= (vv > h0) & (vv < h0 + hp) & (np.abs(uu - u0) < 0.05 * (1 - (vv - h0) / hp))
        self.pine, self.hill = pine, vv < self.hh

    def sky(self, G, d, p):
        """Cam hücrelerinin renkleri (n, 3): gece -> şafak geçişi, ay, güneş, yıldızlar, kar, tepe, çam, tül."""
        X, Y, vv = self.gX, self.gY, self.vv
        night = lerp(np.array([24.0, 36.0, 80.0]), np.array([5.0, 8.0, 28.0]), (vv ** 0.8)[:, None]) / 255
        hor, mid, top = np.array([255.0, 168.0, 108.0]) / 255, np.array([206.0, 112.0, 148.0]) / 255, np.array([62.0, 72.0, 150.0]) / 255
        dwn = lerp(lerp(hor, mid, smooth(vv / 0.5)[:, None]), top, smooth((vv - 0.35) / 0.65)[:, None])
        sky = lerp(night, dwn, d)
        sunp = float(smooth((p - 0.33) / 0.5))
        sx_, sy_ = lerp(WX0 + 0.36, WX0 + 0.65, sunp), lerp(WY0 - 0.35, WY0 + 0.6, sunp)
        rs = np.hypot(X - sx_, Y - sy_)
        sky = sky + np.array([1.0, 0.62, 0.35]) * (np.exp(-rs * rs) * 0.6 * d)[:, None]
        sky = np.where(((rs < 0.2) & (d > 0.05))[:, None], np.array([1.0, 0.93, 0.7]) * (0.7 + 0.3 * d), sky)
        nz = np.sin(X * 1.7 + G * 0.06 + 1) * np.sin(Y * 2.6 + X * 0.5) + 0.5 * np.sin(X * 4.1 - G * 0.05) * np.sin(Y * 5.2 + 1.3)
        cloud = smooth((nz - 0.2) / 0.5) * np.exp(-((vv - 0.55) / 0.27) ** 2)
        sky = lerp(sky, lerp(np.array([70.0, 84.0, 130.0]), np.array([255.0, 176.0, 160.0]), d) / 255, (cloud * 0.55)[:, None])
        m_, mvis = float(np.clip(p / 0.85, 0, 1)), float(smooth(p * 25))                  # ay: yay çizerek batar
        mx, my = lerp(WX0 + 0.62 * (WX1 - WX0), WX1 - 0.2, m_), lerp(WY1 - 0.45, WY0 - 0.35, m_ ** 1.5)
        rm = np.hypot(X - mx, Y - my)
        sky = sky + np.array([0.5, 0.62, 1.0]) * (np.exp(-(rm / 0.6) ** 2) * 0.42 * (1 - d) * mvis)[:, None]
        lit = (rm < 0.3) & (np.hypot(X - mx - 0.11, Y - my - 0.05) > 0.27) & (mvis > 0.05)   # hilal
        moon = np.array([0.95, 0.93, 0.8]) * ((0.82 + 0.18 * np.sin(X * 37) * np.sin(Y * 29)) * (1 - 0.5 * d))[:, None]
        sky = np.where(lit[:, None], moon * mvis + sky * (1 - mvis), sky)
        st_r, st_a, st_b, st_ph, st_f = self.st                                          # dönen yıldızlar
        ang = st_a + 0.04 * G
        spx, spy = WX0 - 0.5 + st_r * np.cos(ang), WY0 - 1.2 + st_r * np.sin(ang)
        vis = (spx > WX0) & (spx < WX1) & (spy > WY0 + 0.45) & (spy < WY1)
        b = st_b * (0.65 + 0.35 * np.sin(G * st_f + st_ph)) * (1 - d) ** 1.4 * mvis * np.clip((spy - WY0 - 0.25) / 0.7, 0, 1)
        flake_y = WY1 - ((G * self.flk[:, 2] * 0.55 + self.flk[:, 1]) % 1) * (WY1 - WY0)
        flake_x = WX0 + (self.flk[:, 0] + 0.03 * np.sin(G * 0.8 + self.flk[:, 3])) % 1 * (WX1 - WX0)
        img = np.zeros(self.R * self.C, np.float32)
        wx, wy, wv = np.concatenate([spx[vis], flake_x]), np.concatenate([spy[vis], flake_y]), np.concatenate([b[vis], np.full(90, 0.7)])
        cf, rf, _ = self.cam.project(np.stack([wx, wy, np.full(len(wx), WALL_Z - 0.01)], 1))
        ci, ri = np.floor(cf + 0.5).astype(int), np.floor(rf + 0.5).astype(int)
        ok = (ci >= 0) & (ci < self.C) & (ri >= 0) & (ri < self.R)
        np.maximum.at(img, ri[ok] * self.C + ci[ok], wv[ok])
        hcol = lerp(np.array([40.0, 54.0, 96.0]), np.array([236.0, 160.0, 150.0]), d) / 255 * (0.75 + 0.5 * (vv / np.maximum(self.hh, 0.02)))[:, None]
        sky = np.where(self.hill[:, None], hcol, sky)
        sky = np.where(self.pine[:, None], lerp(np.array([8.0, 16.0, 26.0]), np.array([46.0, 36.0, 52.0]), d) / 255, sky)
        s = img[self.gi]
        sky = np.where(((s > 0.05) & ~self.hill & ~self.pine)[:, None], np.maximum(sky, np.array([0.85, 0.9, 1.0]) * np.clip(s * 1.6, 0, 1)[:, None]), sky)
        tul = 0.5 + 0.5 * np.cos(X * 30 + 0.5 * np.sin(Y * 2 + G * 0.3))                 # tül perde dokusu
        return (sky * (0.82 + 0.18 * tul)[:, None]).astype(np.float32)


def fill_holes(cells, lit, z, tmap, R, C):
    """Nokta bulutundaki 1 hücrelik delikleri doldur: en az 2 dolu komşusu olan ve arkasında sabit sahne
    daha uzakta kalan boş hücreler, komşularının ortalamasını alır."""
    r, c = cells // C, cells % C
    r0, c0, r1, c1 = max(r.min() - 1, 0), max(c.min() - 1, 0), min(r.max() + 2, R), min(c.max() + 2, C)
    H, W = r1 - r0, c1 - c0
    li = (r - r0) * W + (c - c0)
    occ = np.zeros(H * W, np.uint8)
    occ[li] = 1
    o = occ.reshape(H, W)
    cnt = o[:-2, 1:-1] + o[2:, 1:-1] + o[1:-1, :-2] + o[1:-1, 2:]
    hy, hx = np.nonzero((o[1:-1, 1:-1] == 0) & (cnt >= 2))
    if len(hy) == 0:
        return cells, lit
    hl = (hy + 1) * W + hx + 1                                           # deliklerin yerel indeksi
    col, zz = np.zeros((H * W, 3), np.float32), np.zeros(H * W, np.float32)
    col[li], zz[li] = lit, z
    nb = hl[:, None] + np.array([-W, W, -1, 1])
    w, n = occ[nb].astype(np.float32), cnt[hy, hx].astype(np.float32)
    hc = (hy + 1 + r0) * C + hx + 1 + c0
    ok = tmap.ravel()[hc] > (zz[nb] * w).sum(1) / n + 0.03
    hc, nb, w, n = hc[ok], nb[ok], w[ok], n[ok]
    return np.concatenate([cells, hc]), np.concatenate([lit, (col[nb] * w[..., None]).sum(1) / n[:, None]])


# ----------------------------------------------------------------------------
# SAHNE  (kare başına: ışık renkleri + gökyüzü + titreşen ışıklar + dönen çiçek/platform)
# ----------------------------------------------------------------------------
POOL = 64                                   # düşen taç yaprak havuzu
BANDS = 4                                   # sabit katman ışığı kare başına 1/4 şeritle yenilenir (akıcılık için)


class Scene:
    dim = 1.0

    def __init__(self, C, R, seed, t0, day_len, foto, year, sira="", kiss_now=False):
        self.rng = np.random.default_rng()
        self.world, self.platform = make_world(np.random.default_rng(9)), make_platform(np.random.default_rng(5))
        self.foto, self.year, self.G, self.day_len, self.hide_plant = foto, year, t0, day_len, False
        self.ax = Actors(np.random.default_rng(4), _CAM_XZ, sira, kiss_now)
        self.layout(C, R)
        self.new_plant(seed)

    def layout(self, C, R):
        self.C, self.R, self.cam = C, R, Cam(C, R)
        self.room = Room(self.cam, self.world, self.foto, self.year)
        self.cache, self.band = None, 0

    def new_plant(self, seed=None):
        self.plant = Plant(int(self.rng.integers(1, 10 ** 6)) if seed is None else seed)
        cl = Cloud.join(self.rng, self.plant.cloud, self.platform)
        cl.add(np.zeros((POOL, 3)), [200, 150, 200], nrm=[0, 1, 0], tb=1e9, kind=KIND_PETAL, gloss=0.2, emit=0.1)   # yaprak havuzu
        main = cl.pack()
        self.pool0 = len(main["P"]) - POOL
        self.n_plant = len(self.plant.cloud.pack()["P"])                  # ilk n_plant nokta bitki (ardından platform)
        self.x0 = len(main["P"])                                           # hediye kapakları + karakterler bunun ardından gelir
        self.A = {k: np.concatenate([main[k], self.ax.packed[k]]).astype(np.float32) for k in main}      # float32: daha hızlı
        self.ax.dirty = True
        self.T, self.fade, self.pet, self.pet_acc = 0.0, 1.0, [], 0.0
        self.cycle = self.plant.t_grow + HOLD_TIME

    def update(self, dt, yaw):
        self.G += dt
        self.T += dt
        left = self.cycle - self.T
        self.fade = float(np.clip(left / FADE_TIME, 0, 1))
        if left <= 0:
            return self.new_plant()
        pl = self.plant
        if self.T > pl.t_grow - 1.0:                                       # olgun çiçekten taç yaprak dökülür
            self.pet_acc += dt * 2.8
            while self.pet_acc >= 1.0 and len(self.pet) < POOL:
                self.pet_acc -= 1.0
                i = int(self.rng.integers(pl.fl_n))
                a = rot_y(pl.fl_anchor[i], yaw) * PLANT_S
                self.pet.append([a[0], a[1] - 0.02, a[2], self.rng.normal() * 0.04, -self.rng.uniform(0.18, 0.32),
                                 self.rng.normal() * 0.04, i, 1.0, self.rng.uniform(0, TAU)])
        for q in self.pet:
            q[8] += dt * 3.0
            if q[1] > 0.03:
                q[0] += (q[3] + 0.05 * math.sin(q[8])) * dt
                q[1] = max(q[1] + q[4] * dt, 0.03)
                q[2] += (q[5] + 0.05 * math.cos(q[8])) * dt
            else:
                q[7] -= dt * 0.7
        self.pet = [q for q in self.pet if q[7] > 0]
        A, p0 = self.A, self.pool0
        A["tb"][p0:p0 + POOL] = 1e9                                       # havuzu güncelle
        for k, q in enumerate(self.pet):
            A["P"][p0 + k], A["tb"][p0 + k], A["shade"][p0 + k] = q[:3], -10.0, min(q[7], 1.0) * 1.1
            A["col"][p0 + k] = pl.fl_color[int(q[6])] * 0.5 + 0.5
        self.ax.update(dt, A, self.x0)

    # ---- kare ------------------------------------------------------------------------------------
    def render(self, yaw):
        """-> (R*C, 3) uint8 görüntü, çizilen dinamik nokta sayısı.
        Sabit katman önbellekte tutulur; her karede yalnızca bir şeridi yenilenir. Gökyüzü, titreşen ışıklar
        ve çiçek/platform her karede yalnızca kendi hücrelerinde hesaplanıp renklendirilir."""
        G, room, R, C, dim = self.G, self.room, self.R, self.C, self.dim
        p = (G % self.day_len) / self.day_len
        d = float(smooth((p - 0.38) / 0.44) * (1 - smooth((p - 0.9) / 0.1)))
        self.phase, self.dawn = p, d
        cols = light_colors(G, d, p)
        amb = lerp(np.array([0.11, 0.13, 0.24]), np.array([0.22, 0.17, 0.17]), d).astype(np.float32)
        todo = range(BANDS) if self.cache is None else [self.band]
        if self.cache is None:
            self.cache = np.zeros((R * C, 3), np.uint8)
        self.band = (self.band + 1) % BANDS
        for k in todo:
            sl = slice(k * R // BANDS * C, (k + 1) * R // BANDS * C)
            self.cache[sl] = grade(room.base(cols, amb, sl), room.vig[sl], dim)
        out = self.cache.copy()
        gi = room.gi                                                       # pencere: gökyüzü
        out[gi] = grade(room.sky(G, d, p) * 1.15, room.vig[gi], dim)
        tc = room.tw_cell                                                  # titreşen ışıklar (ağaç, alev, mühür)
        lin = room.base(cols, amb, tc) + room.tw_col * (1 - room.tw_a + room.tw_a * (0.5 + 0.5 * np.sin(room.tw_f * G + room.tw_p)))[:, None]
        out[tc] = grade(lin, room.vig[tc], dim)
        return out, self.dynamic(out, cols, amb, d, yaw)

    def dynamic(self, out, cols, amb, d, yaw):
        """Büyüyen bitki, dönen platform ve düşen yapraklar: konum -> z-buffer -> ışıklandırma."""
        A, T, room, cam, R, C = self.A, self.T, self.room, self.cam, self.R, self.C
        cols = np.asarray(cols, np.float32)
        age = np.float32(T) - A["tb"]
        ids = np.flatnonzero(age >= 0.0)
        if self.hide_plant:                                                # C tuşu: bitki ve düşen yapraklar gizli, oda görünür
            ids = ids[(ids >= self.n_plant) & ((ids < self.pool0) | (ids >= self.pool0 + POOL))]
        a, bd = age[ids], A["bd"][ids]
        sc = np.where(bd > 0, smooth(a / np.maximum(bd, 1e-6)), 1.0)
        pos = A["P"][ids] + A["off"][ids] * sc[:, None]
        sw = 0.05 * np.clip(pos[:, 1] / self.plant.H, 0, 1.2) ** 1.5 * A["wnd"][ids]          # rüzgârda hafif sallanma
        pos[:, 0] += sw * np.sin(T * 0.9 + pos[:, 1] * 1.2)
        pos[:, 2] += sw * 0.7 * np.cos(T * 0.75 + pos[:, 1] + 1.0)
        pos[ids < self.n_plant] *= PLANT_S                                 # çiçeği küçült (platform aynı kalır)
        rot = A["rot"][ids] == 1
        pw = np.where(rot[:, None], rot_y(pos, yaw), pos)
        cf, rf, Zc = cam.project(pw)
        cand = np.flatnonzero(Zc > 1.0)
        cells, wi = zpick(np.floor(cf[cand]).astype(np.int64), np.floor(rf[cand]).astype(np.int64), Zc[cand], R, C, limit=room.t.ravel())
        if len(cells) == 0:
            return 0
        used = np.zeros(len(cand), bool)                                   # 2x2 sprite: aynı nokta birkaç hücreyi kaplar,
        used[wi] = True                                                    # ışığı yalnız benzersiz noktalar için hesapla
        ui = np.flatnonzero(used)
        back = np.zeros(len(cand), np.int64)
        back[ui] = np.arange(len(ui))
        p = cand[ui]
        g = ids[p]
        ps, rs, kind = pw[p].astype(np.float32), rot[p], A["kind"][g]
        ns = np.where(rs[:, None], rot_y(A["nrm"][g], yaw), A["nrm"][g]).astype(np.float32)
        shd = A["shade"][g].copy()
        plant_pt = rot & (A["kind"][ids] <= 1)
        if plant_pt.any():                                                 # çiçeğin platforma düşen gölgesi
            dk = unit(LIGHT_POS[0] - np.array([0.0, 1.5, 0.0]))
            Pq = pw[plant_pt][::3]
            sp = Pq[:, [0, 2]] - dk[[0, 2]] * (Pq[:, 1] / dk[1])[:, None]
            H2, _, _ = np.histogram2d(sp[:, 0], sp[:, 1], bins=34, range=[[-1.7, 1.7], [-1.7, 1.7]])
            P2 = np.pad(H2, 1)                                             # 3x3 yumuşatma
            H2 = (P2[:-2, :-2] + 2 * P2[:-2, 1:-1] + P2[:-2, 2:] + 2 * (P2[1:-1, :-2] + 2 * P2[1:-1, 1:-1] + P2[1:-1, 2:]) + P2[2:, :-2] + 2 * P2[2:, 1:-1] + P2[2:, 2:]) / 16
            occ = np.clip(H2[np.clip(((ps[:, 0] + 1.7) / 3.4 * 34).astype(int), 0, 33), np.clip(((ps[:, 2] + 1.7) / 3.4 * 34).astype(int), 0, 33)] * 3.0, 0, 1)
            shd = np.where(rs & (kind == KIND_SOLID) & (np.abs(ps[:, 1]) < 0.05), shd * (1 - 0.55 * occ), shd)
        diff = np.empty((len(ps), 3), np.float32)
        diff[:] = amb
        spec = np.zeros_like(diff)
        view = cam.pos.astype(np.float32) - ps
        view /= np.linalg.norm(view, axis=1, keepdims=True) + 1e-6
        gl = A["gloss"][g]
        shiny = np.flatnonzero(gl > 0.02)                                  # parlama yalnız parlak yüzeylerde
        for i in range(N_LIGHT):
            dv = LIGHT_POS[i] - ps
            dist2 = np.einsum("ij,ij->i", dv, dv) + 1e-6
            l = dv / np.sqrt(dist2)[:, None]
            ndl = np.einsum("ij,ij->i", ns, l)
            att = 1.0 / (1.0 + dist2 / LIGHT_RAD2[i])
            diff += (np.minimum(np.maximum((ndl + 0.35) * (1 / 1.35), 0.0), 1.0) * att)[:, None] * cols[i]
            if i in (4, 5) or len(shiny) == 0:                            # uzak dolgu ışıklarında parlama yok
                continue
            h = l[shiny] + view[shiny]
            h /= np.linalg.norm(h, axis=1, keepdims=True) + 1e-6
            x2 = np.clip(np.einsum("ij,ij->i", ns[shiny], h), 0, 1) ** 2
            x4 = x2 * x2
            x8 = x4 * x4
            spec[shiny] += (x8 * x8 * x8 * x4 * att[shiny] * gl[shiny] * (ndl[shiny] > -0.1) * 1.4)[:, None] * cols[i]    # (n·h)^28
        pk = rs & (kind <= 1)                                              # bitkiyi öne çıkaran soğuk-beyaz dolgu ışığı
        dv = np.array([3.0, 3.4, -3.0], np.float32) - ps[pk]
        dist2 = (dv * dv).sum(1) + 1e-6
        wr = np.clip(((ns[pk] * dv / np.sqrt(dist2)[:, None]).sum(1) + 0.3) / 1.3, 0, 1) / (1 + dist2 / 81.0)
        diff[pk] += (wr[:, None] * np.array([1.0, 0.9, 0.95], np.float32) * (0.38 - 0.06 * d))
        twa = A["twa"][g]
        tw = 1.0 - twa + twa * (0.5 + 0.5 * np.sin(A["twf"][g] * T + A["twp"][g]))
        glow_in = np.clip(1.0 - a[p] / 0.5, 0, 1)                          # yeni büyüyen uçlar parlak açık yeşil
        mix = np.where(kind == 0, 0.7 * glow_in, np.where(kind == 1, 0.5 * (1 - sc[p]), 0.0))
        boost = 1.0 + np.where(kind == 0, glow_in, np.where(kind == 1, 0.7 * (1 - sc[p]), 0.0))
        fade = np.where((kind <= 1) | (kind == KIND_PETAL), self.fade, 1.0)
        alb = A["col"][g] * (1 - mix[:, None]) + np.array([0.85, 1.0, 0.85], np.float32) * mix[:, None]
        lit = (diff * (shd * boost * tw * fade)[:, None] + (A["emit"][g] * tw)[:, None]) * alb + spec * fade[:, None]
        cells, lit = fill_holes(cells, lit.astype(np.float32)[back[wi]], Zc[cand[wi]], room.t, R, C)
        out[cells] = grade(lit, room.vig[cells], self.dim)
        return len(cells)


# ----------------------------------------------------------------------------
# UYGULAMA  (pencere, fare, mektuplar, kayıt)
# ----------------------------------------------------------------------------
def wrap_text(text, font, width):
    lines, cur = [], ""
    for word in text.split():
        t = (cur + " " + word).strip()
        if font.size(t)[0] <= width:
            cur = t
        else:
            lines.append(cur)
            cur = word
    return lines + [cur]


def dot_tile(d):
    """Her hücrenin ekrandaki d×d'lik LED noktası."""
    if d <= 1:
        return np.ones((1, 1))
    if d == 2:                                                       # 2 px'te yuvarlak çizilemez: ince ızgara
        return np.array([[1.0, 0.72], [0.72, 0.52]])
    c = (d - 1) / 2.0
    yy, xx = np.mgrid[0:d, 0:d]
    return 0.16 + 0.84 * np.clip((0.5 * d - np.hypot(xx - c, yy - c)) / (0.2 * d + 0.5), 0, 1) ** 0.8


class App:
    def __init__(self, args):
        pygame.init()
        pygame.display.set_caption("Noel Çiçeği")
        self.args, self.dot, self.noktali = args, max(1, args.dot), args.noktali
        if ANDROID:                                                        # telefon: tam ekran, ~360 hücre genişlik, 30 fps sınırı, yazı yok
            self.screen = pygame.display.set_mode((0, 0), pygame.FULLSCREEN)
            self.dot, args.fps = max(3, round(self.screen.get_width() / ANDROID_CELLS)), min(args.fps, 30)
        else:
            dw, dh = pygame.display.get_desktop_sizes()[0]                 # küçük ekranda pencere taşmasın (taşarsa işletim sistemi küçültür, ızgara kayar)
            if not (args.snap or args.kaydet):
                args.w, args.h = (min(args.w, int(dw * 0.96)) // self.dot * self.dot, min(args.h, int(dh * 0.88)) // self.dot * self.dot)
            self.screen = pygame.display.set_mode((args.w, args.h), pygame.RESIZABLE)
        self.font = self.make_font("consolas,dejavusansmono,couriernew,liberationmono,menlo,monospace", 13)
        self.scene, self.yaw, self.rot_speed, self.clock = None, 0.6, ROT_SPEED, pygame.time.Clock()
        self.paused, self.show_hud, self.fullscreen, self.dragging, self.moved = False, not ANDROID, False, False, 0
        self.frame, self.pts, self.ms, self.slow = 0, 0, 16.0, 0
        self.note, self.note_age, self.hover, self.fonts = None, 0.0, None, {}
        self.hover_morse = False
        self.morse_on, self.morse_a, self.glyphs = args.mors, 1.0 if args.mors else 0.0, {}
        lt = time.localtime()
        yeni_yil = lt.tm_year + 1 if lt.tm_mon >= 7 else lt.tm_year                  # yılın ikinci yarısında gelecek yıl, ocakta içinde olduğumuz yıl
        self.notes = [n.format(yil=yeni_yil) for n in NOTLAR]
        self.rebuild(args.seed)
        if args.mektup:
            self.open_letter(args.mektup - 1)
            self.note_age = 3.0
        self.scene.hide_plant = args.ciceksiz
        for i in args.hediye:
            self.scene.ax.toggle(i - 1)

    def rebuild(self, seed=None):
        W, H = self.screen.get_size()
        d = self.dot
        C, R = max(80, W // d), max(50, H // d)
        self.ox, self.oy, self.size = (W - C * d) // 2, (H - R * d) // 2, (C, R)
        g = (np.tile(dot_tile(d), (R, C)) * 255).astype(np.uint8)
        self.mask = pygame.surfarray.make_surface(np.repeat(g.T[:, :, None], 3, 2)) if d > 1 and self.noktali else None
        t0 = time.time()
        if self.scene is None:
            self.scene = Scene(C, R, seed, self.args.t0, self.args.gun, self.args.foto, self.args.yil, self.args.sira, self.args.opus)
        else:
            self.scene.layout(C, R)
        self.scene.dim = (1.2 if d <= 2 else 1.0 + 0.05 * (d - 1)) if self.noktali else 0.8   # nokta maskesi ışığı kısar; düz görüntüde gerek yok
        cf, rf, Zc = self.scene.cam.project(LETTER_WORLD)                  # mektupların ekrandaki yeri (tıklama için)
        self.letters = [(self.ox + (c + 0.5) * d, self.oy + (r + 0.5) * d, 0.2 * self.scene.cam.K / z * d) for c, r, z in zip(cf, rf, Zc)]
        cf, rf, Zc = self.scene.cam.project(HOOK_POS[None] + np.array([[0.0, 0.03, 0.0]]))   # sol duvardaki kanca (tıklama alanı)
        self.morse_btn = (self.ox + (cf[0] + 0.5) * d, self.oy + (rf[0] + 0.5) * d, max(48.0 if ANDROID else 16.0, 0.09 * self.scene.cam.K / Zc[0] * d))
        cam = self.scene.cam                                               # hediye kutularının ekrandaki yeri
        cf, rf, Zc = cam.project(np.array([[g[0], FLOOR_Y + g[3] / 2, g[1]] for g in GIFTS]))
        self.gifts = [(self.ox + (c + 0.5) * d, self.oy + (r + 0.5) * d, 0.55 * max(g[2:5]) * cam.K / z * d, z)
                      for c, r, z, g in zip(cf, rf, Zc, GIFTS)]
        print(f"oda pişirildi: {C}x{R} hücre, hücre {d}px, {time.time() - t0:.1f} sn")

    # ---- çizim -----------------------------------------------------------------------------------
    def draw(self):
        arr, self.pts = self.scene.render(self.yaw)
        C, R = self.size
        d = self.dot
        arr = arr.reshape(R, C, 3)
        if not self.noktali:                                             # hafif keskinleştirme (unsharp): büyütmenin yumuşattığı kenarları geri getirir
            v = arr.astype(np.int16)
            c = v[1:-1, 1:-1]
            blur = (v[:-2, 1:-1] + v[2:, 1:-1] + v[1:-1, :-2] + v[1:-1, 2:] + 4 * c) >> 3
            arr[1:-1, 1:-1] = np.clip(c + (c - blur) * 2, 0, 255)
        big = pygame.image.frombuffer(arr.tobytes(), (C, R), "RGB").copy()
        r4, c4 = R // 4, C // 4                                          # parlayan ışıklar için ışık taşması (bloom): hücre çözünürlüğünde eklenir (ucuz)
        q = (arr[0:r4 * 4:4, 0:c4 * 4:4].astype(np.uint16) + arr[2:r4 * 4:4, 2:c4 * 4:4] + arr[0:r4 * 4:4, 2:c4 * 4:4] + arr[2:r4 * 4:4, 0:c4 * 4:4]) / 4.0
        glow = pygame.image.frombuffer(np.clip((q - 150.0) * 0.6, 0, 255).astype(np.uint8).tobytes(), (c4, r4), "RGB")
        big.blit(pygame.transform.smoothscale(glow, (C, R)), (0, 0), special_flags=pygame.BLEND_RGB_ADD)
        if d > 1 and self.noktali:
            big = pygame.transform.scale(big, (C * d, R * d))
            big.blit(self.mask, (0, 0), special_flags=pygame.BLEND_RGB_MULT)
        elif d > 1:
            big = pygame.transform.smoothscale(big, (C * d, R * d))              # düz görüntü: pürüzsüz büyütme
        self.screen.fill((0, 0, 0))
        self.screen.blit(big, (self.ox, self.oy))
        self.draw_morse()
        if self.note is not None:
            self.draw_note()
        if self.show_hud:
            self.hud()

    def draw_morse(self):
        """Mors çevirisi: kancaya tıklayınca ekranın ortasında, temaya uygun (kadife + altın) bir levha olarak açılır."""
        if self.morse_a < 0.02:
            return
        H, W = self.screen.get_height(), self.screen.get_width()
        fs = max(16, H // 34)
        if ("panel", fs) not in self.glyphs:
            serif = self.font_for(int(fs * 1.9), True)
            letter = self.make_font("georgia,palatino,dejavuserif,liberationserif,timesnewroman", int(fs * 1.25), True)
            rows = []
            for word in ("SENİ", "SEVİYORUM"):
                cols = [(letter.render(c, True, (255, 226, 150)), self.morse_glyph(MORSE[c], fs)) for c in word]
                gap = int(fs * 0.9)
                w = sum(max(a.get_width(), b.get_width()) + gap for a, b in cols) - gap
                row = pygame.Surface((w, letter.get_height() + cols[0][1].get_height() + 6), pygame.SRCALPHA)
                x = 0
                for a, b in cols:
                    cw = max(a.get_width(), b.get_width())
                    row.blit(a, (x + (cw - a.get_width()) // 2, 0))
                    row.blit(b, (x + (cw - b.get_width()) // 2, letter.get_height() + 6))
                    x += cw + gap
                rows.append(row)
            title = serif.render("Seni Seviyorum", True, (255, 226, 150))
            sub = self.make_font("georgia,palatino,dejavuserif,liberationserif,timesnewroman", int(fs * 0.9), True).render("mors alfabesiyle", True, (214, 170, 112))
            pw = max(title.get_width(), *(r.get_width() for r in rows)) + int(fs * 4)
            ph = title.get_height() + sub.get_height() + sum(r.get_height() for r in rows) + int(fs * 6.2)
            s = pygame.Surface((pw, ph), pygame.SRCALPHA)
            pygame.draw.rect(s, (44, 14, 24, 240), s.get_rect(), border_radius=14)                        # kadife (perde kırmızısı)
            for k, (inset, col, wd) in enumerate(((3, (214, 170, 84), 2), (9, (160, 120, 60), 1))):        # çift altın çerçeve
                pygame.draw.rect(s, col, s.get_rect().inflate(-2 * inset, -2 * inset), wd, border_radius=12 - k * 3)
            for cx, cy in ((16, 16), (pw - 17, 16), (16, ph - 17), (pw - 17, ph - 17)):                    # köşe süsleri
                pygame.draw.circle(s, (230, 190, 100), (cx, cy), 4)
                pygame.draw.circle(s, (44, 14, 24), (cx, cy), 2)
            y = int(fs * 1.2)
            s.blit(title, ((pw - title.get_width()) // 2, y))
            y += title.get_height()
            s.blit(sub, ((pw - sub.get_width()) // 2, y))
            y += sub.get_height() + int(fs * 1.0)
            for r in rows:
                s.blit(r, ((pw - r.get_width()) // 2, y))
                y += r.get_height() + int(fs * 1.1)
            self.glyphs[("panel", fs)] = s
        s = self.glyphs[("panel", fs)]
        e = float(smooth(self.morse_a))
        veil = pygame.Surface((W, H), pygame.SRCALPHA)
        veil.fill((8, 4, 12, int(120 * e)))
        self.screen.blit(veil, (0, 0))
        card = pygame.transform.smoothscale(s, (max(8, int(s.get_width() * (0.85 + 0.15 * e))), max(8, int(s.get_height() * (0.85 + 0.15 * e))))) if e < 0.99 else s
        card.set_alpha(int(255 * e))
        self.screen.blit(card, ((W - card.get_width()) // 2, (H - card.get_height()) // 2))

    @staticmethod
    def morse_glyph(code, fs):
        """Mors işareti: nokta = yuvarlak, çizgi = yuvarlak uçlu çubuk (yazı tipinden bağımsız, her ekranda net)."""
        r, dw, g = max(3, int(fs * 0.17)), int(fs * 0.95), int(fs * 0.38)
        w = sum(2 * r if m == "." else dw for m in code) + g * (len(code) - 1)
        s = pygame.Surface((w, 2 * r + 2), pygame.SRCALPHA)
        x = 0
        for m in code:
            if m == ".":
                pygame.draw.circle(s, (240, 214, 170), (x + r, r + 1), r)
                x += 2 * r + g
            else:
                pygame.draw.rect(s, (240, 214, 170), (x, 1, dw, 2 * r), border_radius=r)
                x += dw + g
        return s

    def morse_at(self, pos):
        x, y, r = self.morse_btn
        return (pos[0] - x) ** 2 + (pos[1] - y) ** 2 < (1.25 * r) ** 2

    @staticmethod
    def make_font(names, size, italic=False):
        """Sistem yazı tipi; bulunamazsa (Android'de olmaz) pygame'in kendi yazı tipi."""
        try:
            f = pygame.font.SysFont(names, size, italic=italic)
        except Exception:
            f = pygame.font.Font(None, size + 6)
            f.set_italic(italic)
        return f

    def font_for(self, size, italic=False):
        key = (size, italic)
        if key not in self.fonts:
            self.fonts[key] = self.make_font("georgia,palatino,dejavuserif,liberationserif,timesnewroman", size, italic)
        return self.fonts[key]

    def draw_note(self):
        """Tıklanan mektup: zarfın yerinden büyüyerek açılan kağıt; not daktilo gibi yazılır."""
        W, H = self.screen.get_size()
        e = float(smooth(self.note_age / 0.55))
        veil = pygame.Surface((W, H))
        veil.set_alpha(int(175 * e))
        self.screen.blit(veil, (0, 0))
        cw, ch = min(int(W * 0.5), 700), min(int(H * 0.74), 580)
        card = pygame.Surface((cw, ch))
        card.fill((243, 231, 202))
        for y in range(70, ch - 30, 5):                                  # hafif kağıt çizgileri
            pygame.draw.line(card, (232, 218, 186), (26, y), (cw - 26, y))
        pygame.draw.rect(card, (176, 128, 62), (0, 0, cw, ch), 6)
        pygame.draw.rect(card, (212, 170, 96), (11, 11, cw - 22, ch - 22), 2)
        i = self.note
        ft, fb = self.font_for(max(20, ch // 16), True), self.font_for(max(18, ch // 20))
        card.blit(ft.render(f"Leylim'e  ·  {i + 1}/{len(self.notes)}", True, (150, 36, 52)), (34, 26))
        lines = wrap_text(self.notes[i], fb, cw - 76)
        left, y = int(max(0.0, self.note_age - 0.6) * 55), 82                 # daktilo efekti
        for ln in lines:
            if left <= 0:
                break
            card.blit(fb.render(ln[:left], True, (58, 40, 36)), (38, y))
            left, y = left - len(ln) - 1, y + int(fb.get_height() * 1.35)
        card.blit(self.font_for(max(15, ch // 28), True).render("kapatmak için tıkla", True, (150, 120, 90)), (34, ch - 46))
        pygame.draw.circle(card, (190, 28, 44), (cw - 52, ch - 44), 17)      # kırmızı mühür
        pygame.draw.circle(card, (220, 70, 80), (cw - 57, ch - 49), 5)
        if e < 1.0:                                                      # zarftan merkeze büyür
            sx, sy, _ = self.letters[i]
            card = pygame.transform.smoothscale(card, (max(8, int(cw * e)), max(8, int(ch * e))))
            cx, cy = sx + (W / 2 - sx) * e, sy + (H / 2 - sy) * e
        else:
            cx, cy = W / 2, H / 2
        self.screen.blit(card, (cx - card.get_width() / 2, cy - card.get_height() / 2))

    def hud(self):
        W, H = self.screen.get_size()
        sc = self.scene
        zone = "GECE" if sc.dawn < 0.25 else ("ŞAFAK" if sc.dawn < 0.8 else "SABAH")
        a = self.font.render(f"çözünürlük {self.dot}px · {self.clock.get_fps():3.0f} fps · çiçek {sc.T:5.1f}s · {zone} {sc.phase * 100:3.0f}%", True, (150, 150, 150))
        b = self.font.render("MEKTUP VE HEDİYELERE TIKLA · SOL DUVARDA BİR KANCA VAR · SÜRÜKLE: DÖNDÜR · BOŞLUK: YENİ ÇİÇEK · H: YAZILARI GİZLE", True, (120, 120, 120))
        pygame.draw.rect(self.screen, (0, 0, 0), (0, H - 20, W, 20))
        self.screen.blit(a, (10, H - 18))
        self.screen.blit(b, (W - b.get_width() - 10, H - 18))

    # ---- girdi -----------------------------------------------------------------------------------
    def letter_at(self, pos):
        for i, (x, y, r) in enumerate(self.letters):
            if (pos[0] - x) ** 2 + (pos[1] - y) ** 2 < (1.3 * r) ** 2:
                return i
        return None

    def gift_at(self, pos):
        hits = [(z, i) for i, (x, y, r, z) in enumerate(self.gifts) if (pos[0] - x) ** 2 + (pos[1] - y) ** 2 < r * r]
        return min(hits)[1] if hits else None                              # üst üste binenlerde kameraya en yakın

    def open_letter(self, i):
        self.note, self.note_age = i, 0.0

    def handle(self, ev):
        if ev.type == pygame.QUIT:
            return False
        if ev.type == pygame.KEYDOWN:
            k = ev.key
            back = k in (pygame.K_ESCAPE, getattr(pygame, "K_AC_BACK", -1))        # Android geri tuşu = ESC
            if back and (self.note is not None or self.morse_on):
                self.note, self.morse_on = None, False
            elif back or k == pygame.K_q:
                return False
            elif k == pygame.K_SPACE:
                self.scene.new_plant()
            elif k == pygame.K_p:
                self.paused = not self.paused
            elif k == pygame.K_h:
                self.show_hud = not self.show_hud
            elif k == pygame.K_c:
                self.scene.hide_plant = not self.scene.hide_plant
            elif k == pygame.K_n:
                self.scene.G = 0.0
            elif k in (pygame.K_LEFT, pygame.K_RIGHT):
                self.rot_speed += 0.1 if k == pygame.K_RIGHT else -0.1
            elif k == pygame.K_s:
                name = time.strftime("cicek_%H%M%S.png")
                pygame.image.save(self.screen, name)
                print("Kaydedildi:", name)
            elif k == pygame.K_F11:
                self.fullscreen = not self.fullscreen
                self.screen = pygame.display.set_mode((0, 0) if self.fullscreen else (self.args.w, self.args.h),
                                                      pygame.FULLSCREEN if self.fullscreen else pygame.RESIZABLE)
                self.rebuild()
        elif ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 1:
            self.dragging, self.moved = self.note is None, 0
        elif ev.type == pygame.MOUSEMOTION:
            if self.dragging:
                self.yaw += ev.rel[0] * 0.01
                self.moved += abs(ev.rel[0]) + abs(ev.rel[1])
            self.update_cursor(ev.pos)
        elif ev.type == pygame.MOUSEBUTTONUP and ev.button == 1:
            if self.note is not None:
                if self.note_age > 0.3:
                    self.note = None                                     # açık mektup: tıkla -> kapat
            elif self.morse_on and self.morse_a > 0.4:
                self.morse_on = False                                        # açık levha: tıkla -> kapat
            elif self.moved < 5:
                hit, gift = self.letter_at(ev.pos), self.gift_at(ev.pos)
                if self.morse_at(ev.pos):
                    self.morse_on = not self.morse_on                           # mors çevirisini göster / gizle
                elif hit is not None:
                    self.open_letter(hit)
                elif gift is not None:
                    self.scene.ax.toggle(gift)                                # hediye: kapağı aç / kapat
                else:
                    self.scene.new_plant()
            self.dragging = False
        elif ev.type == pygame.VIDEORESIZE:
            self.screen = pygame.display.get_surface()
            self.rebuild()
        return True

    def update_cursor(self, pos):
        self.hover_morse = self.morse_at(pos)
        hover = self.note is None and (self.letter_at(pos) is not None or self.gift_at(pos) is not None or self.hover_morse)
        if hover != self.hover:
            self.hover = hover
            try:
                pygame.mouse.set_cursor(pygame.SYSTEM_CURSOR_HAND if hover else pygame.SYSTEM_CURSOR_ARROW)
            except pygame.error:
                pass

    # ---- döngü -----------------------------------------------------------------------------------
    def step(self, dt):
        if self.note is not None:
            self.note_age += dt
        self.morse_a += ((1.0 if self.morse_on else 0.0) - self.morse_a) * min(1.0, 7 * dt)
        if not self.paused:
            if not self.dragging:
                self.yaw += self.rot_speed * dt
            self.scene.update(dt, self.yaw)
        self.frame += 1

    def auto_quality(self):
        """Kare süresi uzun süre 40 ms'yi (25 fps) aşarsa noktayı bir piksel büyüt (kasmayı önler)."""
        self.slow = self.slow + 1 if self.ms > 40.0 else 0
        if self.slow > 40 and self.dot < 6 and getattr(self.args, "oto", False):
            self.dot, self.slow = self.dot + 1, 0
            print(f"yavaş ({self.ms:.0f} ms/kare) -> nokta {self.dot}px")
            self.rebuild()

    def run(self):
        running = True
        try:
            import android                                                 # python-for-android: uygulama arka plana gidince bekle
        except ImportError:
            android = None
        while running:
            if android and android.check_pause():
                android.wait_for_resume()
            dt = min(self.clock.tick(self.args.fps) / 1000.0, 0.1)
            for ev in pygame.event.get():
                running = self.handle(ev) and running
            t0 = time.perf_counter()
            self.step(dt)
            self.draw()
            pygame.display.flip()
            self.ms = 0.9 * self.ms + 0.1 * (time.perf_counter() - t0) * 1000.0
            self.auto_quality()
        pygame.quit()

    def run_snap(self, times):
        dt, todo = 1.0 / self.args.fps, sorted(times)
        while todo:
            self.step(dt)
            self.draw()
            if self.scene.T >= todo[0]:
                name = f"snap_{todo[0]:05.1f}.png"
                pygame.image.save(self.screen, name)
                print("kaydedildi", name, "nokta:", self.pts, "gece/şafak:", round(self.scene.phase, 2))
                todo.pop(0)
        pygame.quit()

    def run_record(self, path, seconds):
        try:
            import imageio.v2 as imageio
        except ImportError:
            print("Video için:  pip install imageio imageio-ffmpeg")
            return
        dt, n = 1.0 / self.args.fps, int(seconds * self.args.fps)
        with imageio.get_writer(path, fps=self.args.fps, codec="libx264", quality=8, macro_block_size=2) as wr:
            for i in range(n):
                for ev in pygame.event.get():
                    if ev.type == pygame.QUIT:
                        return
                self.step(dt)
                self.draw()
                pygame.display.flip()
                wr.append_data(np.transpose(pygame.surfarray.array3d(self.screen), (1, 0, 2)))
                if i % self.args.fps == 0:
                    print(f"\rKayıt: {i // self.args.fps}/{int(seconds)} sn", end="", flush=True)
        print("\nBitti:", path)
        pygame.quit()


def main():
    ap = argparse.ArgumentParser(description="Noel çiçeği v4 — ince nokta (dot-matrix) 3B animasyon")
    ap.add_argument("--w", type=int, default=WIN_W)
    ap.add_argument("--h", type=int, default=WIN_H)
    ap.add_argument("--dot", type=int, default=DOT, help="iç çözünürlük: hücre başına px (2 en keskin, 3 varsayılan, 4-5 daha hızlı)")
    ap.add_argument("--noktali", action="store_true", help="eski LED-nokta görünümü (3 px varsayılan olur)")
    ap.add_argument("--foto", help="tablo için kendi fotoğrafın (jpg/png)")
    ap.add_argument("--fps", type=int, default=FPS, help="en fazla kare/sn (monitörün Hz değerine göre 120/144 yapabilirsin)")
    ap.add_argument("--seed", type=int, help="aynı çiçeği tekrar üret")
    ap.add_argument("--gun", type=float, default=DAY_LEN, help="gecenin şafağa dönüş süresi (sn)")
    ap.add_argument("--t0", type=float, default=0.0, help="gökyüzü saatini şu saniyeden başlat")
    ap.add_argument("--mors", action="store_true", help="test: mors çevirisi açık başla (kitaplığın yanındaki MORS düğmesi)")
    ap.add_argument("--ciceksiz", action="store_true", help="çiçek gizli başla (C tuşuyla açılır/kapanır)")
    ap.add_argument("--yil", type=int, default=time.localtime().tm_year, help="takvim yılı (31 Ekim'in gününü belirler)")
    ap.add_argument("--oto", action="store_true", help="yavaşlayınca noktayı kendiliğinden büyüt (varsayılan: kapalı, nokta sabit kalır)")
    ap.add_argument("--sabit", action="store_true", help=argparse.SUPPRESS)
    ap.add_argument("--mektup", type=int, default=0, help="test: şu numaralı mektubu açık başlat (1-5)")
    ap.add_argument("--hediye", type=int, nargs="*", default=[], help="test: şu numaralı hediyeleri açık başlat (1-5)")
    ap.add_argument("--opus", action="store_true", help="test: çocuklar hemen öpüşsün")
    ap.add_argument("--sira", default="", help="test: hediye sırası, ör. cocuk,foto,kalp,ayi")
    ap.add_argument("--kaydet", metavar="DOSYA.mp4", help="videoya kaydet")
    ap.add_argument("--sure", type=float, default=30.0, help="video süresi (sn)")
    ap.add_argument("--snap", help="test: virgülle ayrılmış saniyelerde PNG al")
    args = ap.parse_args([] if ANDROID else None)
    app = App(args)
    if args.snap:
        app.run_snap([float(s) for s in args.snap.split(",")])
    elif args.kaydet:
        app.run_record(args.kaydet, args.sure)
    else:
        app.run()


if __name__ == "__main__":
    main()
