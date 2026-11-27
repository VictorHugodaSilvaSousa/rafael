from __future__ import annotations

import asyncio

import pytest

from rafael.core.lifecycle import Lifecycle
from rafael.core.supervisor import TaskSupervisor


class Recorder:
    def __init__(self, name: str, events: list[str], *, fail_start: bool = False,
                 fail_stop: bool = False, hang_stop: bool = False) -> None:
        self.name = name
        self._events = events
        self._fail_start = fail_start
        self._fail_stop = fail_stop
        self._hang_stop = hang_stop

    async def start(self) -> None:
        if self._fail_start:
            raise RuntimeError(f"{self.name} start failed")
        self._events.append(f"start:{self.name}")

    async def stop(self) -> None:
        if self._hang_stop:
            await asyncio.sleep(10)
        if self._fail_stop:
            raise RuntimeError(f"{self.name} stop failed")
        self._events.append(f"stop:{self.name}")


async def test_start_in_order_stop_in_reverse() -> None:
    events: list[str] = []
    lc = Lifecycle()
    for name in ("a", "b", "c"):
        lc.add(Recorder(name, events))
    async with lc:
        assert lc.running
    assert events == ["start:a", "start:b", "start:c", "stop:c", "stop:b", "stop:a"]
    assert not lc.running


async def test_failed_start_rolls_back_started_components() -> None:
    events: list[str] = []
    lc = Lifecycle()
    lc.add(Recorder("a", events))
    lc.add(Recorder("b", events, fail_start=True))
    lc.add(Recorder("c", events))
    with pytest.raises(RuntimeError, match="b start failed"):
        await lc.start()
    assert events == ["start:a", "stop:a"]
    assert not lc.running


async def test_stop_failures_are_reported_not_swallowed_and_others_still_stop() -> None:
    events: list[str] = []
    lc = Lifecycle(stop_timeout_seconds=0.05)
    lc.add(Recorder("a", events))
    lc.add(Recorder("b", events, fail_stop=True))
    lc.add(Recorder("c", events, hang_stop=True))
    await lc.start()
    with pytest.raises(ExceptionGroup) as info:
        await lc.stop()
    assert len(info.value.exceptions) == 2
    assert "stop:a" in events


async def test_cannot_add_after_start() -> None:
    lc = Lifecycle()
    lc.add(Recorder("a", []))
    async with lc:
        with pytest.raises(RuntimeError):
            lc.add(Recorder("b", []))


async def test_supervisor_records_failures_and_cancels_on_stop() -> None:
    sup = TaskSupervisor()
    await sup.start()
    started = asyncio.Event()

    async def forever() -> None:
        started.set()
        await asyncio.sleep(3600)

    async def boom() -> None:
        raise ValueError("falha proposital")

    sup.spawn("forever", forever)
    sup.spawn("boom", boom)
    await started.wait()
    await asyncio.sleep(0)
    assert [f.task_name for f in sup.failures] == ["boom"]
    assert sup.active_tasks == ("forever",)

    await sup.stop()
    assert sup.active_tasks == ()
    leftover = [t for t in asyncio.all_tasks() if t.get_name().startswith("rafael:")]
    assert leftover == []
    with pytest.raises(RuntimeError):
        sup.spawn("late", forever)


async def test_supervisor_reports_tasks_that_ignore_cancellation() -> None:
    sup = TaskSupervisor(stop_timeout_seconds=0.05)
    await sup.start()
    release = asyncio.Event()

    async def stubborn() -> None:
        while not release.is_set():
            try:
                await asyncio.sleep(3600)
            except asyncio.CancelledError:
                continue

    sup.spawn("stubborn", stubborn)
    await asyncio.sleep(0)
    with pytest.raises(TimeoutError, match="stubborn"):
        await sup.stop()
    release.set()
    for task in asyncio.all_tasks():
        if task.get_name() == "rafael:stubborn":
            task.cancel()
            await asyncio.wait([task], timeout=1)
