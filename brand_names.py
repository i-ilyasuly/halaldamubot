# -*- coding: utf-8 -*-
"""Мекеме атауын еркін мәтіннен тану (таза модуль): «Баханди қайда?» → «Bahandi»."""
import re

# Кирилл мен латынша жазылған бір атау («баханди», «Bahandi») бірдей кілт береді.
_LATIN = str.maketrans({**dict(zip("абвгғдезийкқлмнңоөпрстуұүфхһцыіэ", "abvggdeziikklmnnooprstuuufhhciie")), "ё": "e", "ж": "j", "ч": "ch", "ш": "sh", "щ": "sh", "ю": "u", "я": "ya", "ә": "a", "ь": "", "ъ": ""})


def _key(s):
    """Салыстыру кілті: қазақша атаулар латынша әр түрлі жазылады («Бижан» — Bizhan, «Балғын» — Balgyn, «Қарқаралы» — Qarqaraly)."""
    return (s or "").lower().translate(_LATIN).replace("zh", "j").replace("y", "i").replace("q", "k")


# Атаудың ішіндегі жалпы сөздер: сұрақта «бургер» болғаны «94:7 BURGER» сұралғанын білдірмейді.
_COMMON = {"burger", "doner", "pizza", "coffee", "kofe", "cafe", "kafe", "halal", "food", "meat", "shop", "market", "restoran", "restaurant",
           "milk", "house", "grill", "kebab", "plov", "sushi", "seasons", "city", "ujik", "shujik", "kalbasa", "kolbasa", "dukeni", "magazin",
           # қалалар: «Maki Maki» Almaty атауындағы қала сұрақтағы қаламен шатаспауы керек
           "almaty", "almati", "astana", "shymkent", "shimkent", "karaganda", "karagandy", "karagandi", "aktobe", "taraz", "pavlodar", "oskemen",
           "semey", "semei", "atyrau", "atirau", "kostanay", "kostanai", "kyzylorda", "kizilorda", "oral", "uralsk", "petropavl", "aktau",
           "turkistan", "turkestan", "kokshetau", "taldykorgan", "taldikorgan", "zhanaozen", "janaozen", "kazakhstan", "kazakstan"}


# Мекеме атауы болып та кездесетін кәдімгі сөздер: «алма халал ма?», «ет қайдан аламын?» сұрағы мекеме туралы емес.
_ORDINARY = set("""
alma alam alan aila asal asem asman ashana ashanasi askan askop aula aymak airan appetit apetit arzan arman ardager bala balalar balausa baraka basta bastau batir
bauirsak baursak bek beles bereke berekeli besbarmaq besbarmak beshbarmak boss burya car caramel karamel class compass compote kompot continent dala dastarhan
dastur degirmen dermen dominant dos dost dostar dostik dina easy ecozere ekler etal etalon every everest fabrika faiz family familk forest fresh friday garden
gourmet granat halik haltau halva happy habibi hassaq instinct iris izum izyum jarkent jaya jailau kanat kavkazskaya koktem kolobok kompotai krendel
kuirdak kukuruza kurmet lavash lavashe lider limon losos lopatka love maida mak maral marmar marzipan mechta meiram meiramhana miko mindal mir molokovo moloko mubarak
muslim muslima myaskom myasnoi myasnaya myaso myasprom nagiz nauat nauriz navro nomad nur nura olive omad orda otan otau otbasi pate palau pampushka ploff plov plushka
premium president pulpy qazan kazan qasyq qazyna qurma kurma qurmet ramazan ramazana real resurs rodina ruta ryad salam salem samarkand sano sapa sapali saule schaste
segodnya servet sever shah shanirak shanyraq shashlik shashlichok shaurma shaverma sheker sherbet simple slang smak smile sochnaya sogim sogym soliha sorpa sorpaline status stolichnaya sulu
summer suiinshi sut suti sybaga sibaga taga tagam tagami tandir tatti tattim tattimo tatli tau tauik tauk tayiba taza tazal telli torpak tort tora trapeza triumf tuzdik ubileinaya
umit urta verde vkusno vkusnaya volinka vostochnaya vostochnii zaman zarechnoe zara zor zhibek jibek jilki siir koi kazi kazakh kazaksha halyal halial eti etteri onimderi onim nan nani
bak bar ber bes bir eki tolik jana jaksi jakin algashki park plaza mall resto kids mama papa dom hleb hlebnii produkti eda domashnee domashnii narodnii zavod agro kaz qaz kz
""".split())
# Жалғыз тұрса кәдімгі сөз («керемет торт», «пахлава халал ма?», «ассаламу алейкум»), ал бірнеше сөзді атаудың ішінде бренд бола алады («Дәмді ет», «Asar dastarhan»).
_ALONE = set("""
abaya abiroi adal adami ademi aisberg alani alar alga algis amanat antiseptik aport asar asik asil assalam assalamu ayat azamat baget bailik baton bauirlar bereket bidai biik bizdi bizdin
bogatir chesnochnaya dami damdi damu dana elita gotovo igilik imperiya jasmin jastik jent jilik kamshat kanagat kartop kasaphana kazina keremet kinza lubimaya madlen mamini marcipan marsipan mirror
nazar nyashki okpeti pahlava patriot patsha pecorino pekorino petrovskoe pishka prestij qulpynai raduga rakmet raqmet rizik sabr sable salamat sapar shattik shipa shukir shukr sirnie sladkaya stolichnii
sweetness tabanan tamasha tanda tandau tobi ujnii vigodno yantarnoe yarko zaitun zali
altin balgin balkaimak banoffi batis daiin delikatesi densaulik ertis oshak sandik takia tamir tari zeitun
""".split()) | {"adal as", "sirnie palochki"}
_COMMON, _ORDINARY, _ALONE = ({_key(w) for w in words} for words in (_COMMON, _ORDINARY, _ALONE))
# «Bahandi-ді», «Лансюда»: атаудан кейін тек жалғау тұра алады.
_ENDING = r"(?:(?:n?[iae]|d[aei]n?|t[aei]n?|n[aei]n?|[gk][ae]|[ndt]in|m[ae]n|b[ae]n|p[ae]n|[dt][ae]gi|niki|u|om|am|ah))?\b"


