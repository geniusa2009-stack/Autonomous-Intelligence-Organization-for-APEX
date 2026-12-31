"""Per-run memoisation of the two pure, expensive steps (AutoLab v3 efficiency discovery).

`costmodel.redundancy` found that most featurisation and rendering work in co-evolution recomputes identical
inputs. This cache removes that work without changing any result. Keys cover everything the output depends
on: the scenario for `render`; for `featurize`, the text, the gold value of the task's field, the task, and
the lexicon's version (bumped by every `Lexicon.add`). A cache lives for one research run only. Budget
accounting is unchanged: callers still charge their meters as if the work had been done, so equivalence with
uncached runs can be checked exactly (tests/test_autolab_v3.py).
"""

from __future__ import annotations

import json

from apex_one.lab.autolab import dsl
from apex_one.lab.autolab import scenario as SC


class Memo:
    def __init__(self):
        self.r, self.f = {}, {}
        self.stats = {"render_calls": 0, "render_hits": 0, "feat_calls": 0, "feat_hits": 0}

    def render(self, s, pools=None):
        self.stats["render_calls"] += 1
        k = (json.dumps(s.to_json(), sort_keys=True), id(pools))
        if k in self.r:
            self.stats["render_hits"] += 1
        else:
            self.r[k] = SC.render(s, pools)
        return self.r[k]

    def featurize(self, case, task, lex):
        self.stats["feat_calls"] += 1
        k = (case.text, case.gold.get(task.field), task.name, id(lex), getattr(lex, "version", 0))
        if k in self.f:
            self.stats["feat_hits"] += 1
        else:
            self.f[k] = dsl.featurize(case, task, lex)
        return self.f[k]


class NoMemo:
    stats: dict = {}

    @staticmethod
    def render(s, pools=None):
        return SC.render(s, pools)

    @staticmethod
    def featurize(case, task, lex):
        return dsl.featurize(case, task, lex)
