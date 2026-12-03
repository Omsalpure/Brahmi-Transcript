# Translate → Image, 50-image benchmark: 50 / 50 passed

Runner verdict including the UI checks (finished, responsiveness under 250 ms, upload): 46 / 50. UI-check failures: 1 (ui_stall (max stall 424.1 ms)), 21 (ui_stall (max stall 424.8 ms)), 38 (ui_stall (max stall 379.4 ms)), 40 (ui_stall (max stall 317.6 ms)).

Run: `results/phase9/word50_translate_ui/ui_run.json` (app 8.2, build ac9d3d793f76, started 2026-12-01 20:59:32, window 1600x860). Each image was dropped on the Translate → Image Input area and translated with the Translate button. An image passes only when the Brahmi on the first line of the Reading card, the English card and the Marathi card all match the expected values in demo/word50/expected.json.

| # | Image | Source | Expected Brahmi | Shown Brahmi | Shown reading | English card | मराठी card | Result |
|---|---|---|---|---|---|---|---|---|
| 1 | `images/01_hattha.png` | web | 𑀳𑀢𑁆𑀣 | 𑀳𑀢𑁆𑀣 | hattha / हत्थ | hattha — hand | हत्थ — हात | PASS |
| 2 | `images/02_dhaṃmalipi.png` | web | 𑀥𑀁𑀫𑀮𑀺𑀧𑀺 | 𑀥𑀁𑀫𑀮𑀺𑀧𑀺 | dhaṃmalipi / धंमलिपि | dhaṃmalipi — Dhamma inscription, edict on Dhamma | धंमलिपि — धम्मलेख | PASS |
| 3 | `images/03_Asoka.png` | web | 𑀅𑀲𑁄𑀓 | 𑀅𑀲𑁄𑀓 | Asoka / अशोक | Asoka — name | अशोक — नाव | PASS |
| 4 | `images/04_dhaṃma.png` | web | 𑀥𑀁𑀫 | 𑀥𑀁𑀫 | dhaṃma / धंम | dhaṃma — Dhamma (moral law, righteousness) | धंम — धम्म | PASS |
| 5 | `images/05_Simhapura.png` | web | 𑀲𑀺𑀁𑀳𑀧𑀼𑀭 | 𑀲𑀺𑀁𑀳𑀧𑀼𑀭 | Siṃhapura / सिंहपुर | Simhapura — name | सिंहपुर — नाव | PASS |
| 6 | `images/06_upāsaka.png` | web | 𑀉𑀧𑀸𑀲𑀓 | 𑀉𑀧𑀸𑀲𑀓 | upāsaka / उपासक | upāsaka — lay follower of the Buddha, lay worshipper | उपासक | PASS |
| 7 | `images/07_dhaṃmalipi.png` | web | 𑀥𑀁𑀫𑀮𑀺𑀧𑀺 | 𑀥𑀁𑀫𑀮𑀺𑀧𑀺 | dhaṃmalipi / धंमलिपि | dhaṃmalipi — Dhamma inscription, edict on Dhamma | धंमलिपि — धम्मलेख | PASS |
| 8 | `images/08_Piyadasi.png` | web | 𑀧𑀺𑀬𑀤𑀲𑀺 | 𑀧𑀺𑀬𑀤𑀲𑀺 | Piyadasi / प्रियदर्शी | Piyadasi — name | प्रियदर्शी — नाव | PASS |
| 9 | `images/09_jhāḍ.png` | local | 𑀛𑀸𑀟 | 𑀛𑀸𑀟 | jhāḍ / झाड | jhāḍ — tree, plant | झाड | PASS |
| 10 | `images/10_paisā.png` | local | 𑀧𑁃𑀲𑀸 | 𑀧𑁃𑀲𑀸 | paisā / पैसा | paisā — paisa; money, wealth | पैसा | PASS |
| 11 | `images/11_kār.png` | local | 𑀓𑀸𑀭 | 𑀓𑀸𑀭 | kār / कार | kār — car | कार | PASS |
| 12 | `images/12_pāṇī.png` | local | 𑀧𑀸𑀡𑀻 | 𑀧𑀸𑀡𑀻 | pāṇī / पाणी | pāṇī — water | पाणी | PASS |
| 13 | `images/13_phūl.png` | local | 𑀨𑀽𑀮 | 𑀨𑀽𑀮 | phūl / फूल | phūl — flower | फूल | PASS |
| 14 | `images/14_gāy.png` | local | 𑀕𑀸𑀬 | 𑀕𑀸𑀬 | gāy / गाय | gāy — cow | गाय | PASS |
| 15 | `images/15_āī.png` | local | 𑀆𑀈 | 𑀆𑀈 | āī / आई | āī — mother | आई | PASS |
| 16 | `images/16_lāl.png` | local | 𑀮𑀸𑀮 | 𑀮𑀸𑀮 | lāl / लाल | lāl — red | लाल | PASS |
| 17 | `images/17_don.png` | local | 𑀤𑁄𑀦 | 𑀤𑁄𑀦 | don / दोन | don — two | दोन | PASS |
| 18 | `images/18_khāṇe.png` | local | 𑀔𑀸𑀡𑁂 | 𑀔𑀸𑀡𑁂 | khāṇe / खाणे | khāṇe — to eat | खाणे | PASS |
| 19 | `images/19_ghar.png` | local | 𑀖𑀭 | 𑀖𑀭 | ghar / घर | ghar — home, house, dwelling, residence | घर | PASS |
| 20 | `images/20_nadī.png` | local | 𑀦𑀤𑀻 | 𑀦𑀤𑀻 | nadī / नदी | nadī — river | नदी | PASS |
| 21 | `images/21_ghoḍā.png` | local | 𑀖𑁄𑀟𑀸 | 𑀖𑁄𑀟𑀸 | ghoḍā / घोडा | ghoḍā — horse | घोडा | PASS |
| 22 | `images/22_pitā.png` | local | 𑀧𑀺𑀢𑀸 | 𑀧𑀺𑀢𑀸 | pitā / पिता | pitā — father | पिता | PASS |
| 23 | `images/23_kāḷā.png` | local | 𑀓𑀸𑀴𑀸 | 𑀓𑀸𑀴𑀸 | kāḷā / काळा | kāḷā — black | काळा | PASS |
| 24 | `images/24_tīn.png` | local | 𑀢𑀻𑀦 | 𑀢𑀻𑀦 | tīn / तीन | tīn — three | तीन | PASS |
| 25 | `images/25_piṇe.png` | local | 𑀧𑀺𑀡𑁂 | 𑀧𑀺𑀡𑁂 | piṇe / पिणे | piṇe — to drink; to drink alcohol | पिणे | PASS |
| 26 | `images/26_dūdh.png` | local | 𑀤𑀽𑀥 | 𑀤𑀽𑀥 | dūdh / दूध | dūdh — milk; the milky sap of plants; an emulsion of the cocoanut or other oily kernels or seeds | दूध | PASS |
| 27 | `images/27_pāūs.png` | local | 𑀧𑀸𑀊𑀲 | 𑀧𑀸𑀊𑀲 | pāūs / पाऊस | pāūs — rain | पाऊस | PASS |
| 28 | `images/28_vāgh.png` | local | 𑀯𑀸𑀖 | 𑀯𑀸𑀖 | vāgh / वाघ | vāgh — tiger | वाघ | PASS |
| 29 | `images/29_bhāū.png` | local | 𑀪𑀸𑀊 | 𑀪𑀸𑀊 | bhāū / भाऊ | bhāū — brother | भाऊ | PASS |
| 30 | `images/30_hirvā.png` | local | 𑀳𑀺𑀭𑀯𑀸 | 𑀳𑀺𑀭𑀯𑀸 | hirvā / हिरवा | hirvā — green | हिरवा | PASS |
| 31 | `images/31_cār.png` | local | 𑀘𑀸𑀭 | 𑀘𑀸𑀭 | cār / चार | cār — four | चार | PASS |
| 32 | `images/32_jāṇe.png` | local | 𑀚𑀸𑀡𑁂 | 𑀚𑀸𑀡𑁂 | jāṇe / जाणे | jāṇe — to go | जाणे | PASS |
| 33 | `images/33_dār.png` | local | 𑀤𑀸𑀭 | 𑀤𑀸𑀭 | dār / दार | dār — door, gate | दार | PASS |
| 34 | `images/34_dagaḍ.png` | local | 𑀤𑀕𑀟 | 𑀤𑀕𑀟 | dagaḍ / दगड | dagaḍ — stone | दगड | PASS |
| 35 | `images/35_māñjar.png` | local | 𑀫𑀸𑀁𑀚𑀭 | 𑀫𑀸𑀁𑀚𑀭 | māñjar / मांजर | māñjar — cat | मांजर | PASS |
| 36 | `images/36_bahīṇ.png` | local | 𑀩𑀳𑀻𑀡 | 𑀩𑀳𑀻𑀡 | bahīṇ / बहीण | bahīṇ — sister; female cousin | बहीण | PASS |
| 37 | `images/37_pivḷā.png` | local | 𑀧𑀺𑀯𑀴𑀸 | 𑀧𑀺𑀯𑀴𑀸 | pivḷā / पिवळा | pivḷā — yellow | पिवळा | PASS |
| 38 | `images/38_pāc.png` | local | 𑀧𑀸𑀘 | 𑀧𑀸𑀘 | pāc / पाच | pāc — five | पाच | PASS |
| 39 | `images/39_vācṇe.png` | local | 𑀯𑀸𑀘𑀡𑁂 | 𑀯𑀸𑀘𑀡𑁂 | vācṇe / वाचणे | vācṇe — to read; to survive or be saved | वाचणे | PASS |
| 40 | `images/40_phaḷ.png` | local | 𑀨𑀴 | 𑀨𑀴 | phaḷ / फळ | phaḷ — fruit | फळ | PASS |
| 41 | `images/41_vārā.png` | local | 𑀯𑀸𑀭𑀸 | 𑀯𑀸𑀭𑀸 | vārā / वारा | vārā — wind | वारा | PASS |
| 42 | `images/42_sāp.png` | local | 𑀲𑀸𑀧 | 𑀲𑀸𑀧 | sāp / साप | sāp — snake; reptile | साप | PASS |
| 43 | `images/43_ājī.png` | local | 𑀆𑀚𑀻 | 𑀆𑀚𑀻 | ājī / आजी | ājī — grandmother | आजी | PASS |
| 44 | `images/44_niḷā.png` | local | 𑀦𑀺𑀴𑀸 | 𑀦𑀺𑀴𑀸 | niḷā / निळा | niḷā — blue | निळा | PASS |
| 45 | `images/45_sāt.png` | local | 𑀲𑀸𑀢 | 𑀲𑀸𑀢 | sāt / सात | sāt — seven | सात | PASS |
| 46 | `images/46_basṇe.png` | local | 𑀩𑀲𑀡𑁂 | 𑀩𑀲𑀡𑁂 | basṇe / बसणे | basṇe — to sit | बसणे | PASS |
| 47 | `images/47_lukha.png` | local | 𑀮𑀼𑀔 | 𑀮𑀼𑀔 | lukha / लुख | lukha — tree | लुख — वृक्ष | PASS |
| 48 | `images/48_pavata.png` | local | 𑀧𑀯𑀢 | 𑀧𑀯𑀢 | pavata / पवत | pavata — mountain | पवत — पर्वत | PASS |
| 49 | `images/49_miga.png` | local | 𑀫𑀺𑀕 | 𑀫𑀺𑀕 | miga / मिग | miga — deer | मिग — हरीण | PASS |
| 50 | `images/50_phala.png` | local | 𑀨𑀮 | 𑀨𑀮 | phala / फल | phala — fruit | फल — फळ | PASS |
