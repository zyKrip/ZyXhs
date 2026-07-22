from __future__ import annotations

from typing import Any, Optional

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.core.database import get_db
from backend.app.core.deps import get_current_user
from backend.app.models import AiPersona, AutoTask, User

router = APIRouter(prefix="/ai/personas", tags=["ai-personas"])


class PersonaCreateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=64)
    bio: str = Field(default="", max_length=2000)
    tone: str = Field(default="", max_length=512)
    audience: str = Field(default="", max_length=512)
    extra_instruction: str = Field(default="", max_length=2000)


class PersonaUpdateRequest(BaseModel):
    name: Optional[str] = Field(default=None, min_length=1, max_length=64)
    bio: Optional[str] = Field(default=None, max_length=2000)
    tone: Optional[str] = Field(default=None, max_length=512)
    audience: Optional[str] = Field(default=None, max_length=512)
    extra_instruction: Optional[str] = Field(default=None, max_length=2000)


def serialize_persona(persona: AiPersona) -> dict[str, Any]:
    return {
        "id": persona.id,
        "name": persona.name,
        "bio": persona.bio or "",
        "tone": persona.tone or "",
        "audience": persona.audience or "",
        "extra_instruction": persona.extra_instruction or "",
        "created_at": persona.created_at.isoformat(),
    }


def get_owned_persona(db: Session, current_user: User, persona_id: int) -> AiPersona:
    persona = db.scalars(
        select(AiPersona).where(AiPersona.id == persona_id, AiPersona.user_id == current_user.id)
    ).first()
    if persona is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Persona not found")
    return persona


@router.get("")
def list_personas(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    personas = db.scalars(
        select(AiPersona)
        .where(AiPersona.user_id == current_user.id)
        .order_by(AiPersona.created_at.desc(), AiPersona.id.desc())
    ).all()
    return {"items": [serialize_persona(p) for p in personas]}


@router.post("")
def create_persona(
    payload: PersonaCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    persona = AiPersona(
        user_id=current_user.id,
        name=payload.name.strip(),
        bio=payload.bio,
        tone=payload.tone,
        audience=payload.audience,
        extra_instruction=payload.extra_instruction,
    )
    db.add(persona)
    db.commit()
    db.refresh(persona)
    return serialize_persona(persona)


@router.patch("/{persona_id}")
def update_persona(
    persona_id: int,
    payload: PersonaUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    persona = get_owned_persona(db, current_user, persona_id)
    if payload.name is not None:
        persona.name = payload.name.strip()
    if payload.bio is not None:
        persona.bio = payload.bio
    if payload.tone is not None:
        persona.tone = payload.tone
    if payload.audience is not None:
        persona.audience = payload.audience
    if payload.extra_instruction is not None:
        persona.extra_instruction = payload.extra_instruction
    db.commit()
    db.refresh(persona)
    return serialize_persona(persona)


@router.delete("/{persona_id}")
def delete_persona(
    persona_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    persona = get_owned_persona(db, current_user, persona_id)
    # Unbind from auto tasks before deleting
    for task in db.scalars(select(AutoTask).where(AutoTask.persona_id == persona.id)).all():
        task.persona_id = None
    db.delete(persona)
    db.commit()
    return {"id": persona_id, "status": "deleted"}
