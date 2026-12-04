import sys
from PySide6.QtGui import QRawFont, QGuiApplication
app = QGuiApplication(sys.argv[:1])
for p in sys.argv[1:]:
    f = QRawFont(p, 40)
    cps = [c for c in range(0x11000, 0x1107F) if f.supportsCharacter(c)]
    miss = [hex(c) for c in range(0x11003, 0x11047) if c not in cps]
    print(p, f.familyName(), 'brahmi cps', len(cps), 'missing in core', miss)
