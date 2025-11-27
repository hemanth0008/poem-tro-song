import os
from typing import Dict, List, Optional

import config

SUPPORTED_EXTS = config.SUPPORTED_EXTS

class SampleIndex:
    def __init__(self, root: str):
        self.root = root
        self.index: Dict[str, List[str]] = {}
        self._scan()

    def _scan(self) -> None:
        if not os.path.isdir(self.root):
            return
        for dirpath, _, filenames in os.walk(self.root):
            for fn in filenames:
                ext = os.path.splitext(fn)[1].lower()
                if ext not in SUPPORTED_EXTS:
                    continue
                path = os.path.join(dirpath, fn)
                # instrument is folder name directly under root, e.g. root/piano/C3.wav
                rel = os.path.relpath(path, self.root)
                parts = rel.split(os.sep)
                if not parts:
                    continue
                instrument = parts[0].lower()
                self.index.setdefault(instrument, []).append(path)
        # sort paths for determinism
        for k in list(self.index.keys()):
            self.index[k].sort()

    def find_best_sample(self, instrument: str) -> Optional[str]:
        if not instrument:
            return None
        inst = instrument.lower()
        # exact instrument folder
        if inst in self.index and self.index[inst]:
            return self.index[inst][0]
        # fuzzy: pick any containing the name
        for key in self.index:
            if inst in key and self.index[key]:
                return self.index[key][0]
        return None


def build_index(samples_root: str) -> SampleIndex:
    return SampleIndex(samples_root)
