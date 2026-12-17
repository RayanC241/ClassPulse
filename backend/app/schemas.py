from pydantic import BaseModel, ConfigDict, Field


class CourseCreate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    code: str = Field(min_length=1, max_length=20)
    title: str = Field(min_length=1, max_length=120)


class JoinRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    join_code: str = Field(min_length=4, max_length=12)