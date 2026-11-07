# Translation evaluation pilot manifest

2026-11-07. This identifies private project data by project, script and line ID without copying game text. The evaluation is exploratory, not a validated benchmark.

The sample was drawn read-only from accepted lines with nonempty translations, source length 15–150 characters, at least five nearby non-orphaned lines, and no `[`, `]`, `<`, `>`, `{` or `}` in the source or nearby lines. Python `random.Random(1963)` shuffled rows sorted by line ID; at most one center per file. The 32 centers below are ordinary accepted-line examples, not a balanced set of known errors. IDs and source hashes detect later re-imports or source changes; they do not freeze translations or context.

Centers numbered 2–5 were used for the context spike. For each, the immediate previous and following messages are the two targets; the center is the intervening context withheld or supplied. Rows 13–16 are a provisional holdout and were not sent in these calls. The other rows remain available but were not part of the context comparison.

## daunyasan

| # | Center ID | Script | Source SHA-256 |
| --- | --- | --- | --- |
| 1 | 8768 | `16_01h.ks` | `84456b5ef49c90002fa61cbe415c50d0a967004ce5b856cc6c17263a97992477` |
| 2 | 8197 | `14_02.ks` | `e06894ab55b1c7125d75c021bb9b7eabbe0420841bc2b4170580a16603003bc3` |
| 3 | 3108 | `07_01.ks` | `40f382610ac8c09538f5d3c103662d5355d7f74795e6c7b79eb3bbce4a92e237` |
| 4 | 1448 | `04_02.ks` | `0e5ce7544278fdbdaf8fae940eea10821f1bb873938e023cb3673e73e5d67c46` |
| 5 | 2032 | `05_01.ks` | `ec5b7af49d290075fa649e15132adac9b6460b6c685b6833ee797715d3ec4106` |
| 6 | 432 | `03_01.ks` | `8770ef7a6eefc3ceaa8a981d5d08f90c5348e056a8e66dc5517dc35659c20825` |
| 7 | 7306 | `13_03.ks` | `0637359849aedcdcdaf741d7d08a06bf966b4cf06be2e1a6636c34b1032474f4` |
| 8 | 38 | `01_01.ks` | `8659cbc9a374bad8e6296259eebc6f235e8c034ce07c270d45a67f0a43a2e4d1` |
| 9 | 129 | `02_01.ks` | `68fab8e4ac1a4f14e1ddb8b14aa1c91912c481b569e2ca208ba3ba8286e10e1b` |
| 10 | 3857 | `08_01.ks` | `8f413d4d747d5993ea346518fb830bcec2196cb9d66c191f70a7485f2ee537c3` |
| 11 | 4763 | `09_02h.ks` | `eda9f2cea9235f260118da3563371e2ef461da62fcec9584f51addbbc50c7577` |
| 12 | 4654 | `09_01.ks` | `945f61393e7070c6456d8b24bfee9fc8d0dd185097993cc1aaaac592927fbb81` |
| 13 | 2655 | `06_02h.ks` | `f86647a859bf5d85801079640e76a62a546205b2bfd5d1090db9116c6237ac1e` |
| 14 | 6793 | `13_01.ks` | `a084821e6460fb73aacf96b1564d26477cf4ed45e022f7aec8b6845052708bfe` |
| 15 | 6042 | `11_01.ks` | `3a7332fe6a8ebac78478e2d175e114cc9f5538e065c9fdd732e4d86dd4eb312f` |
| 16 | 6694 | `12_01.ks` | `80d60b5d352fef7840a4e2b6253cf9c1a1c69fcfad5cac2ef7e991af7fad54cb` |

## dc5

