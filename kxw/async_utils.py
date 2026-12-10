"""后台任务小工具：把阻塞调用丢到 Qt 线程池，结果回到主线程。"""

from __future__ import annotations

from typing import Callable

from PySide6.QtCore import QObject, QRunnable, QThreadPool, Signal


class _Signals(QObject):
    done = Signal(object)
    failed = Signal(str)
    finished = Signal()


class _Task(QRunnable):
    def __init__(self, fn: Callable, args: tuple, kwargs: dict):
        super().__init__()
        self.setAutoDelete(False)
        self.fn = fn
        self.args = args
        self.kwargs = kwargs
        self.signals = _Signals()

    def run(self) -> None:  # noqa: D401 - QRunnable 接口
        try:
            result = self.fn(*self.args, **self.kwargs)
        except Exception as exc:  # 所有异常都转成可读文本
            message = str(exc) or exc.__class__.__name__
            self._safe_emit(self.signals.failed, message)
        else:
            self._safe_emit(self.signals.done, result)
        finally:
            self._safe_emit(self.signals.finished)

    @staticmethod
    def _safe_emit(signal, *args) -> None:
        """窗口关闭时底层 QObject 可能已销毁，忽略这类竞态。"""
        try:
            signal.emit(*args)
        except RuntimeError:
            pass


_LIVE: set[_Task] = set()


def pool() -> QThreadPool:
    return QThreadPool.globalInstance()


def run_async(
    fn: Callable,
    on_done: Callable | None = None,
    on_error: Callable | None = None,
    on_finished: Callable | None = None,
) -> _Task:
    task = _Task(fn, (), {})
    _LIVE.add(task)
    if on_done is not None:
        task.signals.done.connect(on_done)
    if on_error is not None:
        task.signals.failed.connect(on_error)
    if on_finished is not None:
        task.signals.finished.connect(on_finished)
    task.signals.finished.connect(lambda t=task: _LIVE.discard(t))
    pool().start(task)
    return task