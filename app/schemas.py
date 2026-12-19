from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, SecretStr, StrictBool, StringConstraints, model_validator

Username = Annotated[str, StringConstraints(pattern=r"^[a-z][a-z0-9_-]{2,31}$")]
Role = Literal["admin", "support", "viewer"]
Subject = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=150)]
Description = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=3200)]
TicketID = Annotated[int, Field(gt=0, lt=2**63)]


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Login(Input):
    username: Username
    password: SecretStr = Field(min_length=1, max_length=256)


class Account(Login):
    role: Role
    password: SecretStr = Field(min_length=12, max_length=256)

    @model_validator(mode="after")
    def strong_enough(self):
        if not self.password.get_secret_value().strip():
            raise ValueError("Mot de passe vide")
        return self


class PasswordChange(Input):
    current_password: SecretStr = Field(min_length=1, max_length=256)
    new_password: SecretStr = Field(min_length=12, max_length=256)

    @model_validator(mode="after")
    def different(self):
        if not self.new_password.get_secret_value().strip() or self.new_password == self.current_password:
            raise ValueError("Choisissez un nouveau mot de passe différent de l’ancien.")
        return self


class ChangeAccount(Input):
    role: Role | None = None
    active: StrictBool | None = None


class Ticket(Input):
    subject: Subject
    description: Description


class EditTicket(Input):
    subject: Subject | None = None
    description: Description | None = None


class AgentRequest(Input):
    request: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)]
    review_id: UUID | None = None


class Verdict(Input):
    approve: StrictBool


class StatusRequest(Input):
    status: Literal["open", "in_progress", "resolved", "closed"]
    review_id: UUID | None = None
