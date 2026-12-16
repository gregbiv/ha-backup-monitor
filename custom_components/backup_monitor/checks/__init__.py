"""All checks. A new one only has to be added here."""

from .base import Check
from .entity import ExistingEntity
from .files import FolderCopy, NewestFile
from .report import StatusFile
from .webhook import Webhook

CHECKS: dict[str, type[Check]] = {
    "newest_file": NewestFile,
    "folder_copy": FolderCopy,
    "webhook": Webhook,
    "status_file": StatusFile,
    "entity": ExistingEntity,
}
