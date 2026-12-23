import uuid
from typing import Literal

from pydantic import EmailStr, Field, SecretStr

from app.core.schemas import Input, Output

Role = Literal["store", "sales", "supervisor"]


class LoginIn(Input):
    email: EmailStr
    password: SecretStr = Field(min_length=1, max_length=200)


class RefreshIn(Input):
    refresh_token: SecretStr = Field(min_length=1, max_length=500)


class OrganizationOut(Output):
    id: uuid.UUID
    name: str
    area: str
    warehouse_name: str


class StoreRef(Output):
    id: uuid.UUID
    name: str


class RouteRef(Output):
    id: uuid.UUID
    name: str


class UserOut(Output):
    id: uuid.UUID
    name: str
    email: str
    role: Role = Field(description="Tentukan beranda dari field ini setelah login.")
    organization: OrganizationOut
    store: StoreRef | None = Field(description="Hanya terisi untuk role store.")
    route: RouteRef | None = Field(description="Rute kerja; hanya terisi untuk role sales.")


class SessionOut(Output):
    access_token: str
    refresh_token: str = Field(description="Sekali pakai: simpan yang baru setelah refresh.")
    token_type: Literal["bearer"] = "bearer"  # noqa: S105
    expires_in: int = Field(description="Umur access_token dalam detik.")
    user: UserOut