| # | Center ID | Script | Source SHA-256 |
| --- | --- | --- | --- |
| 1 | 21666 | `dc5_mna19610123d.ks.scn` | `f5c0701c857ca271783038330feed5eebe2ce2789895ae7be7c9daa359b1756f` |
| 2 | 25964 | `dc5_mzh19601103a1.ks.scn` | `e003f3d0121106cce86af2c160a3c70dc16da48e39d18ba468d4ec4c0aa842ee` |
| 3 | 32407 | `dc5_mzh99999999a.ks.scn` | `77b94b94c0be6e0044eda090438f8a6889468a27d5753ff4edc6e4f914ea45da` |
| 4 | 18843 | `dc5_kak19610216a.ks.scn` | `eafcfc065b1d5d22623cfb01565da1cafd6b229ed248abcd9d2d8abd321b0336` |
| 5 | 29288 | `dc5_mzh19601216c.ks.scn` | `9399582802762fcb3fde6606e7933430db071fd092cb3600dbdf66d140cb8bba` |
| 6 | 25266 | `dc5_mna19610315c.ks.scn` | `d9186944bdaf0e0f56b7862bb8b887a542b028901e7af84395ee3fbe2f880916` |
| 7 | 20567 | `dc5_mna19601118b.ks.scn` | `865c2cc762f94065ea4593e211df5de644309bbdbc253d7f6313ed45aa6607be` |
| 8 | 10627 | `dc5_com19601028b3.ks.scn` | `0b91298186a82478b790a3c0e7195dde5724518460403d3559ba55e9e7d91135` |
| 9 | 6777 | `dc5_aik19601201c.ks.scn` | `f4858f0c7cb12fa019f4f4a43cebcc8a5a0a8780bf33c95564d6b8a6c8f13c79` |
| 10 | 37288 | `dc5_ykn19610218d.ks.scn` | `478df83c68c35d5cb32926a97400c58ff7161012ff6968c396cd7ce979f505d4` |
| 11 | 31389 | `dc5_mzh19610121d.ks.scn` | `eb571fc3040fdefd47e012fc3d7f3c4036e7faeb5ac030a61035303a055b390a` |
| 12 | 3965 | `dc5_aft19601020a3.ks.scn` | `8184bba50df933856056d5b7db3cbda828313e73953415c18fae87e1c191c0ed` |
| 13 | 25768 | `dc5_mna19610318b.ks.scn` | `af18394611fd617d6d98d25e0314e34ebfd84b518d88f2999d73f164f474e8fc` |
| 14 | 12264 | `dc5_com19601101c3.ks.scn` | `30286090ec47258e1863117ef546625ad337d6e10ccbcc115d8ee3c5724c6258` |
| 15 | 35621 | `dc5_ykn19610122d.ks.scn` | `c61268d47c81c06857a68f865be8e6a837e63300d61e69aac8be147f98790836` |
| 16 | 24026 | `dc5_mna19610215a.ks.scn` | `38ede9f8819c9f0e24c22135f9ea6189e6bee021468bd41796998c0ceb9dc549` |

## Post-repair examples

A separate convenience sample selected accepted lines whose latest revision was Auto-fix, at most one per script, using Python `random.Random(1407)` over line-ID-ordered matches. This does not establish why the original line needed repair or whether it is representative. The first six per game were sent to Fluency; the final two per game are unused. These are not part of the 32 center sample.

- **daunyasan:** #562 (`03_01.ks`), #7953 (`14_02.ks`), #6200 (`11_02.ks`), #871 (`04_01.ks`), #1953 (`05_01.ks`), #164 (`02_01.ks`), #6717 (`12_01.ks`), #7058 (`13_02h.ks`).
- **dc5:** #36813 (`dc5_ykn19610210d.ks.scn`), #12721 (`dc5_gep19610333a2.ks.scn`), #1628 (`dc5_com19601025c.ks.scn`), #2778 (`dc5_pro19601020a6.ks.scn`), #23248 (`dc5_mna19610209b.ks.scn`), #19039 (`dc5_kak19610216d.ks.scn`), #32385 (`dc5_mzh99999999a.ks.scn`), #3214 (`dc5_pro19601021a2.ks.scn`).

The private source snapshots, contexts, project guides, experimental scripts and model responses are stored locally in the git-ignored `.superpowers/translation-eval-2026-11-07/` directory, with owner-only file permissions. They contain game text and must not be published. The scripts require agy and can incur runner usage; later calls are stochastic.

## Context targets actually sent

- **daunyasan:** centers #8197, #3108, #1448, #2032; targets #8196, #8198, #3107, #3109, #1447, #1449, #2031, #2033.
- **dc5:** centers #25964, #32407, #18843, #29288; targets #25963, #25965, #32406, #32408, #18842, #18844, #29287, #29289.

These IDs alone do not freeze the neighboring source, translations, prompts, glossary, or character data. They identify the pilot; the private snapshot in `.superpowers/translation-eval-2026-11-07/` preserves the original inputs and model responses.
