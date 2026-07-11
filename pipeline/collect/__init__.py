"""Job posting collectors (pipeline module 1: collect).

Every collector subclasses BaseCollector (see base.py for the record shape
and the fetch/parse contract). The registry below is how the orchestrator
looks up a collector by name.
"""
from .adzuna import AdzunaCollector
from .arbeitnow import ArbeitnowCollector
from .base import BaseCollector
from .kaggle_linkedin import KaggleLinkedinCollector
from .remotive import RemotiveCollector

COLLECTORS = {
    cls.source: cls
    for cls in (
        RemotiveCollector,
        ArbeitnowCollector,
        AdzunaCollector,
        KaggleLinkedinCollector,
    )
}
