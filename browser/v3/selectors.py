"""
Browser Subsystem V3 - Selector Framework

Provides robust element search with multiple selector strategies.
Prioritizes accessibility and data attributes over fragile CSS/XPath.
"""

from dataclasses import dataclass
from typing import List, Optional, Dict, Any, Union
from enum import Enum


class SelectorType(Enum):
    """Types of element selectors."""
    ROLE = "role"
    ARIA = "aria"
    DATA = "data"
    CSS = "css"
    XPATH = "xpath"
    TEXT = "text"


@dataclass
class Selector:
    """A single selector with its type and value."""
    type: SelectorType
    value: str
    priority: int = 0  # Higher priority = tried first
    
    def to_playwright(self) -> str:
        """Convert to Playwright selector format."""
        if self.type == SelectorType.ROLE:
            return f'role={self.value}'
        elif self.type == SelectorType.ARIA:
            return f'[aria-label="{self.value}"]'
        elif self.type == SelectorType.DATA:
            return f'[data-{self.value}]'
        elif self.type == SelectorType.CSS:
            return self.value
        elif self.type == SelectorType.XPATH:
            return f'xpath={self.value}'
        elif self.type == SelectorType.TEXT:
            return f'text={self.value}'
        return self.value


class SelectorBuilder:
    """
    Builds selectors with multiple fallback strategies.
    
    Implements the priority system:
    1. Role (most stable, accessibility-first)
    2. ARIA labels
    3. Data attributes
    4. CSS selectors
    5. XPath
    6. Text content (least stable)
    """
    
    def __init__(self):
        self._selectors: List[Selector] = []
    
    def add_role(self, role: str, name: str = "") -> 'SelectorBuilder':
        """Add a role-based selector."""
        if name:
            value = f'{role}[name="{name}"]'
        else:
            value = role
        self._selectors.append(Selector(SelectorType.ROLE, value, priority=100))
        return self
    
    def add_aria(self, label: str) -> 'SelectorBuilder':
        """Add an ARIA label selector."""
        self._selectors.append(Selector(SelectorType.ARIA, label, priority=90))
        return self
    
    def add_data(self, attribute: str, value: str = "") -> 'SelectorBuilder':
        """Add a data attribute selector."""
        if value:
            selector_value = f'{attribute}="{value}"'
        else:
            selector_value = attribute
        self._selectors.append(Selector(SelectorType.DATA, selector_value, priority=80))
        return self
    
    def add_css(self, css: str) -> 'SelectorBuilder':
        """Add a CSS selector."""
        self._selectors.append(Selector(SelectorType.CSS, css, priority=70))
        return self
    
    def add_xpath(self, xpath: str) -> 'SelectorBuilder':
        """Add an XPath selector."""
        self._selectors.append(Selector(SelectorType.XPATH, xpath, priority=60))
        return self
    
    def add_text(self, text: str) -> 'SelectorBuilder':
        """Add a text content selector."""
        self._selectors.append(Selector(SelectorType.TEXT, text, priority=50))
        return self
    
    def build(self) -> List[Selector]:
        """Build and return sorted selectors by priority."""
        return sorted(self._selectors, key=lambda s: s.priority, reverse=True)
    
    def clear(self) -> 'SelectorBuilder':
        """Clear all selectors."""
        self._selectors.clear()
        return self
    
    def from_dict(self, selector_dict: Dict[str, str]) -> 'SelectorBuilder':
        """
        Build selectors from a dictionary.
        
        Example:
            {
                "role": "button",
                "name": "submit",
                "aria": "Submit form",
                "css": ".submit-btn",
                "xpath": "//button[@type='submit']",
                "text": "Submit"
            }
        """
        if "role" in selector_dict:
            self.add_role(selector_dict["role"], selector_dict.get("name", ""))
        if "aria" in selector_dict:
            self.add_aria(selector_dict["aria"])
        if "data" in selector_dict:
            self.add_data(selector_dict["data"], selector_dict.get("data_value", ""))
        if "css" in selector_dict:
            self.add_css(selector_dict["css"])
        if "xpath" in selector_dict:
            self.add_xpath(selector_dict["xpath"])
        if "text" in selector_dict:
            self.add_text(selector_dict["text"])
        return self


class SelectorRegistry:
    """
    Registry of common selectors for popular sites.
    
    Provides pre-built selectors for common UI elements across platforms.
    """
    
    # Common button selectors
    BUTTON_SUBMIT = SelectorBuilder().add_role("button", "submit").add_css("button[type='submit']").add_text("Submit").build()
    BUTTON_CANCEL = SelectorBuilder().add_role("button", "cancel").add_text("Cancel").build()
    BUTTON_CLOSE = SelectorBuilder().add_role("button", "close").add_aria("Close").add_text("Close").build()
    BUTTON_SEARCH = SelectorBuilder().add_role("button", "search").add_aria("Search").add_css(".search-btn").build()
    
    # Common input selectors
    INPUT_SEARCH = SelectorBuilder().add_role("textbox", "search").add_aria("Search").add_css("input[name='q'], input[type='search']").build()
    INPUT_EMAIL = SelectorBuilder().add_role("textbox", "email").add_css("input[type='email']").build()
    INPUT_PASSWORD = SelectorBuilder().add_role("textbox", "password").add_css("input[type='password']").build()
    INPUT_TEXT = SelectorBuilder().add_role("textbox").add_css("input[type='text']").build()
    
    # Common link selectors
    LINK_NAVIGATION = SelectorBuilder().add_role("link").add_css("a[href]").build()
    
    @classmethod
    def get_selector(cls, name: str) -> Optional[List[Selector]]:
        """Get a registered selector by name."""
        return getattr(cls, name.upper(), None)
    
    @classmethod
    def register(cls, name: str, selectors: List[Selector]):
        """Register a new selector."""
        setattr(cls, name.upper(), selectors)


def create_selectors(selector_string: str) -> List[Selector]:
    """
    Create selectors from a string or list of strings.
    
    Supports comma-separated multiple selectors.
    Automatically detects selector type based on syntax.
    
    Args:
        selector_string: Selector string(s)
        
    Returns:
        List of Selector objects
    """
    builder = SelectorBuilder()
    
    # Handle comma-separated selectors
    parts = [s.strip() for s in selector_string.split(",")]
    
    for part in parts:
        # Detect selector type
        if part.startswith("role="):
            builder.add_role(part.replace("role=", ""))
        elif part.startswith("aria="):
            builder.add_aria(part.replace("aria=", "").strip('"'))
        elif part.startswith("data-"):
            builder.add_data(part.replace("data-", ""))
        elif part.startswith("xpath="):
            builder.add_xpath(part.replace("xpath=", ""))
        elif part.startswith("text="):
            builder.add_text(part.replace("text=", "").strip('"'))
        else:
            # Default to CSS
            builder.add_css(part)
    
    return builder.build()


def combine_selectors(*selector_lists: List[Selector]) -> List[Selector]:
    """
    Combine multiple selector lists into one.
    
    Args:
        *selector_lists: Variable number of selector lists
        
    Returns:
        Combined list of unique selectors
    """
    combined = []
    seen = set()
    
    for selector_list in selector_lists:
        for selector in selector_list:
            key = (selector.type, selector.value)
            if key not in seen:
                seen.add(key)
                combined.append(selector)
    
    return sorted(combined, key=lambda s: s.priority, reverse=True)
