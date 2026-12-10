"""The jobs of every bid: finished ones are answered for a while, then forgotten; a running one never is."""

import threading
import time

from fact_extractor.bid.jobs import Jobs, Outcome


def wait_until(check, seconds=5.0):
    end = time.monotonic() + seconds
    while time.monotonic() < end and not check():
        time.sleep(0.01)
    assert check()


def test_a_finished_job_is_forgotten_after_the_keep_time_and_a_running_one_never():
    jobs = Jobs(keep=60)
    old = jobs.submit("a", lambda note: Outcome("ok", ""))
    wait_until(lambda: jobs.get(old).status == "done")
    jobs.get(old).ended = time.monotonic() - 61
    release = threading.Event()
    new = jobs.submit("b", lambda note: (release.wait(5), Outcome("ok", ""))[1])
    assert jobs.get(old) is None and jobs.get(new).status == "running"
    release.set()
    wait_until(lambda: jobs.get(new).status == "done")
    jobs.get(new).ended = time.monotonic() - 10
    jobs.submit("c", lambda note: Outcome("ok", ""))
    assert jobs.get(new).result == "ok"  # finished 10 s ago: still answered
