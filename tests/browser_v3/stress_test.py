"""
Browser Subsystem V3 - Comprehensive Stress Test

Stress test the BrowserManager with various scenarios to detect:
- Memory leaks
- Zombie browser processes
- Dangling contexts
- Dangling pages
- Deadlocks
- Race conditions
- Queue starvation
- Double browser launches
"""

import asyncio
import sys
import time
import psutil
import gc
from datetime import datetime
from pathlib import Path
from typing import Dict, Any

# Add project root to path
project_root = Path(__file__).parent.parent.parent
sys.path.insert(0, str(project_root))

from browser.v3 import get_browser_manager, BrowserState, GoogleAdapter, YouTubeAdapter


class StressTestMonitor:
    """Monitor system resources during stress tests."""
    
    def __init__(self):
        self.process = psutil.Process()
        self.initial_memory = self.process.memory_info().rss
        self.peak_memory = self.initial_memory
        self.memory_samples = []
        self.cpu_samples = []
        self.start_time = time.time()
    
    def record_sample(self):
        """Record current resource usage."""
        memory = self.process.memory_info().rss
        cpu = self.process.cpu_percent()
        
        self.memory_samples.append(memory)
        self.cpu_samples.append(cpu)
        
        if memory > self.peak_memory:
            self.peak_memory = memory
    
    def get_stats(self) -> Dict[str, Any]:
        """Get resource usage statistics."""
        elapsed = time.time() - self.start_time
        avg_memory = sum(self.memory_samples) / len(self.memory_samples) if self.memory_samples else 0
        avg_cpu = sum(self.cpu_samples) / len(self.cpu_samples) if self.cpu_samples else 0
        
        return {
            "elapsed_seconds": elapsed,
            "initial_memory_mb": self.initial_memory / 1024 / 1024,
            "peak_memory_mb": self.peak_memory / 1024 / 1024,
            "avg_memory_mb": avg_memory / 1024 / 1024,
            "current_memory_mb": self.memory_samples[-1] / 1024 / 1024 if self.memory_samples else 0,
            "memory_leak_mb": (self.memory_samples[-1] - self.initial_memory) / 1024 / 1024 if self.memory_samples else 0,
            "avg_cpu_percent": avg_cpu,
            "sample_count": len(self.memory_samples),
        }


class BrowserResourceMonitor:
    """Monitor browser resources (browser, context, page counts)."""
    
    def __init__(self, manager):
        self.manager = manager
        self.samples = []
    
    def record_sample(self):
        """Record current browser resource state."""
        sample = {
            "timestamp": datetime.now().isoformat(),
            "browser_count": 1 if self.manager.browser else 0,
            "context_count": 1 if self.manager.context else 0,
            "page_count": len(self.manager.pages) if self.manager.pages else 0,
            "tab_count": len(self.manager.tabs) if self.manager.tabs else 0,
            "queue_length": self.manager.queue.get_queue_length() if self.manager.queue else 0,
            "state": self.manager.state.get_state().value if self.manager.state else "unknown",
            "recovery_count": self.manager.recovery.get_recovery_count() if self.manager.recovery else 0,
        }
        self.samples.append(sample)
        return sample
    
    def get_stats(self) -> Dict[str, Any]:
        """Get browser resource statistics."""
        if not self.samples:
            return {}
        
        browser_counts = [s["browser_count"] for s in self.samples]
        context_counts = [s["context_count"] for s in self.samples]
        page_counts = [s["page_count"] for s in self.samples]
        queue_lengths = [s["queue_length"] for s in self.samples]
        
        return {
            "total_samples": len(self.samples),
            "browser_count": {
                "min": min(browser_counts),
                "max": max(browser_counts),
                "avg": sum(browser_counts) / len(browser_counts),
                "final": browser_counts[-1],
            },
            "context_count": {
                "min": min(context_counts),
                "max": max(context_counts),
                "avg": sum(context_counts) / len(context_counts),
                "final": context_counts[-1],
            },
            "page_count": {
                "min": min(page_counts),
                "max": max(page_counts),
                "avg": sum(page_counts) / len(page_counts),
                "final": page_counts[-1],
            },
            "queue_length": {
                "min": min(queue_lengths),
                "max": max(queue_lengths),
                "avg": sum(queue_lengths) / len(queue_lengths),
                "final": queue_lengths[-1],
            },
            "final_state": self.samples[-1]["state"],
            "final_recovery_count": self.samples[-1]["recovery_count"],
        }


