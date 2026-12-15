from pydantic import BaseModel, Field


class LinkedInConfigOut(BaseModel):
    is_configured: bool
    client_id: str | None = None
    redirect_uri: str


class LinkedInConfigUpdate(BaseModel):
    client_id: str = Field(min_length=1, max_length=200)
    client_secret: str = Field(min_length=1, max_length=500)


class LinkedInAuthorizeUrlOut(BaseModel):
    authorize_url: str
