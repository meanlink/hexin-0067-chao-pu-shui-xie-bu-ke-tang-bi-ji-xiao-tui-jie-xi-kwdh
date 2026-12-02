from typing import Annotated

from pydantic import BaseModel, Field, StringConstraints, model_validator

Code = Annotated[str, Field(min_length=3, max_length=30, pattern=r"^[A-Z0-9]+(?:-[A-Z0-9]+)*$")]
Contrast = Annotated[int, Field(ge=0, le=1000)]
Note = Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=160)]
BatchNote = Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=160)]


class BookingIn(BaseModel):
    reference: Code
    zone_code: Code
    next_group: Code
    departing_group: Code
    vent_open: bool
    stroke_layers: int = Field(ge=1, le=4)

    @model_validator(mode="after")
    def groups_change(self):
        if self.next_group == self.departing_group:
            raise ValueError("A handover needs distinct incoming and departing groups")
        return self


class FadeIn(BaseModel):
    minute: int = Field(ge=1, le=45)
    contrasts: list[Contrast] = Field(min_length=3, max_length=5)
    adjacent_wet: bool


class DividerIn(BaseModel):
    minute: int = Field(ge=1, le=44)
    divider_code: Code


class AcceptIn(BaseModel):
    receiving_group: Code
    note: Note


class ObservationIn(BaseModel):
    minute: int = Field(ge=0, le=45)
    visible: bool
    adjacent_wet: bool = False


class PracticeRunIn(BaseModel):
    code: Code
    weave: str = Field(pattern=r"^(open|dense)$")
    vent_open: bool
    stroke_layers: int = Field(ge=1, le=4)
    origin: str = Field(default="makeup", pattern=r"^(original|makeup)$")
    observations: list[ObservationIn] = Field(min_length=1, max_length=20)

    @model_validator(mode="after")
    def minutes_in_order_and_unique(self):
        minutes = [row.minute for row in self.observations]
        if len(set(minutes)) != len(minutes):
            raise ValueError("Each practice minute can only be observed once")
        if minutes != sorted(minutes):
            raise ValueError("Practice observations must be recorded in minute order")
        return self


class ModelBatchIn(BaseModel):
    code: Code
    note: BatchNote | None = None
