import unittest
from browser_collector import CommentTracker

class CommentTrackerTests(unittest.TestCase):
    def test_first_live_comments_after_offline_wait_are_kept(self):
        tracker = CommentTracker(100)
        self.assertEqual(tracker.collect([], 101), [])
        item = {'id': 'first', 'user': 'viewer', 'text': '开播了'}
        self.assertEqual(len(tracker.collect([item], 160)), 1)
        self.assertEqual(tracker.collect([item], 161), [])

    def test_initial_history_and_distinct_identical_messages(self):
        tracker = CommentTracker(100)
        item = {'id': 'history', 'user': 'viewer', 'text': '你好'}
        self.assertEqual(tracker.collect([item], 101), [])
        later = [item, dict(item, id='new1'), dict(item, id='new2')]
        self.assertEqual(len(tracker.collect(later, 102)), 2)

    def test_live_refresh_captures_first_batch(self):
        tracker = CommentTracker(100)
        tracker.primed = True
        self.assertEqual(len(tracker.collect([{'id':'first','user':'viewer','text':'hello'}], 101)), 1)
