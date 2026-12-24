import unittest

from watchdog.events import DirModifiedEvent, FileCreatedEvent, FileModifiedEvent

from vyper import watch
from vyper.vyper import Vyper


class TestCustomHandler(unittest.TestCase):
    def test_modified_file_events_are_recorded(self) -> None:
        handler = watch.CustomHandler()
        event = FileModifiedEvent("/tmp/config.yaml")

        handler.on_modified(event)

        self.assertIs(event, handler.get_event())

    def test_created_file_events_are_recorded(self) -> None:
        handler = watch.CustomHandler()
        event = FileCreatedEvent("/tmp/config.yaml")

        handler.on_created(event)

        self.assertIs(event, handler.get_event())

    def test_get_event_clears_the_pending_event(self) -> None:
        handler = watch.CustomHandler()
        handler.on_modified(FileModifiedEvent("/tmp/config.yaml"))

        self.assertIsNotNone(handler.get_event())
        self.assertIsNone(handler.get_event())

    def test_directory_events_are_ignored(self) -> None:
        handler = watch.CustomHandler()
        handler.on_modified(DirModifiedEvent("/tmp"))

        self.assertIsNone(handler.get_event())


class TestWatcher(unittest.TestCase):
    def test_get_watcher_returns_unstarted_thread_watcher(self) -> None:
        v = Vyper()

        watcher = watch.get_watcher("/tmp/config.yaml", v)

        self.assertIsInstance(watcher, watch.ThreadWatcher)
        self.assertEqual("/tmp/config.yaml", watcher.config_file)
        self.assertFalse(watcher.t.is_alive())
