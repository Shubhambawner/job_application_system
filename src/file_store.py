import logging
import shutil
from pathlib import Path
from typing import List, Dict, Any, Optional, Union

from .s3_store import S3Store

logger = logging.getLogger(__name__)

DEFAULT_ARTIFACTS_DIR = Path(__file__).resolve().parent.parent / "artifacts"


class LayeredFileStore:
    """
    Manages task artifacts across both local disk staging (required for Playwright browser file upload)
    and Cloudflare R2 S3-compatible cloud storage (for persistent remote access).
    """

    def __init__(self, base_dir: Path = DEFAULT_ARTIFACTS_DIR):
        self.base_dir = base_dir
        self.base_dir.mkdir(parents=True, exist_ok=True)
        try:
            self.s3 = S3Store()
        except Exception as e:
            logger.warning("S3Store initialization notice: %s", e)
            self.s3 = None

    def get_task_dir(self, task_id: str, category: Optional[str] = None) -> Path:
        """Returns the dedicated local directory for a task."""
        task_dir = self.base_dir / task_id
        if category:
            task_dir = task_dir / category
        task_dir.mkdir(parents=True, exist_ok=True)
        return task_dir

    def get_artifact_path(self, task_id: str, filename_or_relpath: str, category: Optional[str] = None) -> Path:
        """Returns the full local path to a specific artifact under a task."""
        target_dir = self.get_task_dir(task_id, category=category)
        path = target_dir / filename_or_relpath
        path.parent.mkdir(parents=True, exist_ok=True)
        return path

    def store_file(
        self,
        task_id: str,
        filename_or_relpath: str,
        source_path_or_bytes: Any,
        category: Optional[str] = None,
        sync_to_s3: bool = True
    ) -> Path:
        """Stores a file locally and mirrors it to Cloudflare R2 cloud storage."""
        dest_path = self.get_artifact_path(task_id, filename_or_relpath, category=category)
        if isinstance(source_path_or_bytes, bytes):
            dest_path.write_bytes(source_path_or_bytes)
        elif isinstance(source_path_or_bytes, Path):
            src = source_path_or_bytes
            if src.exists() and src.resolve() != dest_path.resolve():
                shutil.copy2(src, dest_path)
        elif isinstance(source_path_or_bytes, str):
            # A string is either a filesystem path or inline text content - a
            # multi-line string can't be a path, so only treat single-line,
            # existing paths as a path; everything else is written as text.
            src = Path(source_path_or_bytes)
            if "\n" not in source_path_or_bytes and src.exists() and src.resolve() != dest_path.resolve():
                shutil.copy2(src, dest_path)
            else:
                dest_path.write_text(source_path_or_bytes, encoding="utf-8")

        # Sync to Cloudflare R2 S3 in background/sync
        if sync_to_s3 and self.s3 and dest_path.exists():
            try:
                self.s3.upload_file(task_id, filename_or_relpath, dest_path)
            except Exception as e:
                logger.warning("Failed to mirror %s to Cloudflare S3: %s", filename_or_relpath, e)

        return dest_path

    def resolve_resume(self, task_id: str, resume_source: Optional[str] = None) -> Path:
        """
        Resolves candidate resume for a task.
        If resume_source is a remote URL or S3 key (e.g. from Cloudflare R2 bucket),
        downloads it to local task artifacts. If local path, copies it.
        Returns the absolute local Path ready for Playwright ATS file upload.
        """
        dest_path = self.get_task_dir(task_id) / "resume.pdf"

        if resume_source:
            source_str = str(resume_source).strip()
            # Check if remote URL or S3 key
            if source_str.startswith(("http://", "https://", "s3://")) or (self.s3 and "jobsearch/" in source_str):
                if self.s3:
                    self.s3.download_file(source_str, dest_path)
                else:
                    import urllib.request
                    req = urllib.request.Request(source_str, headers={"User-Agent": "JobAgent/2.0"})
                    with urllib.request.urlopen(req) as resp:
                        dest_path.write_bytes(resp.read())
                # Mirror to R2 under this task
                if self.s3:
                    try:
                        self.s3.upload_file(task_id, "resume.pdf", dest_path)
                    except Exception:
                        pass
                return dest_path

            # Check if local file path
            local_src = Path(source_str)
            if local_src.exists() and local_src.is_file():
                return self.store_file(task_id, "resume.pdf", local_src)

        # Fallback to standard profile resume
        fallback_path = Path(__file__).resolve().parent.parent / "static" / "resume.pdf"
        if fallback_path.exists():
            return self.store_file(task_id, "resume.pdf", fallback_path)

        return dest_path

    def list_task_files(self, task_id: str) -> List[Dict[str, Any]]:
        """Recursively lists all files stored for a given task across all layers."""
        task_root = self.base_dir / task_id
        if not task_root.exists():
            return []
        files = []
        for p in task_root.rglob("*"):
            if p.is_file():
                rel_to_task = p.relative_to(task_root).as_posix()
                rel_to_artifacts = p.relative_to(self.base_dir).as_posix()
                files.append({
                    "file_name": p.name,
                    "layer": p.parent.name if p.parent != task_root else "root",
                    "relative_task_path": rel_to_task,
                    "relative_path": f"artifacts/{rel_to_artifacts}",
                    "size_bytes": p.stat().st_size
                })
        return files
