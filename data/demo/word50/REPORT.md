# Word Lookup 50-image benchmark: 50 / 50 passed

Runner verdict including the UI checks (finished, responsiveness under 250 ms, upload): 48 / 50. UI-check failures: 1 (ui_stall (max stall 377.1 ms)), 48 (ui_stall (max stall 451.1 ms)).

Run: `results/phase9/word50_lookup_ui/ui_run.json` (app 8.2, started 2026-12-01 20:54:51, window 1600x860, scale 1.25). An image passes only when the reading, the English card and the Marathi card all match the expected values written before the run (demo/word50/expected.json).

| # | Image | Source | Expected reading | Actual reading | Expected English | Actual English | Expected मराठी | Actual मराठी | Result |
|---|---|---|---|---|---|---|---|---|---|
| 1 | `images/01_hattha.png` | web | 𑀳𑀢𑁆𑀣 | 𑀳𑀢𑁆𑀣 | hattha — hand | hattha — hand | हत्थ — हात | हत्थ — हात | PASS |
| 2 | `images/02_dhaṃmalipi.png` | web | 𑀥𑀁𑀫𑀮𑀺𑀧𑀺 | 𑀥𑀁𑀫𑀮𑀺𑀧𑀺 | dhaṃmalipi — Dhamma inscription, edict on Dhamma | dhaṃmalipi — Dhamma inscription, edict on Dhamma | धंमलिपि — धम्मलेख | धंमलिपि — धम्मलेख | PASS |
| 3 | `images/03_Asoka.png` | web | 𑀅𑀲𑁄𑀓 | 𑀅𑀲𑁄𑀓 | Asoka — name | Asoka — name | अशोक — नाव | अशोक — नाव | PASS |
| 4 | `images/04_dhaṃma.png` | web | 𑀥𑀁𑀫 | 𑀥𑀁𑀫 | dhaṃma — Dhamma (moral law, righteousness) | dhaṃma — Dhamma (moral law, righteousness) | धंम — धम्म | धंम — धम्म | PASS |
| 5 | `images/05_Simhapura.png` | web | 𑀲𑀺𑀁𑀳𑀧𑀼𑀭 | 𑀲𑀺𑀁𑀳𑀧𑀼𑀭 | Simhapura — name | Simhapura — name | सिंहपुर — नाव | सिंहपुर — नाव | PASS |
| 6 | `images/06_upāsaka.png` | web | 𑀉𑀧𑀸𑀲𑀓 | 𑀉𑀧𑀸𑀲𑀓 | upāsaka — lay follower of the Buddha, lay worshipper | upāsaka — lay follower of the Buddha, lay worshipper | उपासक | उपासक | PASS |
| 7 | `images/07_dhaṃmalipi.png` | web | 𑀥𑀁𑀫𑀮𑀺𑀧𑀺 | 𑀥𑀁𑀫𑀮𑀺𑀧𑀺 | dhaṃmalipi — Dhamma inscription, edict on Dhamma | dhaṃmalipi — Dhamma inscription, edict on Dhamma | धंमलिपि — धम्मलेख | धंमलिपि — धम्मलेख | PASS |
| 8 | `images/08_Piyadasi.png` | web | 𑀧𑀺𑀬𑀤𑀲𑀺 | 𑀧𑀺𑀬𑀤𑀲𑀺 | Piyadasi — name | Piyadasi — name | प्रियदर्शी — नाव | प्रियदर्शी — नाव | PASS |
| 9 | `images/09_jhāḍ.png` | local | 𑀛𑀸𑀟 | 𑀛𑀸𑀟 | jhāḍ — tree, plant | jhāḍ — tree, plant | झाड | झाड | PASS |
| 10 | `images/10_paisā.png` | local | 𑀧𑁃𑀲𑀸 | 𑀧𑁃𑀲𑀸 | paisā — paisa; money, wealth | paisā — paisa; money, wealth | पैसा | पैसा | PASS |
| 11 | `images/11_kār.png` | local | 𑀓𑀸𑀭 | 𑀓𑀸𑀭 | kār — car | kār — car | कार | कार | PASS |
| 12 | `images/12_pāṇī.png` | local | 𑀧𑀸𑀡𑀻 | 𑀧𑀸𑀡𑀻 | pāṇī — water | pāṇī — water | पाणी | पाणी | PASS |
| 13 | `images/13_phūl.png` | local | 𑀨𑀽𑀮 | 𑀨𑀽𑀮 | phūl — flower | phūl — flower | फूल | फूल | PASS |
| 14 | `images/14_gāy.png` | local | 𑀕𑀸𑀬 | 𑀕𑀸𑀬 | gāy — cow | gāy — cow | गाय | गाय | PASS |
| 15 | `images/15_āī.png` | local | 𑀆𑀈 | 𑀆𑀈 | āī — mother | āī — mother | आई | आई | PASS |
| 16 | `images/16_lāl.png` | local | 𑀮𑀸𑀮 | 𑀮𑀸𑀮 | lāl — red | lāl — red | लाल | लाल | PASS |
| 17 | `images/17_don.png` | local | 𑀤𑁄𑀦 | 𑀤𑁄𑀦 | don — two | don — two | दोन | दोन | PASS |
| 18 | `images/18_khāṇe.png` | local | 𑀔𑀸𑀡𑁂 | 𑀔𑀸𑀡𑁂 | khāṇe — to eat | khāṇe — to eat | खाणे | खाणे | PASS |
| 19 | `images/19_ghar.png` | local | 𑀖𑀭 | 𑀖𑀭 | ghar — home, house, dwelling, residence | ghar — home, house, dwelling, residence | घर | घर | PASS |
| 20 | `images/20_nadī.png` | local | 𑀦𑀤𑀻 | 𑀦𑀤𑀻 | nadī — river | nadī — river | नदी | नदी | PASS |
| 21 | `images/21_ghoḍā.png` | local | 𑀖𑁄𑀟𑀸 | 𑀖𑁄𑀟𑀸 | ghoḍā — horse | ghoḍā — horse | घोडा | घोडा | PASS |
| 22 | `images/22_pitā.png` | local | 𑀧𑀺𑀢𑀸 | 𑀧𑀺𑀢𑀸 | pitā — father | pitā — father | पिता | पिता | PASS |
| 23 | `images/23_kāḷā.png` | local | 𑀓𑀸𑀴𑀸 | 𑀓𑀸𑀴𑀸 | kāḷā — black | kāḷā — black | काळा | काळा | PASS |
| 24 | `images/24_tīn.png` | local | 𑀢𑀻𑀦 | 𑀢𑀻𑀦 | tīn — three | tīn — three | तीन | तीन | PASS |
| 25 | `images/25_piṇe.png` | local | 𑀧𑀺𑀡𑁂 | 𑀧𑀺𑀡𑁂 | piṇe — to drink; to drink alcohol | piṇe — to drink; to drink alcohol | पिणे | पिणे | PASS |
| 26 | `images/26_dūdh.png` | local | 𑀤𑀽𑀥 | 𑀤𑀽𑀥 | dūdh — milk; the milky sap of plants; an emulsion of the cocoanut or other oily kernels or seeds | dūdh — milk; the milky sap of plants; an emulsion of the cocoanut or other oily kernels or seeds | दूध | दूध | PASS |
| 27 | `images/27_pāūs.png` | local | 𑀧𑀸𑀊𑀲 | 𑀧𑀸𑀊𑀲 | pāūs — rain | pāūs — rain | पाऊस | पाऊस | PASS |
| 28 | `images/28_vāgh.png` | local | 𑀯𑀸𑀖 | 𑀯𑀸𑀖 | vāgh — tiger | vāgh — tiger | वाघ | वाघ | PASS |
| 29 | `images/29_bhāū.png` | local | 𑀪𑀸𑀊 | 𑀪𑀸𑀊 | bhāū — brother | bhāū — brother | भाऊ | भाऊ | PASS |
| 30 | `images/30_hirvā.png` | local | 𑀳𑀺𑀭𑀯𑀸 | 𑀳𑀺𑀭𑀯𑀸 | hirvā — green | hirvā — green | हिरवा | हिरवा | PASS |
| 31 | `images/31_cār.png` | local | 𑀘𑀸𑀭 | 𑀘𑀸𑀭 | cār — four | cār — four | चार | चार | PASS |
| 32 | `images/32_jāṇe.png` | local | 𑀚𑀸𑀡𑁂 | 𑀚𑀸𑀡𑁂 | jāṇe — to go | jāṇe — to go | जाणे | जाणे | PASS |
| 33 | `images/33_dār.png` | local | 𑀤𑀸𑀭 | 𑀤𑀸𑀭 | dār — door, gate | dār — door, gate | दार | दार | PASS |
| 34 | `images/34_dagaḍ.png` | local | 𑀤𑀕𑀟 | 𑀤𑀕𑀟 | dagaḍ — stone | dagaḍ — stone | दगड | दगड | PASS |
| 35 | `images/35_māñjar.png` | local | 𑀫𑀸𑀁𑀚𑀭 | 𑀫𑀸𑀁𑀚𑀭 | māñjar — cat | māñjar — cat | मांजर | मांजर | PASS |
| 36 | `images/36_bahīṇ.png` | local | 𑀩𑀳𑀻𑀡 | 𑀩𑀳𑀻𑀡 | bahīṇ — sister; female cousin | bahīṇ — sister; female cousin | बहीण | बहीण | PASS |
| 37 | `images/37_pivḷā.png` | local | 𑀧𑀺𑀯𑀴𑀸 | 𑀧𑀺𑀯𑀴𑀸 | pivḷā — yellow | pivḷā — yellow | पिवळा | पिवळा | PASS |
| 38 | `images/38_pāc.png` | local | 𑀧𑀸𑀘 | 𑀧𑀸𑀘 | pāc — five | pāc — five | पाच | पाच | PASS |
| 39 | `images/39_vācṇe.png` | local | 𑀯𑀸𑀘𑀡𑁂 | 𑀯𑀸𑀘𑀡𑁂 | vācṇe — to read; to survive or be saved | vācṇe — to read; to survive or be saved | वाचणे | वाचणे | PASS |
| 40 | `images/40_phaḷ.png` | local | 𑀨𑀴 | 𑀨𑀴 | phaḷ — fruit | phaḷ — fruit | फळ | फळ | PASS |
| 41 | `images/41_vārā.png` | local | 𑀯𑀸𑀭𑀸 | 𑀯𑀸𑀭𑀸 | vārā — wind | vārā — wind | वारा | वारा | PASS |
| 42 | `images/42_sāp.png` | local | 𑀲𑀸𑀧 | 𑀲𑀸𑀧 | sāp — snake; reptile | sāp — snake; reptile | साप | साप | PASS |
| 43 | `images/43_ājī.png` | local | 𑀆𑀚𑀻 | 𑀆𑀚𑀻 | ājī — grandmother | ājī — grandmother | आजी | आजी | PASS |
| 44 | `images/44_niḷā.png` | local | 𑀦𑀺𑀴𑀸 | 𑀦𑀺𑀴𑀸 | niḷā — blue | niḷā — blue | निळा | निळा | PASS |
| 45 | `images/45_sāt.png` | local | 𑀲𑀸𑀢 | 𑀲𑀸𑀢 | sāt — seven | sāt — seven | सात | सात | PASS |
| 46 | `images/46_basṇe.png` | local | 𑀩𑀲𑀡𑁂 | 𑀩𑀲𑀡𑁂 | basṇe — to sit | basṇe — to sit | बसणे | बसणे | PASS |
| 47 | `images/47_lukha.png` | local | 𑀮𑀼𑀔 | 𑀮𑀼𑀔 | lukha — tree | lukha — tree | लुख — वृक्ष | लुख — वृक्ष | PASS |
| 48 | `images/48_pavata.png` | local | 𑀧𑀯𑀢 | 𑀧𑀯𑀢 | pavata — mountain | pavata — mountain | पवत — पर्वत | पवत — पर्वत | PASS |
| 49 | `images/49_miga.png` | local | 𑀫𑀺𑀕 | 𑀫𑀺𑀕 | miga — deer | miga — deer | मिग — हरीण | मिग — हरीण | PASS |
| 50 | `images/50_phala.png` | local | 𑀨𑀮 | 𑀨𑀮 | phala — fruit | phala — fruit | फल — फळ | फल — फळ | PASS |
