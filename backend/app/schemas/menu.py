from pydantic import BaseModel, ConfigDict


class MenuOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    code: str
    label: str
    route_path: str
    sort_order: int


class RoleOut(BaseModel):
    id: int
    code: str
    name: str


class RoleMenuMatrixOut(BaseModel):
    """Everything the Super Admin's Menu Access screen needs in one call:
    every configurable role, every menu, and which menus each role
    currently has — a role/menu checkbox grid renders straight from this."""
    roles: list[RoleOut]
    menus: list[MenuOut]
    assignments: dict[str, list[str]]  # role code -> list of menu codes


class UpdateRoleMenusIn(BaseModel):
    menu_codes: list[str]
