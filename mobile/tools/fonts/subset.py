"""Google Sans-тан тек керек әріптерді қалдырады (латын, кирилл, қазақ, тыныс белгілері): 2 МБ → ~100 КБ.
Қолдануы: python subset.py <node_modules/@expo-google-fonts/google-sans бумасы> assets/fonts   (fonttools керек)"""
import glob
import os
import sys

from fontTools import subset
from fontTools.ttLib import TTFont


def fit_box(path):
    """Қаріптің жалпы шегі (head) жол биіктігіне (hhea) теңестіріледі.

    Google Sans-та бұл шек 1,46 / −0,99 em: Android сонша бос орын қосып, жазуды жолақтың ортасынан жоғары
    ығыстырады, ал тар жолақта үстін қиып тастайды. Әріптердің өз пішіні өзгермейді."""
    f = TTFont(path, recalcBBoxes=False)
    f['head'].yMax, f['head'].yMin = f['hhea'].ascent, f['hhea'].descent
    f.save(path)


UNICODES = ('U+0020-007E,U+00A0-024F,U+0259,U+02BB-02BC,U+02C6-02DD,U+0300-0304,U+0306-0308,U+030A-030C,U+0327-0328,'
            'U+0400-052F,U+1E00-1EFF,U+2000-206F,U+2070-209F,U+20A0-20C0,U+2100-214F,U+2190-2199,U+2200-22FF,U+25A0-25FF,U+2713-2717,U+FEFF,U+FFFD')
for weight in ('400Regular', '500Medium', '600SemiBold', '700Bold'):
    src = glob.glob(os.path.join(sys.argv[1], weight, '*.ttf'))[0]
    out = os.path.join(sys.argv[2], f'GoogleSans_{weight}.ttf')
    subset.main([src, f'--unicodes={UNICODES}', '--layout-features=kern,mark,mkmk,ccmp,locl,liga,calt,tnum,lnum,pnum',
                 '--name-IDs=*', '--notdef-outline', f'--output-file={out}'])
    fit_box(out)
    print(out, os.path.getsize(out) // 1024, 'KB')
