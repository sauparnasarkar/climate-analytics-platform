from fastapi import APIRouter

from .. import climate_loaders as cl
from ..constants import EMISSIONS_START_YEAR
from ..schemas import CoverageResponse

router = APIRouter()


def _temperature_start() -> int | None:
    """First year of the temperature record, from the same provenance entry the correlation endpoints (and so the agent's tools) clip to."""
    try:
        entry = cl.load_provenance().get("temperature_anomaly_annual")
    except cl.ClimateDataUnavailable:
        return None
    coverage = entry.get("coverage") if isinstance(entry, dict) else None
    if isinstance(coverage, (list, tuple)) and coverage and isinstance(coverage[0], int):
        return coverage[0]
    return None


@router.get("/coverage", response_model=CoverageResponse)
def get_coverage():
    return CoverageResponse(emissions_start=EMISSIONS_START_YEAR, temperature_start=_temperature_start())
