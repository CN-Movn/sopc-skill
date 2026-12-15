"""后台任务与外部进程：进度、失败收敛、取消和日志流。"""
import sys

from PySide6.QtWidgets import QApplication

from hosttool.worker import JobCancelled, JobWorker, stream_process


def _app() -> QApplication:
    return QApplication.instance() or QApplication([])


class _SuccessJob(JobWorker):
    def execute(self, progress, log, is_cancelled):
        progress(50, "半程")
        log("step")
        return {"value": 42}


class _FailureJob(JobWorker):
    def execute(self, progress, log, is_cancelled):
        raise RuntimeError("boom")


class _CancelJob(JobWorker):
    def execute(self, progress, log, is_cancelled):
        while not is_cancelled():
            self.msleep(10)
        raise JobCancelled("cancelled")


def test_worker_reports_success_progress_and_log():
    app = _app()
    job = _SuccessJob()
    progress, logs, results = [], [], []
    job.progress.connect(lambda pct, msg: progress.append((pct, msg)))
    job.log_line.connect(logs.append)
    job.finished_ok.connect(results.append)
    job.start()
    assert job.wait(5000) is True
    for _ in range(10):
        app.processEvents()
    assert results == [{"value": 42}]
    assert ("50", "半程")[0] and progress[0][0] == 50
    assert logs == ["step"]
    assert progress[-1] == (100, "完成")


def test_worker_converges_failure_to_signal():
    app = _app()
    job = _FailureJob()
    errors = []
    job.failed.connect(errors.append)
    job.start()
    assert job.wait(5000) is True
    for _ in range(10):
        app.processEvents()
    assert errors == ["boom"]


def test_worker_cancel_emits_cancelled_only():
    app = _app()
    job = _CancelJob()
    cancelled, results = [], []
    job.cancelled.connect(lambda: cancelled.append(True))
    job.finished_ok.connect(results.append)
    job.start()
    job.request_cancel()
    assert job.wait(5000) is True
    for _ in range(10):
        app.processEvents()
    assert cancelled == [True]
    assert results == []


def test_stream_process_forwards_lines(tmp_path):
    lines = []
    code = stream_process(
        [sys.executable, "-c", "print('alpha'); print('beta')"],
        cwd=tmp_path,
        log_cb=lines.append,
    )
    assert code == 0
    assert "alpha" in lines
    assert "beta" in lines


def test_stream_process_nonzero_raises_when_checked(tmp_path):
    try:
        stream_process(
            [sys.executable, "-c", "import sys; sys.exit(3)"],
            cwd=tmp_path,
        )
    except RuntimeError as exc:
        assert "退出码 3" in str(exc)
    else:  # pragma: no cover - 明确失败而不是静默通过
        raise AssertionError("非零退出码应抛 RuntimeError")
