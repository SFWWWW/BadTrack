"""BadTrack: Low-cost wearable badminton eye-tracking & visual attention comparison toolkit."""

__version__ = "0.1.0"

from badtrack.aoi import (
    ALL_AOIS,
    CORE_TASK_AOIS,
    DOUBLES_AOIS,
    DOUBLES_EXCLUSIVE_AOIS,
    SINGLES_AOIS,
)
from badtrack.models import (
    DynamicAOIBox,
    Fixation,
    GazeSample,
    HitEvent,
    SessionData,
    TrialData,
)

__all__ = [
    "__version__",
    "ALL_AOIS",
    "CORE_TASK_AOIS",
    "SINGLES_AOIS",
    "DOUBLES_AOIS",
    "DOUBLES_EXCLUSIVE_AOIS",
    "DynamicAOIBox",
    "Fixation",
    "GazeSample",
    "HitEvent",
    "TrialData",
    "SessionData",
]
