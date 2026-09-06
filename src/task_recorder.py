"""
task_recorder.py — Autonomous Background CDP Visual Recorder

Captures turn-by-turn visual state of the browser without requiring explicit
agent tool calls. Compiles session video on failure; auto-deletes on success.
"""

import asyncio
import base64
import json
import logging
import os
import shutil
import subprocess
import threading
import time
import urllib.request
from pathlib import Path
from typing import Optional

import websockets

logger = logging.getLogger(__name__)


class TaskVisualRecorder:
    """
    Runs in a background thread alongside the agent runner.
    Periodically samples browser visual frames via Chrome CDP.
    On task completion:
      - Ensures a final fallback screenshot exists (error or review).
      - If failed / blocked: compiles frames into session_recording.mp4.
      - If successful: deletes all frames and video (zero disk waste).
    """

    def __init__(
        self,
        task_id: str,
        task_dir: Path,
        cdp_port: int = 9222,
        sample_interval: float = 2.0,
        fps: int = 2
    ):
        self.task_id = task_id
        self.task_dir = task_dir
        self.cdp_port = cdp_port
        self.sample_interval = sample_interval
        self.fps = fps

        self.frames_dir = task_dir / "frames"
        self.video_path = task_dir / "session_recording.mp4"
        self.latest_frame_path = task_dir / "latest_frame.jpg"

        self._stop_event = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self._frame_count = 0
        self._latest_image_bytes: Optional[bytes] = None

    def start(self) -> None:
        """Starts the background recording loop."""
        self.frames_dir.mkdir(parents=True, exist_ok=True)
        self._stop_event.clear()
        self._thread = threading.Thread(
            target=self._run_loop,
            name=f"Recorder-{self.task_id}",
            daemon=True
        )
        self._thread.start()
        logger.info("[recorder] Visual recording started for task %s", self.task_id)

    def stop(self, status: str, screenshot_review_path: Path, screenshot_error_path: Path) -> Optional[Path]:
        """
        Stops the recording loop, guarantees fallback screenshot,
        and applies the video retention / deletion policy.
        Returns the path to session_recording.mp4 if retained, else None.
        """
        self._stop_event.set()
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=5.0)

        # 1. Guarantee fallback screenshot if agent omitted it
        self._ensure_fallback_screenshot(status, screenshot_review_path, screenshot_error_path)

        # 2. Check success vs failure policy
        is_success = status in ["READY_FOR_REVIEW", "SUBMITTED"]
        if is_success:
            # Per user rule: "delete it if its successful"
            logger.info("[recorder] Task %s succeeded (%s) — purging video frames.", self.task_id, status)
            self._cleanup_frames()
            if self.video_path.exists():
                try:
                    self.video_path.unlink()
                except Exception:
                    pass
            if self.latest_frame_path.exists():
                try:
                    self.latest_frame_path.unlink()
                except Exception:
                    pass
            return None
        else:
            # Failed / Blocked: Compile video for forensic replay
            logger.info("[recorder] Task %s ended with %s — compiling session recording video.", self.task_id, status)
            compiled = self._compile_video()
            # Clean up intermediate raw JPEG frames once video is produced
            if compiled and compiled.exists():
                self._cleanup_frames()
                return compiled
            return None

    def _ensure_fallback_screenshot(
        self,
        status: str,
        screenshot_review_path: Path,
        screenshot_error_path: Path
    ) -> None:
        """Saves latest captured frame as screenshot if the agent didn't produce one."""
        img_bytes = self._latest_image_bytes
        if not img_bytes and self.latest_frame_path.exists():
            try:
                img_bytes = self.latest_frame_path.read_bytes()
            except Exception:
                return

        if not img_bytes:
            return

        is_success = status in ["READY_FOR_REVIEW", "SUBMITTED"]
        target = screenshot_review_path if is_success else screenshot_error_path

        if not target.exists() or target.stat().st_size == 0:
            try:
                target.write_bytes(img_bytes)
                logger.info("[recorder] Auto-saved missing %s from recorder's final frame (%d bytes)", target.name, len(img_bytes))
            except Exception as e:
                logger.warning("[recorder] Failed to write fallback screenshot: %s", e)

    def _run_loop(self) -> None:
        """Thread worker running the async CDP capture loop."""
        asyncio.run(self._async_capture_loop())

    async def _async_capture_loop(self) -> None:
        """Continuously polls CDP for screenshots while _stop_event is not set."""
        while not self._stop_event.is_set():
            try:
                # 1. Discover target page ws URL
                ws_url = self._get_active_page_ws_url()
                if ws_url:
                    async with websockets.connect(ws_url, open_timeout=2.0) as ws:
                        # Capture frame
                        msg = {
                            "id": 1,
                            "method": "Page.captureScreenshot",
                            "params": {"format": "jpeg", "quality": 75}
                        }
                        await ws.send(json.dumps(msg))
                        raw = await asyncio.wait_for(ws.recv(), timeout=3.0)
                        data = json.loads(raw)
                        img_b64 = data.get("result", {}).get("data")
                        if img_b64:
                            img_bytes = base64.b64decode(img_b64)
                            self._latest_image_bytes = img_bytes
                            self._frame_count += 1
                            frame_file = self.frames_dir / f"frame_{self._frame_count:05d}.jpg"
                            frame_file.write_bytes(img_bytes)
                            self.latest_frame_path.write_bytes(img_bytes)
            except Exception as e:
                logger.debug("[recorder] Frame capture tick skipped: %s", e)

            # Wait sample_interval before next capture tick
            for _ in range(int(self.sample_interval * 10)):
                if self._stop_event.is_set():
                    break
                await asyncio.sleep(0.1)

    def _get_active_page_ws_url(self) -> Optional[str]:
        """Queries Chrome CDP /json/list to find the active application page target."""
        try:
            req = urllib.request.Request(f"http://127.0.0.1:{self.cdp_port}/json/list")
            with urllib.request.urlopen(req, timeout=1.5) as resp:
                targets = json.loads(resp.read().decode())
                pages = [t for t in targets if t.get("type") == "page"]
                if pages:
                    # Return the latest or active page
                    return pages[-1].get("webSocketDebuggerUrl")
        except Exception:
            pass
        return None

    def _compile_video(self) -> Optional[Path]:
        """Compiles captured frames into session_recording.mp4 using ffmpeg."""
        if self._frame_count == 0:
            return None

        ffmpeg_exe = shutil.which("ffmpeg")
        if not ffmpeg_exe:
            logger.warning("[recorder] ffmpeg not found on PATH; keeping raw frames.")
            return None

        cmd = [
            ffmpeg_exe,
            "-y",  # Overwrite output
            "-framerate", str(self.fps),
            "-i", str(self.frames_dir / "frame_%05d.jpg"),
            "-c:v", "libx264",
            "-pix_fmt", "yuv420p",
            "-vf", "pad=ceil(iw/2)*2:ceil(ih/2)*2",  # Ensure even dimensions for H.264
            str(self.video_path)
        ]

        try:
            res = subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=60)
            if res.returncode == 0 and self.video_path.exists():
                size_kb = self.video_path.stat().st_size / 1024
                logger.info("[recorder] Successfully compiled %s (%.1f KB from %d frames)", self.video_path.name, size_kb, self._frame_count)
                return self.video_path
            else:
                logger.warning("[recorder] ffmpeg compilation returned code %d", res.returncode)
        except Exception as e:
            logger.error("[recorder] Video compilation failed: %s", e)

        return None

    def _cleanup_frames(self) -> None:
        """Deletes raw frame images directory."""
        if self.frames_dir.exists():
            try:
                shutil.rmtree(str(self.frames_dir), ignore_errors=True)
            except Exception:
                pass
