"""
Browser Subsystem V3 - Execution Queue

Manages sequential execution of browser operations.
Prevents concurrent Playwright operations that could cause state corruption.
"""

import asyncio
from typing import Callable, Any, Optional, Dict
from dataclasses import dataclass
from datetime import datetime
import time


@dataclass
class QueueItem:
    """A single item in the execution queue."""
    task_id: str
    action: str
    func: Callable
    args: tuple
    kwargs: dict
    timestamp: datetime
    priority: int = 0  # Higher priority = executed first
    
    def __lt__(self, other):
        """Compare for priority queue."""
        return self.priority > other.priority


class BrowserQueue:
    """
    Queue for sequential browser operation execution.
    
    Ensures that only one Playwright operation runs at a time,
    preventing state corruption and race conditions.
    """
    
    def __init__(self, max_size: int = 100, timeout: int = 120):
        """
        Initialize browser queue.
        
        Args:
            max_size: Maximum queue size
            timeout: Default timeout for queue operations (seconds)
        """
        self._queue: asyncio.Queue = asyncio.Queue(maxsize=max_size)
        self._max_size = max_size
        self._timeout = timeout
        self._task_counter = 0
        self._processing = False
        self._current_task: Optional[QueueItem] = None
        
        # Statistics
        self._total_enqueued = 0
        self._total_processed = 0
        self._total_failed = 0
        self._total_timeout = 0
    
    async def enqueue(
        self,
        action: str,
        func: Callable,
        args: tuple = (),
        kwargs: Optional[dict] = None,
        priority: int = 0,
    ) -> str:
        """
        Enqueue a browser operation.
        
        Args:
            action: Description of the action
            func: Function to execute
            args: Positional arguments for the function
            kwargs: Keyword arguments for the function
            priority: Priority (higher = executed first)
            
        Returns:
            Task ID for tracking
            
        Raises:
            QueueTimeoutError: If queue is full and timeout expires
        """
        self._task_counter += 1
        task_id = f"task_{self._task_counter}"
        
        item = QueueItem(
            task_id=task_id,
            action=action,
            func=func,
            args=args,
            kwargs=kwargs or {},
            timestamp=datetime.now(),
            priority=priority,
        )
        
        try:
            await asyncio.wait_for(self._queue.put(item), timeout=self._timeout)
            self._total_enqueued += 1
            return task_id
        except asyncio.TimeoutError:
            self._total_timeout += 1
            from browser.v3.exceptions import QueueTimeoutError
            raise QueueTimeoutError(f"Queue timeout after {self._timeout}s")
    
    async def dequeue(self, timeout: Optional[int] = None) -> Optional[QueueItem]:
        """
        Dequeue the next task.
        
        Args:
            timeout: Timeout in seconds (uses default if None)
            
        Returns:
            QueueItem or None if timeout
        """
        timeout = timeout or self._timeout
        try:
            item = await asyncio.wait_for(self._queue.get(), timeout=timeout)
            self._current_task = item
            self._processing = True
            return item
        except asyncio.TimeoutError:
            return None
    
    def complete_task(self, success: bool = True):
        """
        Mark the current task as complete.
        
        Args:
            success: Whether the task succeeded
        """
        if self._current_task:
            self._total_processed += 1
            if not success:
                self._total_failed += 1
            self._current_task = None
            self._processing = False
        self._queue.task_done()
    
    def get_current_task(self) -> Optional[QueueItem]:
        """Get the currently processing task."""
        return self._current_task
    
    def is_processing(self) -> bool:
        """Check if a task is currently being processed."""
        return self._processing
    
    def get_queue_length(self) -> int:
        """Get current queue length."""
        return self._queue.qsize()
    
    def is_empty(self) -> bool:
        """Check if queue is empty."""
        return self._queue.empty()
    
    def is_full(self) -> bool:
        """Check if queue is full."""
        return self._queue.full()
    
    async def clear(self):
        """Clear all pending tasks."""
        while not self._queue.empty():
            try:
                self._queue.get_nowait()
                self._queue.task_done()
            except asyncio.QueueEmpty:
                break
        self._current_task = None
        self._processing = False
    
    def get_statistics(self) -> Dict[str, Any]:
        """
        Get queue statistics.
        
        Returns:
            Dictionary with queue statistics
        """
        return {
            "queue_length": self._queue.qsize(),
            "max_size": self._max_size,
            "is_processing": self._processing,
            "current_task": self._current_task.action if self._current_task else None,
            "total_enqueued": self._total_enqueued,
            "total_processed": self._total_processed,
            "total_failed": self._total_failed,
            "success_rate": (
                (self._total_processed - self._total_failed) / max(self._total_processed, 1)
                if self._total_processed > 0 else 1.0
            ),
            "pending_count": self._queue.qsize(),
        }
    
    async def wait_until_empty(self, timeout: Optional[int] = None) -> bool:
        """
        Wait until queue is empty.
        
        Args:
            timeout: Maximum wait time in seconds
            
        Returns:
            True if queue emptied, False if timeout
        """
        timeout = timeout or self._timeout
        start = time.time()
        
        while time.time() - start < timeout:
            if self.is_empty() and not self.is_processing():
                return True
            await asyncio.sleep(0.1)
        
        return False
    
    async def reset(self):
        """Reset queue state."""
        await self.clear()
        self._task_counter = 0
        self._total_enqueued = 0
        self._total_processed = 0
        self._total_failed = 0
        self._total_timeout = 0