def _brands(title):
    """Атаудағы брендтер, ретімен -> [(салыстырылатын сөздері, жазылуы)]; кәдімгі сөзден ғана тұратыны саналмайды."""
    out = []
    for brand in re.findall(r"«([^»]+)»", title) or re.split(r"[,;]", title):
        words = re.findall(r"[a-z0-9]+", _key(brand))
        if " ".join(words) in _ALONE:
            continue
        if any(len(w) >= (3 if w.isdigit() or len(words) > 1 else 4) and w not in _COMMON and w not in _ORDINARY for w in words):
            out.append((tuple(words), brand.strip()))
    return out


class BrandIndex:
    """Мәтінде қай мекеме сұралғанын бірден табады: атаулар бір рет бөлшектеледі, әр сұрауда емес."""

    def __init__(self, cards):
        self.by_word = {}  # бірінші сөзі -> {барлық сөзі: [(мекеме реті, атаудағы реті, жазылуы)]}
        for n, card in enumerate(cards):
            for order, (words, brand) in enumerate(_brands(str(card.get("title") or ""))):
                self.by_word.setdefault(words[0], {}).setdefault(words, []).append((n, order, brand))

    def _hits(self, text):
        key = re.sub(r"[^a-z0-9]+", " ", _key(text))
        said = key.split()
        for first, brands in self.by_word.items():
            if any(w.startswith(first) for w in said):
                for words, where in brands.items():
                    if re.search(r"\b" + r"\W+".join(map(re.escape, words)) + _ENDING, key):
                        yield words, where

    def asked(self, text):
        """-> {мекеме реті: сұралған атауы}, мекемелердің ретімен."""
        found = {}
        for _, where in self._hits(text):
            for n, order, brand in where:
                if n not in found or order < found[n][0]:
                    found[n] = (order, brand)
        return {n: found[n][1] for n in sorted(found)}

    def names(self, text):
        """-> сұралған брендтер; ұзын атаудың ішіндегі қысқасы («Maki Maki» ішіндегі «Maki») бөлек саналмайды."""
        found = {words: where[0][2] for words, where in self._hits(text)}
        inside = lambda a, b: a != b and f" {' '.join(a)} " in f" {' '.join(b)} "
        return [brand for words, brand in found.items() if not any(inside(words, other) for other in found)]


def brand_asked(card, text):
    """Сұрақта дәл осы мекеме сұралған ба -> атауы не "". brand_place-тен қатаң: атау толық жазылуы керек, кәдімгі сөз саналмайды."""
    return BrandIndex([card]).asked(text).get(0, "")


def brand_place(card, text):
    """Мекеме атауының мәтіндегі орны (кілт түрінде салыстырылады); аталмаса -1."""
    key = re.sub(r"[^a-z0-9]+", " ", _key(text))
    title = str(card.get("title") or "")
    found = []
    # Тырнақшадағысы ғана бренд: «Maki Maki» Almaty.
    for brand in re.findall(r"«([^»]+)»", title) or re.split(r"[,;]", title):
        words = [w for w in re.findall(r"[a-z0-9]+", _key(brand)) if len(w) > 1]
        if not words:
            continue
        own = [w for w in words if w not in _COMMON and len(w) >= 3]
        if not own:
            # «Ал-Халал» / «Al Halal» сияқты екі сөзді брендті біртұтас тіркес ретінде танимыз (жалғыз «halal» саналмайды)
            if len(words) >= 2:
                m = re.search(r"\b" + r"\W+".join(map(re.escape, words)) + _ENDING, key)
                if m:
                    found.append(m.start())
            continue
        m = re.search(r"\b" + r"\W+".join(map(re.escape, words)), key) or next(
            (m for w in own if len(w) >= 4 for m in [re.search(r"\b" + re.escape(w), key)] if m), None)
        if m:
            found.append(m.start())
    return min(found) if found else -1
