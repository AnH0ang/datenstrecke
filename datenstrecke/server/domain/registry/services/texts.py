"""What only a person can say about a model."""

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert

from datenstrecke.server.db import models as m
from datenstrecke.server.db.base import now
from datenstrecke.server.db.session import Session
from datenstrecke.server.domain.registry import schemas as s
from datenstrecke.server.lib.exceptions import ApplicationError


async def card_set(
    session: Session, project: m.Project, node: str, data: s.ModelCardInput, *, actor: m.User
) -> s.ModelCard:
    """What a model is for, whatever its version."""
    known = select(m.Snapshot.id).where(
        m.Snapshot.project_id == project.id, m.Snapshot.node == node, m.Snapshot.kind == "model"
    )
    if await session.scalar(known.limit(1)) is None:
        raise ApplicationError(f"{node} is not a model that was trained", code="not_a_model")
    values = {
        "purpose": data.purpose,
        "limitations": data.limitations,
        "contact": data.contact,
        "edited_by_id": actor.id,
        "updated_at": now(),
    }
    await session.execute(
        insert(m.ModelCard)
        .values(project_id=project.id, node=node, **values)
        .on_conflict_do_update(constraint="model_card_key", set_=values)
    )
    return s.ModelCard(data.purpose, data.limitations, data.contact, actor.label, values["updated_at"])


async def note_set(session: Session, snapshot: m.Snapshot, *, text: str, tags: list[str], actor: m.User) -> s.ModelNote:
    """What people wrote about a version. The same tag twice, or in other letters, counts once."""
    unique = {tag.strip().lower(): tag.strip() for tag in tags if tag.strip()}
    values = {
        "text": text.strip(),
        "tags": list(unique.values()),
        "edited_by_id": actor.id,
        "updated_at": now(),
    }
    await session.execute(
        insert(m.ModelNote)
        .values(snapshot_id=snapshot.id, **values)
        .on_conflict_do_update(index_elements=["snapshot_id"], set_=values)
    )
    return s.ModelNote(values["text"], values["tags"], actor.label, values["updated_at"])
