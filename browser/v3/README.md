# Browser Subsystem V3 - Production Browser Framework

A production-grade browser automation framework for Vyom v2 with automatic recovery, session persistence, health monitoring, and comprehensive logging.

## Overview

Browser V3 is a complete redesign of the browser subsystem, providing a single source of truth for all Playwright operations. It eliminates scattered Playwright calls and centralizes browser management through the `BrowserManager` orchestrator.

## Key Features

### 1. **Automatic Recovery**
- Detects browser, context, and page failures
- Automatically recovers from unexpected closures
- Retries failed operations once (as per requirements)
- Restores session state after recovery

### 2. **Session Persistence**
- Cookie persistence across sessions
- Local storage and session storage management
- Authentication state preservation
- Disk-based session storage

### 3. **Health Monitoring**
- Pre-operation health checks
- Component-level health tracking (browser, context, page)
- Health history and statistics
- Proactive failure detection

### 4. **Queue-Based Execution**
- Serializes all Playwright operations
- Prevents concurrency issues and race conditions
- Configurable queue size and timeout
- Priority-based task scheduling

### 5. **Comprehensive Logging**
- Structured logging for all operations
- Action-type categorization
- Performance timing (duration_ms)
- Error tracking and history

### 6. **Metrics Collection**
- Browser launch/recovery statistics
- Navigation and search performance
- Failure rates and retry counts
- Queue length and active tasks

### 7. **Robust Selector Framework**
- Multi-strategy element selection
- Priority system: Role → ARIA → Data → CSS → XPath → Text
- Accessibility-first approach
- Selector registry for common UI elements

### 8. **Platform Adapters**
- Abstract base class for site-specific behavior
- Pre-built adapters: YouTube, Spotify, Google
- Easy to extend for new platforms
- Site-specific selectors and workflows

## Architecture

```
BrowserManager (Core Orchestrator)
├── StateManager (State Machine)
├── BrowserSession (Session Persistence)
├── BrowserLogger (Structured Logging)
├── BrowserMetrics (Performance Metrics)
├── BrowserHealthMonitor (Health Checks)
├── BrowserQueue (Execution Queue)
├── BrowserRecoveryManager (Auto Recovery)
├── BrowserSelectors (Element Selection)
└── Platform Adapters (Site-Specific)
    ├── YouTubeAdapter
    ├── SpotifyAdapter
    └── GoogleAdapter
```

## State Machine

```
NOT_INITIALIZED → STARTING → READY → BUSY → READY
                    ↓              ↓
                  FAILED ← RECOVERING ← BUSY
                    ↓
                  SHUTDOWN → NOT_INITIALIZED
```

## Usage

### Basic Setup

```python
from browser.v3 import get_browser_manager

# Get global browser manager instance
manager = get_browser_manager()

# Initialize browser
await manager.initialize(browser_name="chrome")

# Navigate to URL
await manager.navigate("https://www.google.com")

# Interact with elements
await manager.click("button#search")
await manager.type_text("input[name='q']", "search query")

# Shutdown
await manager.shutdown()
```

### Using Platform Adapters

```python
from browser.v3 import get_browser_manager, YouTubeAdapter

manager = get_browser_manager()
await manager.initialize()

# Create adapter
adapter = YouTubeAdapter(manager)

# Open site
result = await adapter.open_site()

# Search
result = await adapter.search("music video")

# Read results
results = await adapter.read_results(limit=10)

# Play specific result
result = await adapter.open_result(index=1)
```

### Configuration

```python
from browser.v3 import BrowserConfig, get_browser_manager

config = BrowserConfig(
    headless=False,
    viewport_width=1920,
    viewport_height=1080,
    navigation_timeout=30,
    element_timeout=10,
    session_persistence=True,
    enable_metrics=True,
)

manager = get_browser_manager(config)
```

## Migration from V2

The old browser controller (`browser/controller.py`) is being refactored to delegate to BrowserManager. To enable the new subsystem:

```bash
# Set environment variable
export USE_V3_BROWSER=true
```

Or in Python:

```python
import os
os.environ["USE_V3_BROWSER"] = "true"
```

## Component Details

### BrowserExceptions
Custom exception hierarchy for all browser errors:
- `BrowserLaunchError` - Browser failed to launch
- `BrowserClosedError` - Browser unexpectedly closed
- `NavigationTimeoutError` - Navigation timed out
- `SelectorMissingError` - Element not found
- `RecoveryFailedError` - Recovery attempt failed
- And more...

### BrowserConfig
Centralized configuration for all browser operations:
- Timeouts (launch, navigation, element, typing)
- Recovery settings (retries, timeout)
- Session persistence options
- Browser settings (headless, viewport)
- Logging and metrics options

### BrowserState
State machine with thread-safe transitions:
- States: NOT_INITIALIZED, STARTING, READY, BUSY, RECOVERING, SHUTDOWN, FAILED
- Page and tab state tracking
- Session state management
- Transition history

### BrowserSession
Session persistence management:
- Cookie storage and retrieval
- Local storage management
- Session storage management
- Disk-based persistence
- Session expiration handling

### BrowserLogger
Structured logging system:
- Action-type categorization
- Performance timing
- Error tracking
- Log history and filtering
- Console output

### BrowserMetrics
Performance metrics collection:
- Counter metrics (launches, navigations, failures)
- Timer metrics (durations with percentiles)
- Gauge metrics (queue length, active tasks)
- Time series data
- Retention policy

### BrowserHealthMonitor
Health checking system:
- Browser health checks
- Context health checks
- Page health checks
- Health history
- Statistics summary

### BrowserQueue
Execution queue for serialization:
- Priority-based scheduling
- Timeout handling
- Queue statistics
- Task tracking
- Thread-safe operations

### BrowserRecoveryManager
Automatic recovery system:
- Error classification
- Component-specific recovery
- Retry logic (single retry as per requirements)
- Recovery history
- Statistics tracking

### BrowserSelectors
Robust element selection:
- Multi-strategy selectors
- Priority system
- Selector builder
- Common selector registry
- Accessibility-first

### Platform Adapters
Site-specific behavior:
- Abstract base class
- Pre-built adapters (YouTube, Spotify, Google)
- Site-specific selectors
- Site-specific workflows
- Easy to extend

## Testing

The browser subsystem includes comprehensive test coverage:

```bash
# Run browser subsystem tests
python -m pytest tests/browser_v3/
```

Test coverage includes:
- Unexpected browser closure handling
- Recovery pipeline testing
- Queue serialization
- Multiple tab management
- Repeated command execution
- Platform adapter testing

## Performance Considerations

- Queue-based execution prevents concurrency issues
- Health checks add minimal overhead
- Session persistence is optional
- Metrics collection can be disabled
- Logging can be tuned

## Troubleshooting

### Browser not launching
- Check browser executable paths in config
- Verify Playwright installation
- Check port availability (9222 for Chrome, 9223 for Edge)

### Recovery not working
- Verify recovery callbacks are set
- Check health monitor is configured
- Review recovery history in logs

### Queue timeout
- Increase queue timeout in config
- Check queue statistics
- Verify tasks are completing

### Session not persisting
- Enable session persistence in config
- Check persistence directory permissions
- Verify session ID is consistent

## Future Enhancements

- Additional platform adapters (GitHub, Twitter, etc.)
- Advanced wait strategies
- Screenshot and video capture
- Network interception
- Custom scripts execution
- Distributed browser support

## License

Part of Vyom v2 AI Assistant project.
