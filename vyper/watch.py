from __future__ import annotations

import os
import threading
import time
from typing import TYPE_CHECKING

from watchdog.events import FileSystemEvent, FileSystemEventHandler
from watchdog.observers import Observer

if TYPE_CHECKING:
    from .vyper import Vyper


class CustomHandler(FileSystemEventHandler):
    current_event: FileSystemEvent | None = None

    def process(self, event: FileSystemEvent) -> None:
        if not event.is_directory:
            self.current_event = event

    def on_modified(self, event: FileSystemEvent) -> None:
        self.process(event)

    def on_created(self, event: FileSystemEvent) -> None:
        self.process(event)

    def get_event(self) -> FileSystemEvent | None:
        current_event = self.current_event
        self.current_event = None
        return current_event


class BaseWatcher:
    def __init__(self, config_file: str, v: Vyper) -> None:
        self.handler = CustomHandler()
        self.config_file = config_file
        self.directory = os.path.dirname(os.path.realpath(config_file))
        self.v = v

    def watch_path(self) -> None:
        observer = Observer()
        observer.schedule(self.handler, self.directory)
        observer.start()
        try:
            while True:
                event = self.event
                if event is not None and event.src_path == self.config_file:
                    self.v.read_in_config()
                    if self.v._on_config_change is not None:
                        self.v._on_config_change()
                time.sleep(1)
        except KeyboardInterrupt:
            observer.stop()
        observer.join()

    @property
    def event(self) -> FileSystemEvent | None:
        return self.handler.get_event()


class ThreadWatcher(BaseWatcher):
    def __init__(self, config_file: str, v: Vyper) -> None:
        super().__init__(config_file, v)
        self.t = threading.Thread(target=self.watch_path, daemon=True)

    def start(self) -> None:
        self.t.start()


def get_watcher(config_file: str, v: Vyper) -> ThreadWatcher:
    return ThreadWatcher(config_file, v)
