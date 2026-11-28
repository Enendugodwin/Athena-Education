"""Model registry - importing this module registers every table on ``Base.metadata``."""

from app.models.ai import AiJob, AiProvider, PromptVersion, TranslationReview
from app.models.chat import ChatMessage, ChatRoom
from app.models.education import (
    AnalystQuery,
    CountryCatalog,
    DatasetRegistry,
    EducationObservation,
    IndicatorCatalog,
    IndicatorInsight,
)
from app.models.identity import (
    AuditLog,
    ClassEnrollment,
    ConsentRecord,
    RefreshToken,
    School,
    SchoolClass,
    SchoolMember,
    Student,
    User,
)
from app.models.language import Language, LanguageCapability, LanguageGlossary, SignLanguageAsset
from app.models.learning import (
    AacBoard,
    AccessibilityProfile,
    Assessment,
    AssessmentItem,
    Intervention,
    LearningSession,
    MasteryRecord,
    Submission,
)
from app.models.lesson import (
    ContentBlock,
    Lesson,
    LessonAsset,
    LessonAssignment,
    LessonChunk,
    LessonTranslation,
    LessonVersion,
)
from app.models.resource import Inventory, Resource, ResourceTransfer, SustainabilityEvent

__all__ = [
    "ChatMessage",
    "ChatRoom",
    "AiJob",
    "AiProvider",
    "PromptVersion",
    "TranslationReview",
    "AuditLog",
    "ClassEnrollment",
    "ConsentRecord",
    "RefreshToken",
    "School",
    "SchoolClass",
    "SchoolMember",
    "Student",
    "User",
    "Language",
    "LanguageCapability",
    "LanguageGlossary",
    "SignLanguageAsset",
    "AacBoard",
    "AccessibilityProfile",
    "Assessment",
    "AssessmentItem",
    "Intervention",
    "LearningSession",
    "MasteryRecord",
    "Submission",
    "ContentBlock",
    "Lesson",
    "LessonAsset",
    "LessonAssignment",
    "LessonChunk",
    "LessonTranslation",
    "LessonVersion",
    "Inventory",
    "Resource",
    "ResourceTransfer",
    "SustainabilityEvent",
]
