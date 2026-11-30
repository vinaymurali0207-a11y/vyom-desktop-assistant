"""
Async Coordinator for Vyom v2

This module provides the central async orchestration layer.
It coordinates execution between async and sync modules using
asyncio.to_thread() for blocking operations.
"""

import asyncio
import logging
from typing import Optional, Dict, Any

# Import synchronous modules
from stt import speech_to_text
from tts import speak
from brain import ask_gemini
from memory import recall, remember, session_memory

# Import async modules
from services.gemini_service import generate_response
from core.llm_planner import create_plan

logger = logging.getLogger(__name__)


class RuntimeCoordinator:
    """
    Central coordinator for async execution.
    
    Orchestrates the application's execution flow:
    - Awaits native async operations (browser, networking)
    - Delegates blocking sync work via asyncio.to_thread()
    - Provides runtime logging for debugging
    """
    
    def __init__(self):
        self._loop: Optional[asyncio.AbstractEventLoop] = None
        
    async def initialize(self):
        """Initialize the coordinator with the current event loop."""
        self._loop = asyncio.get_running_loop()
        from browser.v3 import get_browser_manager
        get_browser_manager()
        logger.info("[Runtime] Event loop started")
        logger.info("[Coordinator] Initialized")
        
    async def run_stt(self, previous_assistant_reply: str = "") -> str:
        """
        Run speech-to-text in a thread pool.
        
        Args:
            previous_assistant_reply: Context from previous TTS output
            
        Returns:
            Transcribed text
        """
        logger.info("[Coordinator] Running STT (thread)")
        try:
            result = await asyncio.to_thread(speech_to_text, previous_assistant_reply)
            return result
        except Exception as e:
            logger.error(f"[Coordinator] STT failed: {e}")
            return ""
    
    async def run_tts(self, text: str) -> None:
        """
        Run text-to-speech in a thread pool.
        
        Args:
            text: Text to speak
        """
        if not text:
            return
            
        logger.info("[Coordinator] Running TTS (thread)")
        try:
            await asyncio.to_thread(speak, text)
        except Exception as e:
            logger.error(f"[Coordinator] TTS failed: {e}")
    
    async def run_planner(self, text: str) -> Dict[str, Any]:
        """
        Run the planner (router) natively (async).
        
        The planner uses async Gemini API for I/O-bound operations.
        Router orchestrates planning and execution.
        
        Args:
            text: User input text
            
        Returns:
            Planner result dict
        """
        logger.info("[Coordinator] Running Planner (native async)")
        try:
            # Import here to avoid circular dependency
            from router import handle_local_commands_async
            
            result = await handle_local_commands_async(text)
            return result
        except Exception as e:
            logger.error(f"[Coordinator] Planner failed: {e}")
            return {"success": False, "message": "Planner error"}
    
    async def run_gemini(self, text: str) -> Dict[str, Any]:
        """
        Run Gemini AI natively (async).
        
        This uses the native async Gemini API for I/O-bound network operations.
        
        Args:
            text: User input text
            
        Returns:
            Gemini response dict
        """
        logger.info("[Coordinator] Running Gemini (native async)")
        try:
            # Build the system prompt (sync operation, quick)
            from brain import PERSON_PATTERNS, session_memory
            
            lower_text = text.lower()
            
            # Simple person memory (sync)
            for pattern in PERSON_PATTERNS:
                import re
                match = re.match(pattern, lower_text)
                if match:
                    person = (
                        match.group(1)
                        .strip()
                        .replace("?", "")
                        .replace(".", "")
                    )
                    if person not in ["his", "him", "he", "her", "she", "their", "them", "on his", "on her"]:
                        session_memory["last_person"] = person
                        session_memory["last_topic"] = person
                        print("\nPERSON SAVED:\n")
                        print(person)
                    break
            
            # Resolve follow-up questions (sync)
            if session_memory["last_person"]:
                replacements = {
                    " his ": f" {session_memory['last_person']} ",
                    " him ": f" {session_memory['last_person']} ",
                    " he ": f" {session_memory['last_person']} ",
                    " her ": f" {session_memory['last_person']} ",
                    " she ": f" {session_memory['last_person']} ",
                    " their ": f" {session_memory['last_person']} ",
                    " them ": f" {session_memory['last_person']} ",
                }
                temp = " " + text.lower() + " "
                for old, new in replacements.items():
                    temp = temp.replace(old, new)
                text = temp.strip()
                print("\nResolved Query:\n")
                print(text)
            
            # Build system prompt (sync)
            system_prompt = f"""
You are V.Y.O.M, Vinay's personal desktop assistant.

Always refer to yourself as Vyom.

Your creator is Vinay.

Never say you are Google Gemini.

Never introduce yourself as an AI model unless asked.

Always answer as Vyom.

Current Session Memory

Last Person:
{session_memory["last_person"]}

Last Search:
{session_memory["last_search"]}

Last Topic:
{session_memory["last_topic"]}

User:

{text}
"""
            
            # Call Gemini async
            reply = await generate_response(system_prompt)
            
            return {
                "action": "none",
                "value": "",
                "reply": reply
            }
        except Exception as e:
            logger.error(f"[Coordinator] Gemini failed: {e}")
            return {
                "action": "none",
                "value": "",
                "reply": "Something went wrong."
            }
    
    async def recall_memory(self, key: str) -> str:
        """
        Recall from memory in a thread pool.
        
        Args:
            key: Memory key
            
        Returns:
            Memory value
        """
        try:
            return await asyncio.to_thread(recall, key)
        except Exception as e:
            logger.error(f"[Coordinator] Memory recall failed: {e}")
            return ""
    
    async def remember_memory(self, key: str, value: str) -> None:
        """
        Store to memory in a thread pool.
        
        Args:
            key: Memory key
            value: Value to store
        """
        try:
            await asyncio.to_thread(remember, key, value)
        except Exception as e:
            logger.error(f"[Coordinator] Memory store failed: {e}")
    
    async def run_browser_action(self, action_func, *args, **kwargs):
        """
        Run browser action in a thread pool.
        
        The browser controller uses sync_playwright and is stable.
        Rather than converting to async, we wrap it in a thread pool
        following the hybrid architecture principle.
        
        Args:
            action_func: Browser action function to execute
            *args: Positional arguments
            **kwargs: Keyword arguments
            
        Returns:
            Action result
        """
        logger.info("[Coordinator] Running Browser (thread)")
        try:
            result = await asyncio.to_thread(action_func, *args, **kwargs)
            return result
        except Exception as e:
            logger.error(f"[Coordinator] Browser action failed: {e}")
            raise
    
    async def process_user_input(self, text: str) -> str:
        """
        Process a complete user input cycle.
        
        This orchestrates the full flow:
        1. Check for exit commands
        2. Run planner for local commands
        3. Fall back to Gemini if needed
        4. Speak the response
        
        Args:
            text: User input text
            
        Returns:
            Response text (empty if should continue loop)
        """
        lower_text = text.lower().strip()
        
        # Exit commands
        if "stop" in lower_text or "bye" in lower_text or "goodb" in lower_text:
            logger.info("[Coordinator] Exit command received")
            print("\nVyom: Goodbye.\n")
            await self.run_tts("Goodbye.")
            return "EXIT"
        
        # Run planner
        local_result = await self.run_planner(text)
        
        if local_result.get("success") or local_result.get("message"):
            message = local_result.get("message", "")
            print(f"\nVyom: {message}\n")
            await self.run_tts(message)
            return ""
        
        # Gemini fallback
        logger.info("[Coordinator] Sending to Gemini")
        print("\nSending to Gemini...\n")
        
        ai_result = await self.run_gemini(text)
        reply = ai_result.get("reply", "I could not understand.")
        
        print(f"\nVyom: {reply}\n")
        await self.run_tts(reply)
        
        return ""
    
    async def main_loop(self):
        """
        Main async execution loop.
        
        Replaces the synchronous while True loop in main.py.
        """
        logger.info("[Coordinator] Starting main loop")
        
        while True:
            try:
                # Wait for user input (synchronous input is fine here)
                input("Press Enter to speak...\n")
                
                # Run STT
                text = await self.run_stt()
                
                if not text:
                    continue
                
                print(f"\nYou: {text}\n")
                
                # Process the input
                result = await self.process_user_input(text)
                
                if result == "EXIT":
                    break
                    
            except KeyboardInterrupt:
                logger.info("[Coordinator] Interrupted by user")
                print("\nVyom: Goodbye.\n")
                break
            except Exception as e:
                logger.error(f"[Coordinator] Main loop error: {e}")
                print(f"\nERROR: {e}\n")


# Global coordinator instance
_coordinator: Optional[RuntimeCoordinator] = None


def get_coordinator() -> RuntimeCoordinator:
    """Get or create the global coordinator instance."""
    global _coordinator
    if _coordinator is None:
        _coordinator = RuntimeCoordinator()
    return _coordinator
