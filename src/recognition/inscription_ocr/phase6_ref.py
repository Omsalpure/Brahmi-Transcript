import json
from pathlib import Path
from brahmi_transcript.script import text_to_tokens
ROOT = Path(__file__).resolve().parents[3]
def ref_for(key, photo):
    R = json.loads((ROOT / 'tests' / 'reference_passages.json').read_text(encoding='utf-8'))[key]
    idx = R.get('photo_lines', {}).get(photo, list(range(len(R['brahmi_lines']))))
    return [t['alts'][0][0] for li in idx for t in text_to_tokens(R['brahmi_lines'][li]) if t['kind'] == 'aks']
