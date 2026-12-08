from datetime import datetime
from urllib.parse import urlparse

from pydantic import AwareDatetime, BaseModel, Field, field_validator

from ..config import OFFICIAL_DOMAINS


class OfficialAdvisory(BaseModel):
    """A classification copied by the user from an official bulletin."""
    name: str = Field(min_length=1, max_length=80)
    level: int = Field(ge=4, le=5, description="4 = depression, 5 = tropical storm or stronger")
    lat: float = Field(ge=-40, le=40)
    lon: float = Field(ge=30, le=120)
    issued_at: AwareDatetime
    valid_until: AwareDatetime
    source_url: str

    @field_validator("source_url")
    @classmethod
    def official_only(cls, v: str) -> str:
        u = urlparse(v)
        host = u.hostname or ""
        if u.scheme != "https" or not any(host == d or host.endswith("." + d) for d in OFFICIAL_DOMAINS):
            raise ValueError(f"source_url must be https on one of {OFFICIAL_DOMAINS}")
        return v
