"""Bounded source evidence for Reference; selectors are hints, never inferred facts."""

import re
from collections import defaultdict
from collections.abc import Mapping

from app.db.models import Line
from app.engines.kirikiri.ks_parser import ParserConfig
from app.engines.kirikiri.tags import mask
from app.importer import ORPHANED
from app.translation.candidates import Candidate, Sample, pick_samples
from app.translation.prepare_characters import SpeakerCandidate
from app.translation.names import plain_source

_ROLES = tuple(re.compile(pattern) for pattern in (
    r"(?:お)?(?:父|とう|とー)(?:さん|ちゃん)|パパ",
    r"(?:お)?(?:母|かあ|かー)(?:さん|ちゃん)|ママ",
    r"(?:お)?(?:兄|にい|にー)(?:さん|ちゃん)",
    r"(?:お)?(?:姉|ねえ|ねー)(?:さん|ちゃん)",
    r"(?:お)?(?:祖父|じい|じー|祖母|ばあ|ばー)(?:さん|ちゃん)",
))
_RELATION = re.compile(r"親子|孫|母娘|父娘|家族|兄弟|姉妹|夫婦|姉弟|兄妹|親戚")
_QUESTION = re.compile(r"[？?]|ですか|なのか|なの？")
_COMPANY = re.compile(r"株式会社|有限会社|合同会社|会社|企業|取引先|メーカー")
_READING = re.compile(r"([一-鿿々ぁ-ゖァ-ヴー]+)《([ぁ-ゖァ-ヴー]+)》")


class ReferenceEvidence:
    """One source index per scan, shared read-only by its batches."""

    def __init__(self, by_id: Mapping[int, Line], config: ParserConfig):
        self.config = config
        self.by_id = {
            lid: line for lid, line in by_id.items()
            if line.status != ORPHANED and line.line_type != "choice"
        }
        self.files: dict[int, list[int]] = defaultdict(list)
        self.positions: dict[int, int] = {}
        self.text: dict[int, str] = {}
        self.readings: list[tuple[str, str, str]] = []
        self.companies: list[int] = []
        for line in sorted(self.by_id.values(), key=lambda row: (row.file_id, row.ordinal, row.id)):
            self.positions[line.id] = len(self.files[line.file_id])
            self.files[line.file_id].append(line.id)
            view = mask(line.source_raw or "", config).view
            self.text[line.id] = plain_source(view).replace("\u3000", "").replace("\r", "").replace("\n", "")
            if _COMPANY.search(self.text[line.id]):
                self.companies.append(line.id)
            for match in _READING.finditer(view):
                self.readings.append((*match.groups(), view[match.end():match.end() + 40]))

    def around(self, lid: int, before: int = 1, after: int = 1) -> list[int]:
        ids = self.files[self.by_id[lid].file_id]
        pos = self.positions[lid]
        return ids[max(0, pos - before):pos + after + 1]

    def samples(self, ids: list[int], limit: int) -> list[Sample]:
        # Selected evidence stays source-only; speaker labels make exchanges readable.
        return [Sample(lid, f"#{lid} [{self.by_id[lid].speaker_raw or 'narration'}] {self.text[lid][:180]}", None)
                for lid in list(dict.fromkeys(ids))[:limit]]

    def character(self, cand: SpeakerCandidate, limit: int) -> list[Sample]:
        ids = [lid for lid in cand.line_ids if lid in self.by_id]
        names = {cand.term}
        for prefix, reading, suffix in self.readings:
            # Literal base《reading》 and the masker’s first-character《reading》rest.
            if prefix.endswith(cand.term) or any(
                prefix.endswith(cand.term[:cut]) and suffix.startswith(cand.term[cut:])
                for cut in range(1, len(cand.term))
            ):
                names.add(reading)
        focused: list[int] = []
        for role in _ROLES:
            hits = [(not bool(re.match(r"[、！!？?～ー]", self.text[lid][match.end():])),
                     self.by_id[lid].file_id, self.by_id[lid].ordinal, lid)
                    for lid in ids if (match := role.search(self.text[lid]))]
            if hits:
                focused.append(min(hits)[-1])
        focused.extend([lid for lid in ids if any(name in self.text[lid] for name in names)][:2])
        if not focused:
            return pick_samples(cand, self.by_id, self.config, limit)
        # Retain ordinary speech too: a rare address is not the speaker's entire voice.
        focused = list(dict.fromkeys(focused))[:max(1, limit - 2)]
        nearby = self.around(focused[0])
        ordinary = pick_samples(cand, self.by_id, self.config, limit)
        selected = self.samples(focused + [s.line_id for s in ordinary[:2]] + nearby, limit)
        used = {s.line_id for s in selected}
        return (selected + [s for s in ordinary if s.line_id not in used])[:limit]

    def glossary(self, cand: Candidate, limit: int) -> list[Sample]:
        ids = [lid for lid in cand.line_ids if lid in self.by_id]
        # Tokenization may read 株式会社 plus the name as one larger kanji candidate.
        identifying = next((lid for lid in self.companies if cand.term in self.text[lid]), None)
        if identifying is None:
            return pick_samples(cand, self.by_id, self.config, limit)
        address = next((lid for lid in ids if cand.term + "さん" in self.text[lid]), None)
        focused = [identifying] + ([address] if address is not None else [])
        ordinary = pick_samples(cand, self.by_id, self.config, limit)
        # Keep two existing usages before extra context so drift remains observable.
        selected = self.samples(focused, limit)
        used = {s.line_id for s in selected}
        selected += [s for s in ordinary if s.line_id not in used][:2]
        used = {s.line_id for s in selected}
        nearby = [i for lid in focused for i in self.around(lid) if i not in used]
        selected += self.samples(nearby, max(0, limit - len(selected)))
        selected = selected[:limit]
        used = {s.line_id for s in selected}
        combined = (selected + [s for s in ordinary if s.line_id not in used])[:limit]
        translations = {s.line_id: s.translation for s in ordinary if s.translation}
        return [Sample(s.line_id, s.source, translations.get(s.line_id, s.translation)) for s in combined]

    def relationship(self, *, blocked: bool = False) -> list[Sample]:
        windows: list[tuple[int, int, list[int]]] = []
        for lid, text in self.text.items():
            relations = set(_RELATION.findall(text))
            if not relations or not _QUESTION.search(text):
                continue
            window = self.around(lid, before=8, after=2)
            if any(role.search(self.text[i]) for i in window for role in _ROLES):
                windows.append((-len(relations), lid, window))
        if not windows:
            return []
        _, lid, window = min(windows)
        if blocked:
            # Keep a triggering address and the question together on a reduced retry.
            address = next(i for i in window if any(role.search(self.text[i]) for role in _ROLES))
            window = sorted({address, lid}, key=lambda i: self.positions[i])
        return self.samples(window, 11)
