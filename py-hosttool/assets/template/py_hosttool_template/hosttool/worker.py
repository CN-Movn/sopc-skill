"""后台任务线程：GUI 线程零阻塞、进度/日志流式回传、可取消。

契约（改动前请读 references/architecture_workflow.md）：

- `execute()` 只在工作线程内运行，不得触碰任何 QWidget；
- 取消通过线程安全的 `threading.Event` 传递，不依赖 `terminate()`；
- 结果只以 signals 返回：`finished_ok`、`failed`、`cancelled` 三者互斥；
- 外部工具链输出写入临时文件后再增量读取，避免管道缓冲导致假死；
- 调用方在窗口关闭时必须先 `request_cancel()` 再 `wait()`，并处理超时。
"""
from __future__ import annotations

import os
import subprocess
import tempfile
import threading
import time
from pathlib import Path
from typing import Callable, Sequence

from PySide6.QtCore import QThread, Signal


class JobCancelled(RuntimeError):
    """由 `cancel_cb` 触发的取消；与业务失败分开处理。"""


class JobWorker(QThread):
    progress = Signal(int, str)
    log_line = Signal(str)
    finished_ok = Signal(object)
    failed = Signal(str)
    cancelled = Signal()

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._cancel_event = threading.Event()

    def request_cancel(self) -> None:
        self._cancel_event.set()

    def is_cancelled(self) -> bool:
        return self._cancel_event.is_set()

    def execute(self, progress, log, is_cancelled) -> object:
        raise NotImplementedError

    def run(self) -> None:
        try:
            result = self.execute(
                lambda pct, msg: self.progress.emit(int(pct), str(msg)),
                lambda line: self.log_line.emit(str(line)),
                self.is_cancelled,
            )
            if self.is_cancelled():
                self.cancelled.emit()
            else:
                self.progress.emit(100, "完成")
                self.finished_ok.emit(result)
        except JobCancelled:
            self.cancelled.emit()
        except Exception as exc:  # noqa: BLE001 - 统一收敛到 failed 信号
            self.failed.emit(str(exc))


def _kill_process_tree(proc: subprocess.Popen) -> None:
    """终止进程及其子孙进程（`cmd.exe /c *.bat` 场景必须）。"""
    if os.name == "nt":
        try:
            subprocess.run(
                ["taskkill", "/T", "/F", "/PID", str(proc.pid)],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                timeout=5,
                check=False,
            )
        except OSError:
            pass
    if proc.poll() is None:
        proc.terminate()
    try:
        proc.wait(timeout=3)
    except subprocess.TimeoutExpired:
        proc.kill()
        try:
            proc.wait(timeout=2)
        except (subprocess.TimeoutExpired, OSError):
            pass


def stream_process(
    command: Sequence[str | Path],
    *,
    cwd: str | Path,
    log_cb: Callable[[str], None] | None = None,
    cancel_cb: Callable[[], bool] | None = None,
    env: dict[str, str] | None = None,
    check: bool = True,
    poll_seconds: float = 0.1,
) -> int:
    """运行外部 CLI，把增量输出按行交给 `log_cb`，支持取消。

    使用临时文件而不是管道承接 stdout：外部工具可能长时间不输出或输出巨量日志，
    管道缓冲区填满会让子进程阻塞，而"没有输出可读"又会让等待循环挂住。
    """
    argv = [str(item) for item in command]
    work_dir = Path(cwd)
    work_dir.mkdir(parents=True, exist_ok=True)
    handle, name = tempfile.mkstemp(prefix="hosttool-cli-", suffix=".log")
    os.close(handle)
    log_path = Path(name)
    creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0
    child_env = {**os.environ, **(env or {})}
    child_env.setdefault("TEMP", str(work_dir))
    child_env.setdefault("TMP", str(work_dir))
    proc: subprocess.Popen | None = None
    try:
        with log_path.open("w+", encoding="utf-8", errors="replace") as stream:
            proc = subprocess.Popen(
                argv,
                cwd=str(work_dir),
                env=child_env,
                stdout=stream,
                stderr=subprocess.STDOUT,
                creationflags=creationflags,
            )
            position = 0
            while proc.poll() is None:
                if cancel_cb is not None and cancel_cb():
                    _kill_process_tree(proc)
                    raise JobCancelled("用户已取消外部工具执行")
                stream.flush()
                stream.seek(position)
                chunk = stream.read()
                position = stream.tell()
                if chunk and log_cb is not None:
                    for line in chunk.splitlines():
                        if line.strip():
                            log_cb(line.rstrip())
                time.sleep(poll_seconds)
            stream.flush()
            stream.seek(position)
            tail = stream.read()
            if tail and log_cb is not None:
                for line in tail.splitlines():
                    if line.strip():
                        log_cb(line.rstrip())
        code = proc.returncode
        if check and code != 0:
            raise RuntimeError(f"外部工具退出码 {code}，请查看日志详情")
        return int(code or 0)
    finally:
        if proc is not None and proc.poll() is None:
            _kill_process_tree(proc)
        log_path.unlink(missing_ok=True)
