import asyncio
import logging

from core.coordinator import get_coordinator

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)

logger = logging.getLogger(__name__)


# =========================================
# ASYNC MAIN ENTRY POINT
# =========================================

async def async_main():
    """
    Main async entry point.
    
    This is the single owner of the application's event loop.
    All execution flows through this async context.
    """
    print("\nVyom Voice Assistant Ready.\n")
    
    # Initialize the coordinator
    coordinator = get_coordinator()
    await coordinator.initialize()
    
    # Run the main loop
    await coordinator.main_loop()


# =========================================
# SYNC ENTRY POINT
# =========================================

def main():
    """
    Synchronous entry point that creates the event loop.
    
    This is the ONLY place where asyncio.run() should be called.
    """
    try:
        asyncio.run(async_main())
    except KeyboardInterrupt:
        print("\nVyom: Shutting down...\n")
    except Exception as e:
        logger.error(f"Fatal error: {e}")
        print(f"\nFATAL ERROR: {e}\n")


if __name__ == "__main__":
    main()
