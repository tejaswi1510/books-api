from pydantic import BaseModel


class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"  # noqa: S105  (the OAuth2 token type name, not a password)
    expires_in: int  # seconds until the token expires


class CurrentUser(BaseModel):
    username: str
    role: str
    authenticated_via: str  # "jwt" or "api_key"
