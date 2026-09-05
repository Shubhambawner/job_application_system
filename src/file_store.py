import shutil
from pathlib import Path
from typing import List, Dict, Any, Optional

DEFAULT_ARTIFACTS_DIR = Path(__file__).resolve().parent.parent / "artifacts"


class LayeredFileStore:
    """Manages layered filesystem artifacts partitioned cleanly per task ID and categories."""

    def __init__(self, base_dir: Path = DEFAULT_ARTIFACTS_DIR):
        self.base_dir = base_dir
        self.base_dir.mkdir(parents=True, exist_ok=True)

    def get_task_dir(self, task_id: str, category: Optional[str] = None) -> Path:
        """Returns the dedicated directory for a task or a subcategory layer within the task."""
        task_dir = self.base_dir / task_id
        if category:
            task_dir = task_dir / category
        task_dir.mkdir(parents=True, exist_ok=True)
        return task_dir

    def get_artifact_path(self, task_id: str, filename_or_relpath: str, category: Optional[str] = None) -> Path:
        """Returns the full path to a specific artifact under a task (and optional category)."""
        target_dir = self.get_task_dir(task_id, category=category)
        path = target_dir / filename_or_relpath
        path.parent.mkdir(parents=True, exist_ok=True)
        return path

    def store_file(
        self,
        task_id: str,
        filename_or_relpath: str,
        source_path_or_bytes: Any,
        category: Optional[str] = None
    ) -> Path:
        """Stores a file or copy from source into the task's layered directory."""
        dest_path = self.get_artifact_path(task_id, filename_or_relpath, category=category)
        if isinstance(source_path_or_bytes, (str, Path)):
            src = Path(source_path_or_bytes)
            if src.exists() and src.resolve() != dest_path.resolve():
                shutil.copy2(src, dest_path)
        elif isinstance(source_path_or_bytes, bytes):
            dest_path.write_bytes(source_path_or_bytes)
        elif isinstance(source_path_or_bytes, str):
            dest_path.write_text(source_path_or_bytes, encoding="utf-8")
        return dest_path

    def list_task_files(self, task_id: str) -> List[Dict[str, Any]]:
        """Recursively lists all files stored for a given task across all layers/subdirectories."""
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
