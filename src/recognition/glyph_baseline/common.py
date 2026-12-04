"""Shared Phase 1 code: dataset paths, stable class index, preprocessing, model.

The SAME preprocess() is used for training, validation and inference. Its parameters are saved to
preprocess.json next to the checkpoint, and inference reloads them from there rather than from these defaults.
"""
import json, zipfile, hashlib
from pathlib import Path

import numpy as np
from PIL import Image
import torch
import torch.nn as nn

ROOT = Path(__file__).resolve().parents[3]           # D:\BRAHMNI_PROJECT
ZIP_PATH = ROOT / 'sources' / 'Brahmi_cleaned.zip'
DATA_DIR = ROOT / 'data'                              # extraction target (ZIP itself is never modified)
DS_DIR = DATA_DIR / 'Brahmi_cleaned'
ACTIVE_SPLITS = ('train', 'validation', 'test')       # Text/ and review/ are never read by loaders
EXPECTED = {'train': 3066, 'validation': 628, 'test': 534}

PREPROCESS_DEFAULT = {
    'canvas': 64,          # output is canvas x canvas, single channel
    'margin': 4,           # glyph's longer side is scaled to canvas - 2*margin; aspect ratio preserved
    'resample': 'BOX',     # area-averaging when shrinking: thin strokes become grey instead of vanishing
    'invert': True,        # ink -> high values, background -> 0, so zero padding equals background
    'autocontrast': True,  # stretch each crop to full 0..255 range before scaling (JPEG grey backgrounds)
    'mean': 0.5, 'std': 0.5,
}


def sha256_file(p, chunk=1 << 20):
    h = hashlib.sha256()
    with open(p, 'rb') as f:
        for b in iter(lambda: f.read(chunk), b''):
            h.update(b)
    return h.hexdigest()


def ensure_extracted(zip_path=ZIP_PATH, data_dir=DATA_DIR):
    """Extract the cleaned ZIP once into data/ (read-only use of the ZIP). Returns the dataset dir."""
    marker = data_dir / '.extracted_from.json'
    zsha = sha256_file(zip_path)
    if marker.exists() and json.loads(marker.read_text())['sha256'] == zsha and DS_DIR.exists():
        return DS_DIR
    data_dir.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(zip_path) as z:
        for n in z.namelist():
            if '..' in n or n.startswith(('/', '\\')):
                raise ValueError('unsafe path in zip: ' + n)
        z.extractall(data_dir)
    marker.write_text(json.dumps({'zip': str(zip_path.name), 'sha256': zsha}, indent=2))
    return DS_DIR


def list_split(split, ds_dir=DS_DIR):
    """[(path, folder_id)] for one active split, sorted for determinism."""
    assert split in ACTIVE_SPLITS, split
    out = []
    for d in sorted((ds_dir / split).iterdir(), key=lambda p: int(p.name)):
        for f in sorted(d.iterdir()):
            if f.suffix.lower() in ('.jpg', '.jpeg', '.png'):
                out.append((f, d.name))
    return out


def build_class_index(ds_dir=DS_DIR):
    """Stable index built ONLY from training folder IDs, sorted numerically."""
    ids = sorted((p.name for p in (ds_dir / 'train').iterdir() if p.is_dir()), key=int)
    return {'folder_ids': ids, 'id_to_index': {c: i for i, c in enumerate(ids)},
            'source': 'Brahmi_cleaned/train folder names, numeric sort',
            'note': 'folder IDs are provisional dataset class IDs, NOT verified Brahmi characters'}


_RESAMPLE = {'BOX': Image.BOX, 'BILINEAR': Image.BILINEAR, 'LANCZOS': Image.LANCZOS, 'NEAREST': Image.NEAREST}


def preprocess_pil(img, cfg=PREPROCESS_DEFAULT):
    """PIL image -> float32 array (canvas, canvas) in [0,1], ink high. Aspect ratio preserved, centred, zero-padded."""
    g = img.convert('L')
    a = np.asarray(g, dtype=np.float32)
    if cfg['autocontrast']:
        lo, hi = float(a.min()), float(a.max())
        a = (a - lo) / (hi - lo) * 255.0 if hi > lo else np.zeros_like(a)
    if cfg['invert']:
        a = 255.0 - a
    g = Image.fromarray(a.clip(0, 255).astype(np.uint8))
    C, m = cfg['canvas'], cfg['margin']
    s = (C - 2 * m) / max(g.width, g.height)
    nw, nh = max(1, round(g.width * s)), max(1, round(g.height * s))
    g = g.resize((nw, nh), _RESAMPLE[cfg['resample']])
    canvas = Image.new('L', (C, C), 0)
    canvas.paste(g, ((C - nw) // 2, (C - nh) // 2))
    return np.asarray(canvas, dtype=np.float32) / 255.0


def to_tensor(arr, cfg=PREPROCESS_DEFAULT):
    return torch.from_numpy((arr - cfg['mean']) / cfg['std']).unsqueeze(0)


class SmallCNN(nn.Module):
    """4 conv blocks + global average pooling. ~1.2M parameters."""
    def __init__(self, n_classes, width=32, dropout=0.3):
        super().__init__()
        def block(i, o):
            return nn.Sequential(nn.Conv2d(i, o, 3, padding=1, bias=False), nn.BatchNorm2d(o), nn.ReLU(inplace=True),
                                 nn.Conv2d(o, o, 3, padding=1, bias=False), nn.BatchNorm2d(o), nn.ReLU(inplace=True),
                                 nn.MaxPool2d(2))
        w = width
        self.features = nn.Sequential(block(1, w), block(w, 2 * w), block(2 * w, 4 * w), block(4 * w, 8 * w))
        self.head = nn.Sequential(nn.AdaptiveAvgPool2d(1), nn.Flatten(), nn.Dropout(dropout), nn.Linear(8 * w, n_classes))

    def forward(self, x):
        return self.head(self.features(x))
