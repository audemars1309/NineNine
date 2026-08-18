"""ORM models package.

Every model module must be imported here so that Alembic autogenerate and
metadata-based table creation see the full schema.
"""

from app.models.conversation import Conversation, Message
from app.models.document import Document, DocumentVersion
from app.models.document_chunk import DocumentChunk
from app.models.enums import MessageRole, ProcessingStatus
from app.models.evaluation import EvaluationResult, EvaluationRun
from app.models.knowledge_base import KnowledgeBase
from app.models.model_configuration import ModelConfiguration
from app.models.telemetry import Budget, QueryTelemetry
from app.models.user import User

__all__ = [
    "User",
    "KnowledgeBase",
    "Document",
    "DocumentVersion",
    "DocumentChunk",
    "ProcessingStatus",
    "Conversation",
    "Message",
    "MessageRole",
    "ModelConfiguration",
    "QueryTelemetry",
    "Budget",
    "EvaluationRun",
    "EvaluationResult",
]
