"""
Browser Subsystem V3 - Queue Tests
"""

import unittest
import time
from browser.v3.queue import BrowserQueue, QueueItem
from browser.v3.exceptions import QueueTimeoutError


class TestQueueItem(unittest.TestCase):
    """Test QueueItem dataclass."""
    
    def test_queue_item_creation(self):
        """Test creating a queue item."""
        item = QueueItem(
            task_id="task1",
            action="navigate",
            func=lambda: None,
            args=(),
            kwargs={},
            timestamp=None,
            priority=0,
        )
        
        self.assertEqual(item.task_id, "task1")
        self.assertEqual(item.action, "navigate")
        self.assertEqual(item.priority, 0)
    
    def test_queue_item_comparison(self):
        """Test queue item comparison for priority."""
        item1 = QueueItem("task1", "action1", lambda: None, (), {}, None, priority=50)
        item2 = QueueItem("task2", "action2", lambda: None, (), {}, None, priority=100)
        
        # Higher priority should be "less than" for priority queue
        self.assertTrue(item2 < item1)


class TestBrowserQueue(unittest.TestCase):
    """Test BrowserQueue class."""
    
    def setUp(self):
        """Set up test fixtures."""
        self.queue = BrowserQueue(max_size=100, timeout=5)
    
    def tearDown(self):
        """Clean up after tests."""
        self.queue.clear()
    
    def test_enqueue(self):
        """Test enqueuing a task."""
        task_id = self.queue.enqueue("navigate", lambda: "result")
        
        self.assertEqual(self.queue.get_queue_length(), 1)
        self.assertTrue(task_id.startswith("task_"))
    
    def test_enqueue_with_priority(self):
        """Test enqueuing with priority."""
        self.queue.enqueue("low", lambda: None, priority=10)
        self.queue.enqueue("high", lambda: None, priority=100)
        
        self.assertEqual(self.queue.get_queue_length(), 2)
    
    def test_dequeue(self):
        """Test dequeuing a task."""
        self.queue.enqueue("navigate", lambda: "result")
        
        item = self.queue.dequeue(timeout=1)
        
        self.assertIsNotNone(item)
        self.assertEqual(item.action, "navigate")
    
    def test_dequeue_timeout(self):
        """Test dequeuing with timeout on empty queue."""
        item = self.queue.dequeue(timeout=0.1)
        
        self.assertIsNone(item)
    
    def test_complete_task(self):
        """Test completing a task."""
        self.queue.enqueue("navigate", lambda: "result")
        self.queue.dequeue()
        
        self.queue.complete_task(success=True)
        
        self.assertEqual(self.queue.get_queue_length(), 0)
    
    def test_complete_task_with_failure(self):
        """Test completing a task with failure."""
        self.queue.enqueue("navigate", lambda: "result")
        self.queue.dequeue()
        
        self.queue.complete_task(success=False)
        
        stats = self.queue.get_statistics()
        self.assertEqual(stats["total_failed"], 1)
    
    def test_current_task(self):
        """Test getting current task."""
        self.queue.enqueue("navigate", lambda: "result")
        self.queue.dequeue()
        
        current = self.queue.get_current_task()
        
        self.assertIsNotNone(current)
        self.assertEqual(current.action, "navigate")
    
    def test_is_processing(self):
        """Test processing state."""
        self.assertFalse(self.queue.is_processing())
        
        self.queue.enqueue("navigate", lambda: "result")
        self.queue.dequeue()
        
        self.assertTrue(self.queue.is_processing())
        
        self.queue.complete_task()
        self.assertFalse(self.queue.is_processing())
    
    def test_queue_length(self):
        """Test queue length."""
        self.assertEqual(self.queue.get_queue_length(), 0)
        
        self.queue.enqueue("task1", lambda: None)
        self.queue.enqueue("task2", lambda: None)
        
        self.assertEqual(self.queue.get_queue_length(), 2)
    
    def test_is_empty(self):
        """Test empty check."""
        self.assertTrue(self.queue.is_empty())
        
        self.queue.enqueue("task", lambda: None)
        self.assertFalse(self.queue.is_empty())
    
    def test_clear(self):
        """Test clearing queue."""
        self.queue.enqueue("task1", lambda: None)
        self.queue.enqueue("task2", lambda: None)
        
        self.queue.clear()
        
        self.assertTrue(self.queue.is_empty())
        self.assertEqual(self.queue.get_queue_length(), 0)
    
    def test_statistics(self):
        """Test queue statistics."""
        self.queue.enqueue("task1", lambda: None)
        self.queue.enqueue("task2", lambda: None)
        
        stats = self.queue.get_statistics()
        
        self.assertEqual(stats["queue_length"], 2)
        self.assertEqual(stats["max_size"], 100)
        self.assertEqual(stats["total_enqueued"], 2)
    
    def test_success_rate(self):
        """Test success rate calculation."""
        self.queue.enqueue("task1", lambda: None)
        self.queue.dequeue()
        self.queue.complete_task(success=True)
        
        self.queue.enqueue("task2", lambda: None)
        self.queue.dequeue()
        self.queue.complete_task(success=False)
        
        stats = self.queue.get_statistics()
        self.assertEqual(stats["success_rate"], 0.5)
    
    def test_wait_until_empty(self):
        """Test waiting until queue is empty."""
        self.queue.enqueue("task", lambda: None)
        self.queue.dequeue()
        self.queue.complete_task()
        
        result = self.queue.wait_until_empty(timeout=1)
        self.assertTrue(result)
    
    def test_wait_until_empty_timeout(self):
        """Test wait until empty with timeout."""
        self.queue.enqueue("task", lambda: None)
        
        result = self.queue.wait_until_empty(timeout=0.1)
        self.assertFalse(result)
    
    def test_reset(self):
        """Test resetting queue."""
        self.queue.enqueue("task", lambda: None)
        self.queue.dequeue()
        
        self.queue.reset()
        
        stats = self.queue.get_statistics()
        self.assertEqual(stats["total_enqueued"], 0)
        self.assertEqual(stats["queue_length"], 0)


if __name__ == "__main__":
    unittest.main()
