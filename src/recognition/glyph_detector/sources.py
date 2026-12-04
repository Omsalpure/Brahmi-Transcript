"""Phase 4 source registry: sites, split groups, Hultzsch plates and text pages, photos.

The split is by INSCRIPTION SITE and frozen here (written to datasets/glyph_detector/manifests/split.json by build_sources()).
  test        : sarnath, barabar           (reserved; nothing from these sites is used for training or model choice)
  reserved_unused : delhi_topra            (approved candidate, rejected before training; also never used)
  validation  : lumbini (Rummindei)        (model selection; Phase 2/3 development photo)
  train       : all other Brahmi sites     (Kharosthi sites Shahbazgarhi and Mansehra are excluded: different script)
"""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
CII_PDF = ROOT / 'sources' / 'hultzsch_cii1' / 'Corpus_Inscriptionum_Indicarum_Vol_1.pdf'
CII_CITATION = ('E. Hultzsch, Inscriptions of Asoka (Corpus Inscriptionum Indicarum, Vol. I, new ed.), Oxford: Clarendon Press, 1925. '
                'Scan: Wikimedia Commons, File:Corpus Inscriptionum Indicarum Vol 1.pdf (Public domain; SHA-1 3f55d9a5...)')
OUT = ROOT / 'datasets/glyph_detector'

# site -> group, text page range (0-based PDF page indices), plate pages (0-based), notes
SITES = {
    'girnar':             dict(group='train', text=(134, 165), plates=[138, 145, 150, 164], kind='rock'),
    'kalsi':              dict(group='train', text=(166, 189), plates=[183, 190], kind='rock'),
    'dhauli':             dict(group='train', text=(234, 252), plates=[238, 245, 252], kind='rock'),
    'jaugada':            dict(group='train', text=(253, 273), plates=[257, 264, 271], kind='rock'),
    'delhi_mirath':       dict(group='train', text=(299, 303), plates=[300, 301, 304], kind='pillar', note='Pillar Edicts I-VI text, parallel to Delhi-Topra (different pillar)'),
    'lauriya_araraj':     dict(group='train', text=(304, 309), plates=[307, 310], kind='pillar', note='parallel PE text'),
    'lauriya_nandangarh': dict(group='train', text=(309, 317), plates=[315, 318], kind='pillar', note='parallel PE text'),
    'rampurva':           dict(group='train', text=(318, 326), plates=[321, 322], kind='pillar', note='parallel PE text'),
    'allahabad_kosam':    dict(group='train', text=(327, 333), plates=[327, 330, 332], kind='pillar', note='includes the Kosam schism edict, parallel to Sarnath (different pillar)'),
    'sanchi':             dict(group='train', text=(333, 336), plates=[334], kind='pillar', note='schism edict, parallel to Sarnath (different pillar)'),
    'rupnath':            dict(group='train', text=(342, 345), plates=[343], kind='minor_rock'),
    'sahasram':           dict(group='train', text=(346, 349), plates=[348, 349], kind='minor_rock'),
    'bairat':             dict(group='train', text=(350, 353), plates=[351, 352], kind='minor_rock'),
    'maski':              dict(group='train', text=(354, 355), plates=[355], kind='minor_rock'),
    'brahmagiri':         dict(group='train', text=(356, 360), plates=[356, 357, 358, 359], kind='minor_rock'),
    'siddapura':          dict(group='train', text=(361, 363), plates=[362, 363], kind='minor_rock'),
    'jatinga':            dict(group='train', text=(364, 367), plates=[366, 367], kind='minor_rock'),
    'barabar':            dict(group='test', text=(368, 370), plates=[370], kind='cave', note='replaces Delhi-Topra as final test site'),
    'nigali_sagar':       dict(group='train', text=(340, 341), plates=[], kind='pillar', note='photo (Phase 3 dev) in train; its plate is shared with Rummindei on PDF page 341 and is NOT used'),
    'lumbini':            dict(group='validation', text=(340, 341), plates=[340], kind='pillar', note='PDF page 341 plate shows Rummindei and Nigliva; used for validation only'),
    'delhi_topra':        dict(group='reserved_unused', text=(275, 299), plates=[279, 281, 287, 288, 295], kind='pillar',
                               note='approved test candidate, rejected before training: no real-stone photo with a confirmable line-matched reading'),
    'sarnath':            dict(group='test', text=(336, 339), plates=[337], kind='pillar'),
}
EXCLUDED = {'shahbazgarhi': 'Kharosthi script', 'mansehra': 'Kharosthi script', 'sopara': 'single small fragment'}

PHOTOS = {
    'lumbini': ['photos/lumbini_commons/Lumbini_inscription_(complete).jpg'],
    'nigali_sagar': ['photos/nigali_sagar_commons/Nigali_Sagar_Ashokan_inscription.jpg'],
    'sarnath': ['photos/test_sarnath/Brahmi_script_on_Ashoka_Pillar_Sarnath.jpg',
                'photos/test_sarnath/Brahmi_pillar_inscription_in_Sarnath.jpg'],
    'barabar': ['photos/test_barabar/Barabar_caves_Vivaskarma_cave_Ashoka_inscription.jpg'],
    'delhi_topra': ['photos/test_delhi_topra/Delhi-Topra_pillar_Brahmi_and_Nagari.jpg'],
}


def split():
    return {s: v['group'] for s, v in SITES.items()}


def freeze(path=None):
    """Write the frozen split manifest (sites, groups, plates, photos, hashes)."""
    import hashlib, time
    path = path or OUT / 'manifests' / 'split.json'
    path.parent.mkdir(parents=True, exist_ok=True)
    photos = {}
    for site, fs in PHOTOS.items():
        for f in fs:
            b = (ROOT / f).read_bytes()
            photos[f] = dict(site=site, group=SITES[site]['group'], sha256=hashlib.sha256(b).hexdigest())
    man = dict(frozen=time.strftime('%Y-%m-%d %H:%M:%S'), rule='split by inscription site; every photo, plate, rubbing and crop of a '
               'site belongs to that site group', groups={g: sorted(s for s, v in SITES.items() if v['group'] == g)
               for g in ('train', 'validation', 'test', 'reserved_unused')},
               sites={s: dict(group=v['group'], kind=v['kind'], cii_plate_pdf_pages=[p + 1 for p in v['plates']],
                              cii_text_pdf_pages=[v['text'][0] + 1, v['text'][1] + 1], note=v.get('note', '')) for s, v in SITES.items()},
               excluded=EXCLUDED, photos=photos, cii=CII_CITATION,
               lexicon_rule='lexicon expansion may use train/validation texts EXCEPT parallel versions of test texts '
                            '(Sanchi and Allahabad-Kosam schism edicts; Barabar cave inscriptions)')
    path.write_text(json.dumps(man, indent=2, ensure_ascii=False), encoding='utf-8')
    return man


if __name__ == '__main__':
    m = freeze()
    print(json.dumps(m['groups'], indent=1)); print(len(m['photos']), 'photos')