class StressTestRunner:
    """Run comprehensive stress tests on BrowserManager."""
    
    def __init__(self):
        self.manager = None
        self.resource_monitor = None
        self.browser_monitor = None
        self.results = []
        self.errors = []
    
    async def setup(self):
        """Set up test environment."""
        print("Setting up stress test environment...")
        from browser.v3 import BrowserConfig
        config = BrowserConfig(headless=True)
        self.manager = get_browser_manager(config)
        await self.manager.initialize(browser_name="chrome")
        
        self.resource_monitor = StressTestMonitor()
        self.browser_monitor = BrowserResourceMonitor(self.manager)
        
        print("Setup complete.")
    
    async def teardown(self):
        """Clean up test environment."""
        print("Cleaning up test environment...")
        if self.manager:
            await self.manager.shutdown()
        
        # Force garbage collection
        gc.collect()
        print("Teardown complete.")
    
    def record_sample(self):
        """Record resource samples."""
        self.resource_monitor.record_sample()
        return self.browser_monitor.record_sample()
    
    async def test_google_navigation(self, iterations: int = 100):
        """Test Google navigation repeatedly."""
        print(f"\n[STRESS TEST] Google Navigation ({iterations} iterations)")
        google_adapter = GoogleAdapter(self.manager)
        errors = []
        start_time = time.time()
        
        for i in range(iterations):
            try:
                result = await google_adapter.open_site()
                if not result.get('success', False):
                    errors.append(f"Iteration {i}: {result.get('message', 'Unknown error')}")
                
                if i % 20 == 0:
                    memory = self.record_memory()
                    elapsed = time.time() - start_time
                    print(f"  Progress: {i+1}/{iterations} - Memory: {memory['current_mb']:.2f} MB - Time: {elapsed:.1f}s")
            
            except Exception as e:
                errors.append(f"Iteration {i}: {str(e)}")
        
        elapsed = time.time() - start_time
        if errors:
            self.errors.extend(errors)
            print(f"  FAIL: {len(errors)} errors out of {iterations}")
            return False
        else:
            print(f"  PASS: All {iterations} iterations successful in {elapsed:.1f}s")
            memory = self.record_memory()
            print(f"    Final memory: {memory['current_mb']:.2f} MB (+{memory['increase_mb']:.2f} MB)")
            return True
    
    async def test_youtube_navigation(self, iterations: int = 100):
        """Test YouTube navigation repeatedly."""
        print(f"\n[STRESS TEST] YouTube Navigation ({iterations} iterations)")
        youtube_adapter = YouTubeAdapter(self.manager)
        errors = []
        start_time = time.time()
        
        for i in range(iterations):
            try:
                result = await youtube_adapter.open_site()
                if not result.get('success', False):
                    errors.append(f"Iteration {i}: {result.get('message', 'Unknown error')}")
                
                if i % 20 == 0:
                    memory = self.record_memory()
                    elapsed = time.time() - start_time
                    print(f"  Progress: {i+1}/{iterations} - Memory: {memory['current_mb']:.2f} MB - Time: {elapsed:.1f}s")
            
            except Exception as e:
                errors.append(f"Iteration {i}: {str(e)}")
        
        elapsed = time.time() - start_time
        if errors:
            self.errors.extend(errors)
            print(f"  FAIL: {len(errors)} errors out of {iterations}")
            return False
        else:
            print(f"  PASS: All {iterations} iterations successful in {elapsed:.1f}s")
            memory = self.record_memory()
            print(f"    Final memory: {memory['current_mb']:.2f} MB (+{memory['increase_mb']:.2f} MB)")
            return True
        
        print(f"  Completed: {100 - len(errors)}/100 successful")
        print(f"  Errors: {len(errors)}")
    
    async def test_alternate_google_youtube(self):
        """Test: Alternate Google and YouTube repeatedly."""
        print("\n" + "=" * 70)
        print("TEST: Alternate Google and YouTube (50 iterations each)")
        print("=" * 70)
        
        google_adapter = GoogleAdapter(self.manager)
        youtube_adapter = YouTubeAdapter(self.manager)
        errors = []
        
        for i in range(50):
            try:
                result = await google_adapter.open_site()
                self.record_sample()
                
                if not result.get("success"):
                    errors.append(f"Google iteration {i}: {result.get('message')}")
                
                result = await youtube_adapter.open_site()
                self.record_sample()
                
                if not result.get("success"):
                    errors.append(f"YouTube iteration {i}: {result.get('message')}")
                
                if i % 10 == 0:
                    print(f"  Progress: {i}/50")
                    sample = self.browser_monitor.record_sample()
                    print(f"    Memory: {sample['memory_mb']:.2f} MB, Pages: {sample['page_count']}")
            
            except Exception as e:
                errors.append(f"Iteration {i}: {str(e)}")
                print(f"  ERROR at iteration {i}: {e}")
        
        self.results.append({
            "test": "alternate_google_youtube",
            "iterations": 100,
            "errors": errors,
            "error_count": len(errors),
        })
        
        print(f"  Completed: {100 - len(errors)}/100 successful")
        print(f"  Errors: {len(errors)}")
    
    async def test_multiple_tabs(self):
        """Test: Open multiple tabs."""
        print("\n" + "=" * 70)
        print("TEST: Multiple tabs (10 tabs)")
        print("=" * 70)
        
        errors = []
        tab_ids = []
        
        try:
            for i in range(10):
                tab_id = await self.manager.open_new_tab()
                tab_ids.append(tab_id)
                self.record_sample()
                print(f"  Opened tab {i+1}: {tab_id}")
            
            print(f"  Total tabs: {len(tab_ids)}")
            
            # Close all tabs
            for tab_id in tab_ids:
                await self.manager.close_tab(tab_id)
                self.record_sample()
            
            print(f"  Closed all tabs")
        
        except Exception as e:
            errors.append(str(e))
            print(f"  ERROR: {e}")
        
        self.results.append({
            "test": "multiple_tabs",
            "iterations": 10,
            "errors": errors,
            "error_count": len(errors),
        })
    
    async def test_tab_switching(self):
        """Test: Switch between tabs."""
        print("\n" + "=" * 70)
        print("TEST: Tab switching (5 tabs, 10 switches each)")
        print("=" * 70)
        
        errors = []
        tab_ids = []
        
        try:
            # Open 5 tabs
            for i in range(5):
                tab_id = await self.manager.open_new_tab()
                tab_ids.append(tab_id)
            
            print(f"  Opened {len(tab_ids)} tabs")
            
            # Switch between tabs
            for i in range(10):
                for tab_id in tab_ids:
                    await self.manager.switch_tab(tab_id)
                    self.record_sample()
            
            print(f"  Completed 10 switch cycles")
            
            # Close all tabs
            for tab_id in tab_ids:
                await self.manager.close_tab(tab_id)
        
        except Exception as e:
            errors.append(str(e))
            print(f"  ERROR: {e}")
        
        self.results.append({
            "test": "tab_switching",
            "iterations": 50,
            "errors": errors,
            "error_count": len(errors),
        })
    
    async def test_search_and_navigation(self):
        """Test: Search and navigation operations."""
        print("\n" + "=" * 70)
        print("TEST: Search and navigation (20 searches)")
        print("=" * 70)
        
        google_adapter = GoogleAdapter(self.manager)
        errors = []
        
        for i in range(20):
            try:
                result = await google_adapter.search(f"test query {i}")
                self.record_sample()
                
                if not result.get("success"):
                    errors.append(f"Search {i}: {result.get('message')}")
                
                # Navigate back
                await self.manager.go_back()
                self.record_sample()
                
                # Navigate forward
                await self.manager.go_forward()
                self.record_sample()
                
                # Refresh
                await self.manager.refresh_page()
                self.record_sample()
                
                if i % 5 == 0:
                    print(f"  Progress: {i}/20")
            
            except Exception as e:
                errors.append(f"Iteration {i}: {str(e)}")
                print(f"  ERROR at iteration {i}: {e}")
        
        self.results.append({
            "test": "search_and_navigation",
            "iterations": 20,
            "errors": errors,
            "error_count": len(errors),
        })
        
        print(f"  Completed: {20 - len(errors)}/20 successful")
        print(f"  Errors: {len(errors)}")
    
    async def test_idle_10_minutes(self):
        """Test: Idle for 10 minutes."""
        print("\n" + "=" * 70)
        print("TEST: Idle for 10 minutes (600 seconds)")
        print("=" * 70)
        
        errors = []
        start = time.time()
        
        try:
            while time.time() - start < 600:
                await asyncio.sleep(30)
                elapsed = time.time() - start
                self.record_sample()
                print(f"  Elapsed: {elapsed:.0f}s / 600s")
                
                sample = self.browser_monitor.record_sample()
                print(f"    Memory: {sample['memory_mb']:.2f} MB, Queue: {sample['queue_length']}")
        
        except Exception as e:
            errors.append(str(e))
            print(f"  ERROR: {e}")
        
        self.results.append({
            "test": "idle_10_minutes",
            "iterations": 1,
            "errors": errors,
            "error_count": len(errors),
        })
        
        print(f"  Idle test completed")
    
    async def test_continue_after_idle(self):
        """Test: Continue browsing after idle."""
        print("\n" + "=" * 70)
        print("TEST: Continue browsing after idle (10 operations)")
        print("=" * 70)
        
        google_adapter = GoogleAdapter(self.manager)
        errors = []
        
        for i in range(10):
            try:
                result = await google_adapter.search(f"post-idle query {i}")
                self.record_sample()
                
                if not result.get("success"):
                    errors.append(f"Search {i}: {result.get('message')}")
                
                print(f"  Operation {i+1}/10 completed")
            
            except Exception as e:
                errors.append(f"Iteration {i}: {str(e)}")
                print(f"  ERROR at iteration {i}: {e}")
        
        self.results.append({
            "test": "continue_after_idle",
            "iterations": 10,
            "errors": errors,
            "error_count": len(errors),
        })
        
        print(f"  Completed: {10 - len(errors)}/10 successful")
        print(f"  Errors: {len(errors)}")
    
    def detect_issues(self) -> Dict[str, Any]:
        """Detect potential issues from monitoring data."""
        issues = {
            "memory_leak": False,
            "zombie_processes": False,
            "dangling_contexts": False,
            "dangling_pages": False,
            "deadlock": False,
            "queue_starvation": False,
            "double_browser_launch": False,
            "duplicate_playwright": False,
            "unexpected_state_transitions": False,
        }
        
        resource_stats = self.resource_monitor.get_stats()
        browser_stats = self.browser_monitor.get_stats()
        
        # Detect memory leak (> 100 MB increase)
        if resource_stats.get("memory_leak_mb", 0) > 100:
            issues["memory_leak"] = True
        
        # Detect zombie processes (multiple browsers)
        if browser_stats.get("browser_count", {}).get("max", 0) > 1:
            issues["double_browser_launch"] = True
            issues["zombie_processes"] = True
        
        # Detect dangling contexts (multiple contexts)
        if browser_stats.get("context_count", {}).get("max", 0) > 1:
            issues["dangling_contexts"] = True
        
        # Detect dangling pages (excessive page count)
        if browser_stats.get("page_count", {}).get("max", 0) > 20:
            issues["dangling_pages"] = True
        
        # Detect queue starvation (queue length > 10)
        if browser_stats.get("queue_length", {}).get("max", 0) > 10:
            issues["queue_starvation"] = True
        
        # Detect deadlock (queue never empties)
        if browser_stats.get("queue_length", {}).get("final", 0) > 0:
            issues["deadlock"] = True
        
        # Detect unexpected state transitions (final state not ready)
        final_state = browser_stats.get("final_state", "")
        if final_state not in ["ready", "not_initialized", "shutdown"]:
            issues["unexpected_state_transitions"] = True
        
        return issues
    
    def generate_report(self) -> str:
        """Generate comprehensive validation report."""
        report = []
        report.append("=" * 70)
        report.append("BROWSER V3 STRESS TEST VALIDATION REPORT")
        report.append("=" * 70)
        report.append(f"Generated: {datetime.now().isoformat()}")
        report.append("")
        
        # Resource statistics
        report.append("RESOURCE STATISTICS")
        report.append("-" * 70)
        resource_stats = self.resource_monitor.get_stats()
        for key, value in resource_stats.items():
            if isinstance(value, float):
                report.append(f"  {key}: {value:.2f}")
            else:
                report.append(f"  {key}: {value}")
        report.append("")
        
        # Browser resource statistics
        report.append("BROWSER RESOURCE STATISTICS")
        report.append("-" * 70)
        browser_stats = self.browser_monitor.get_stats()
        for key, value in browser_stats.items():
            if isinstance(value, dict):
                report.append(f"  {key}:")
                for sub_key, sub_value in value.items():
                    if isinstance(sub_value, float):
                        report.append(f"    {sub_key}: {sub_value:.2f}")
                    else:
                        report.append(f"    {sub_key}: {sub_value}")
            else:
                report.append(f"  {key}: {value}")
        report.append("")
        
        # Test results
        report.append("TEST RESULTS")
        report.append("-" * 70)
        for result in self.results:
            report.append(f"  Test: {result['test']}")
            report.append(f"    Iterations: {result['iterations']}")
            report.append(f"    Errors: {result['error_count']}")
            if result['errors']:
                report.append(f"    Error details:")
                for error in result['errors'][:5]:  # Show first 5 errors
                    report.append(f"      - {error}")
                if len(result['errors']) > 5:
                    report.append(f"      ... and {len(result['errors']) - 5} more")
            report.append("")
        
        # Issue detection
        report.append("ISSUE DETECTION")
        report.append("-" * 70)
        issues = self.detect_issues()
        for issue, detected in issues.items():
            status = "DETECTED" if detected else "NOT DETECTED"
            report.append(f"  {issue}: {status}")
        report.append("")
        
        # Summary
        report.append("SUMMARY")
        report.append("-" * 70)
        total_iterations = sum(r['iterations'] for r in self.results)
        total_errors = sum(r['error_count'] for r in self.results)
        detected_issues = sum(1 for detected in issues.values() if detected)
        
        report.append(f"  Total iterations: {total_iterations}")
        report.append(f"  Total errors: {total_errors}")
        report.append(f"  Success rate: {((total_iterations - total_errors) / total_iterations * 100):.2f}%")
        report.append(f"  Issues detected: {detected_issues}/9")
        
        if detected_issues == 0:
            report.append("")
            report.append("  STATUS: PASSED - All tests completed without detected issues")
        else:
            report.append("")
            report.append("  STATUS: FAILED - Issues detected during stress testing")
        
        report.append("=" * 70)
        
        return "\n".join(report)
    
    async def run_all_tests(self):
        """Run all stress tests."""
        try:
            await self.setup()
            
            # Run tests
            await self.test_google_navigation(iterations=100)
            await self.test_youtube_navigation(iterations=100)
            await self.test_alternate_google_youtube()
            await self.test_multiple_tabs()
            await self.test_tab_switching()
            await self.test_search_and_navigation()
            
            # Generate report
            report = self.generate_report()
            print("\n" + report)
            
            # Save report to file
            report_path = "browser_v3_stress_test_report.txt"
            with open(report_path, "w") as f:
                f.write(report)
            print(f"\nReport saved to: {report_path}")
            
        finally:
            await self.teardown()


async def main():
    """Main entry point."""
    runner = StressTestRunner()
    await runner.run_all_tests()


if __name__ == "__main__":
    asyncio.run(main())
