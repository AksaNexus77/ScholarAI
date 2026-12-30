"""Application preparation use cases (Model 16).

Creates an application for a cycle, snapshots it into immutable versions,
derives a checklist and document mapping from the cycle's requirements and the
student's genuine data, and produces drafts that contain only stored profile
information. Every draft field records its origin so no content is fabricated.
"""

from __future__ import annotations

import hashlib
import json
import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from scholar.core.errors import ProblemException
from scholar.modules.applications.domain.preparation import (
    Requirement,
    StudentFacts,
    build_checklist,
    draft_from_facts,
    progress,
)
from scholar.modules.applications.infrastructure.models import (
    Application,
    ApplicationField,
    ApplicationVersion,
)
from scholar.modules.profiles.infrastructure.models import (
    AcademicRecord,
    LanguageQualification,
    StudentProfile,
)
from scholar.modules.scholarships.infrastructure.models import (
    ScholarshipCycle,
    ScholarshipRequirement,
)


def _hash(payload: dict[str, object]) -> str:
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


class PreparationService:
    def __init__(self, session: Session) -> None:
        self._session = session

    def _get_cycle(self, cycle_id: uuid.UUID) -> ScholarshipCycle:
        cycle = self._session.get(ScholarshipCycle, cycle_id)
        if cycle is None:
            raise ProblemException(404, "cycle_not_found", "Scholarship cycle not found.")
        return cycle

    def _requirements(self, cycle: ScholarshipCycle) -> list[ScholarshipRequirement]:
        return list(
            self._session.scalars(
                select(ScholarshipRequirement)
                .where(ScholarshipRequirement.cycle_id == cycle.id)
                .order_by(ScholarshipRequirement.kind)
            )
        )

    def _facts(self, user_id: uuid.UUID) -> StudentFacts:
        profile = self._session.scalar(
            select(StudentProfile).where(StudentProfile.user_id == user_id)
        )
        latest = self._session.scalar(
            select(AcademicRecord)
            .where(AcademicRecord.user_id == user_id)
            .order_by(AcademicRecord.end_date.desc())
            .limit(1)
        )
        language_tests: list[dict[str, object]] = [
            {
                "test": q.test,
                "score": float(q.overall_score) if q.overall_score is not None else None,
            }
            for q in self._session.scalars(
                select(LanguageQualification).where(LanguageQualification.user_id == user_id)
            )
        ]
        document_types: list[str] = []
        # Use the student's own documents from the documents module.
        from scholar.modules.documents.infrastructure.models import StudentDocument

        document_types = [
            str(category)
            for category in self._session.scalars(
                select(StudentDocument.category)
                .where(
                    StudentDocument.user_id == user_id,
                    StudentDocument.deleted_at.is_(None),
                    StudentDocument.current_version_id.is_not(None),
                )
                .limit(100)
            )
        ]
        return StudentFacts(
            name=getattr(profile, "full_name", None) or getattr(profile, "name", None),
            degree_level=latest.level if latest is not None else None,
            fields=[],
            gpa=float(latest.grade) if latest is not None and latest.grade is not None else None,
            gpa_scale=(
                float(latest.scale) if latest is not None and latest.scale is not None else None
            ),
            language_tests=language_tests,
            document_types=document_types,
        )

    def ensure_application(self, *, user_id: uuid.UUID, cycle_id: uuid.UUID) -> Application:
        self._get_cycle(cycle_id)  # validate the cycle exists
        application = self._session.scalar(
            select(Application).where(
                Application.user_id == user_id, Application.cycle_id == cycle_id
            )
        )
        if application is not None:
            return application
        application = Application(user_id=user_id, cycle_id=cycle_id, status="preparing")
        self._session.add(application)
        self._session.flush()
        return application

    def snapshot(self, *, application_id: uuid.UUID) -> ApplicationVersion:
        """Create an immutable version snapshot with genuine profile-derived fields."""
        application = self._session.get(Application, application_id)
        if application is None:
            raise ProblemException(404, "application_not_found", "Application not found.")
        last_number = self._session.scalar(
            select(ApplicationVersion.number)
            .where(ApplicationVersion.application_id == application_id)
            .order_by(ApplicationVersion.number.desc())
            .limit(1)
        )
        number = (last_number or 0) + 1
        facts = self._facts(application.user_id)
        cycle = self._session.get(ScholarshipCycle, application.cycle_id)
        assert cycle is not None  # noqa: S101

        fields: list[dict[str, object]] = []

        def _field(key: str, label: str, value: dict[str, object], origin: str) -> None:
            fields.append({"key": key, "label": label, "value": value, "origin": origin})

        if facts.name:
            _field("full_name", "Full name", {"value": facts.name}, "profile")
        if facts.degree_level:
            _field(
                "degree_level",
                "Degree level",
                {"value": facts.degree_level},
                "profile",
            )
        if facts.gpa is not None:
            _field(
                "gpa",
                "GPA",
                {"value": facts.gpa, "scale": facts.gpa_scale},
                "profile",
            )
        motivation = draft_from_facts(facts, kind="motivation_letter")
        _field("motivation_letter", "Motivation letter", {"text": motivation.text}, "ai_draft")

        payload = {
            "application_id": str(application_id),
            "number": number,
            "fields": fields,
        }
        version = ApplicationVersion(
            application_id=application_id,
            user_id=application.user_id,
            number=number,
            hash=_hash(payload),
            destination={"fields": fields},
        )
        self._session.add(version)
        self._session.flush()
        # Persist the field rows with provenance.
        for field_data in fields:
            self._session.add(
                ApplicationField(
                    version_id=version.id,
                    user_id=application.user_id,
                    key=str(field_data["key"]),
                    label=str(field_data["label"]),
                    value=field_data["value"],
                    origin=str(field_data["origin"]),
                )
            )
        self._session.flush()
        # A new version is a material change: void approvals for older versions.
        from scholar.modules.applications.application.approval_service import ApprovalService

        ApprovalService(self._session).void_for_new_version(
            application_id=application_id,
            keep_version_id=version.id,
            user_id=application.user_id,
        )
        return version

    def prepare(self, *, user_id: uuid.UUID, cycle_id: uuid.UUID) -> dict[str, object]:
        """Ensure an application, snapshot it, and return checklist/progress/draft."""
        application = self.ensure_application(user_id=user_id, cycle_id=cycle_id)
        version = self.snapshot(application_id=application.id)
        cycle = self._get_cycle(cycle_id)
        requirements = [Requirement(kind=r.kind, rule=r.rule) for r in self._requirements(cycle)]
        facts = self._facts(user_id)
        items = build_checklist(requirements, facts)
        satisfied, total = progress(items)
        application.status = (
            "ready_for_review" if satisfied == total and total > 0 else "missing_information"
        )
        self._session.flush()
        return {
            "application_id": str(application.id),
            "cycle_id": str(cycle_id),
            "status": application.status,
            "version_number": version.number,
            "version_hash": version.hash,
            "checklist": [
                {
                    "key": item.key,
                    "label": item.label,
                    "satisfied": item.satisfied,
                    "missing": item.missing,
                }
                for item in items
            ],
            "progress": {"satisfied": satisfied, "total": total},
            "drafts": [
                {
                    "key": draft.key,
                    "label": draft.label,
                    "text": draft.text,
                    "origin": draft.origin,
                }
                for draft in [
                    draft_from_facts(facts, kind="motivation_letter"),
                    draft_from_facts(facts, kind="statement_of_purpose"),
                ]
            ],
        }

    def versions(self, *, application_id: uuid.UUID, user_id: uuid.UUID) -> list[dict[str, object]]:
        rows = list(
            self._session.scalars(
                select(ApplicationVersion)
                .where(
                    ApplicationVersion.application_id == application_id,
                    ApplicationVersion.user_id == user_id,
                )
                .order_by(ApplicationVersion.number)
            )
        )
        return [
            {
                "id": str(version.id),
                "number": version.number,
                "hash": version.hash,
                "created_at": version.created_at.isoformat(),
            }
            for version in rows
        ]
