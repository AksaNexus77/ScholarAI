"""ScholarAI background worker package.

Thin Celery adapters and Beat schedules live here. Process roles are started
from the repository root with ``celery -A workers.celery_app worker`` and
``celery -A workers.celery_app beat``. Business rules stay in the backend
modules under ``apps/api/src/scholar``.
"""
