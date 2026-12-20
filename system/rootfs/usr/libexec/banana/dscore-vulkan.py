#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Run standalone DSCore on the existing offline, scoped BananaOS Mali runtime."""
import importlib.util
import os
from pathlib import Path
import signal
import subprocess
import sys
import tarfile
import threading

from port_gpu import PortGPU, PortProcesses


def offline_mali(log, logfile):
    path = Path(__file__).with_name("duckstation-supervisor.py")
    spec = importlib.util.spec_from_file_location("dscore_shared_mali", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    # Retain the board's normal power governor. No download or driver payload
    # of our own; use the same pinned firmware runtime as the other emulators.
    return module.MaliSession(log, logfile, allow_download=False, tune_power=False)


def log(message):
    print("DSCore Vulkan:", message, file=sys.stderr, flush=True)


def session(args, *, data=Path("/data"), run_dir=Path("/run/banana"),
            gpu_factory=PortGPU, processes_factory=PortProcesses, spawn=subprocess.Popen):
    stopped = threading.Event()
    child = None
    lease = None
    processes = None
    rc = 76

    def stop(_signum, _frame):
        stopped.set()

    handlers = {sig: signal.signal(sig, stop)
                for sig in (signal.SIGHUP, signal.SIGINT, signal.SIGTERM)}
    try:
        try:
            with os.fdopen(os.dup(sys.stderr.fileno()), "wb", buffering=0) as out:
                try:
                    processes = processes_factory(log)
                    lease = gpu_factory(data, "dscorelatest", log, out, run_dir=run_dir,
                                        session_factory=offline_mali)
                    lease.driver = "mali"
                    env = lease.start(os.environ.copy(), stopped.is_set)
                    if not stopped.is_set():
                        log("using Mali ICD with BananaOS SDL")
                        child = spawn(args, env=env, start_new_session=True)
                        while not stopped.is_set():
                            value = child.poll()
                            if value is not None:
                                rc = value if value >= 0 else 128 - value
                                break
                            stopped.wait(.05)
                except (OSError, RuntimeError, ValueError, KeyError,
                        tarfile.TarError, subprocess.TimeoutExpired) as error:
                    log(("not started: " if child is None else "execution error: ") + str(error))
                    rc = 76 if child is None else 74
                finally:
                    restore_error = False
                    if child is not None:
                        try:
                            # Reap all children before returning the GPU to the shell/UI.
                            processes.cleanup(child)
                            child.wait(timeout=2)
                        except (OSError, RuntimeError, subprocess.TimeoutExpired) as error:
                            log("process cleanup failed: " + str(error))
                            restore_error = True
                    # As in port-supervisor, do not unload a driver under a surviving child.
                    if lease is not None and not restore_error:
                        try:
                            lease.close()
                        except (OSError, RuntimeError) as error:
                            log("Panfrost restore failed: " + str(error))
                            restore_error = True
                    if restore_error:
                        rc = 74
        except OSError as error:
            log("not started: " + str(error))
            rc = 76
        return 143 if stopped.is_set() else rc
    finally:
        for sig, previous in handlers.items():
            signal.signal(sig, previous)


if __name__ == "__main__":
    sys.exit(session(sys.argv[1:]) if len(sys.argv) > 1 else 2)
