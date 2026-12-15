from __future__ import annotations

from sqlalchemy import ForeignKey, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin


class Menu(Base, TimestampMixin):
    """A navigable module in the app shell (e.g. "Placement CRM"). Which
    roles can see a given menu is entirely data-driven via RoleMenu — Super
    Admin assigns menus to roles instead of a role list being hardcoded into
    the Angular nav template."""
    __tablename__ = "menus"

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(60), unique=True, nullable=False)
    label: Mapped[str] = mapped_column(String(120), nullable=False)
    route_path: Mapped[str] = mapped_column(String(150), nullable=False)
    sort_order: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    role_menus: Mapped[list["RoleMenu"]] = relationship(back_populates="menu", cascade="all, delete-orphan")


class RoleMenu(Base):
    __tablename__ = "role_menus"
    __table_args__ = (UniqueConstraint("role_id", "menu_id", name="uq_role_menu"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    role_id: Mapped[int] = mapped_column(ForeignKey("roles.id", ondelete="CASCADE"), nullable=False)
    menu_id: Mapped[int] = mapped_column(ForeignKey("menus.id", ondelete="CASCADE"), nullable=False)

    role: Mapped["Role"] = relationship()  # noqa: F821
    menu: Mapped["Menu"] = relationship(back_populates="role_menus")
