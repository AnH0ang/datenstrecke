from datenstrecke.registry.models import ModelNote
from datenstrecke.runs.models import Snapshot
from datenstrecke.users.models import User


def model_note_set(*, snapshot: Snapshot, text: str, tags: list[str], actor: User) -> ModelNote:
    """What people wrote about a version. The same tag twice, or in other letters, counts once."""
    unique = {tag.strip().lower(): tag.strip() for tag in tags if tag.strip()}
    values = {"text": text.strip(), "tags": list(unique.values()), "edited_by": actor}
    note = ModelNote(snapshot=snapshot, **values)
    note.full_clean(exclude=["snapshot"])
    return ModelNote.objects.update_or_create(snapshot=snapshot, defaults=values)[0]
