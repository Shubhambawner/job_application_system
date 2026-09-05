import json
from pathlib import Path
from src.db import JobDatabase
from src.file_store import LayeredFileStore

BASE_DIR = Path(__file__).resolve().parent.parent
AUDIT_FILE = BASE_DIR / "logs" / "audit_trail.json"


def migrate():
    db = JobDatabase()
    file_store = LayeredFileStore()

    if not AUDIT_FILE.exists():
        print("No audit_trail.json found to migrate.")
        return

    records = json.loads(AUDIT_FILE.read_text(encoding="utf-8"))
    print(f"Migrating {len(records)} legacy records into SQLite...")

    for r in records:
        task_id = r.get("id") or f"task_{int(Path(r.get('screenshot_path', 'default')).stem.split('_')[-1] if '_' in r.get('screenshot_path', '') else 1)}"
        job_url = r.get("job_url", "")
        portal_family = r.get("portal_family", "generic")
        mode = r.get("mode", "test")
        status = r.get("status", "READY_FOR_REVIEW")
        duration = r.get("duration_seconds", 0)
        usage = r.get("usage", {})
        cost_usd = r.get("cost_usd", 0)
        summary = r.get("summary", "")

        # 1. Create task in DB
        db.create_task(
            task_id=task_id,
            job_url=job_url,
            portal_family=portal_family,
            mode=mode,
            status=status
        )

        # 2. Update task details
        db.update_task_progress(
            task_id=task_id,
            status=status,
            duration_seconds=duration,
            usage=usage,
            cost_usd=cost_usd,
            summary=summary
        )

        # 3. Migrate screenshot to layered file store
        legacy_screenshot = r.get("screenshot_path")
        if legacy_screenshot:
            src_path = BASE_DIR / legacy_screenshot
            if src_path.exists():
                dest = file_store.store_file(task_id, "screenshot_review.png", src_path)
                db.add_task_artifact(
                    task_id=task_id,
                    artifact_type="screenshot_review",
                    file_name="screenshot_review.png",
                    relative_path=f"artifacts/{task_id}/screenshot_review.png"
                )

    print("Migration to SQLite jobs.db and layered artifacts/ complete!")


if __name__ == "__main__":
    migrate()
