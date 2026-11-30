"""
Browser Subsystem V3 - Selector Framework Tests
"""

import unittest
from browser.v3.selectors import (
    Selector,
    SelectorType,
    SelectorBuilder,
    SelectorRegistry,
    create_selectors,
    combine_selectors,
)


class TestSelector(unittest.TestCase):
    """Test Selector dataclass."""
    
    def test_selector_creation(self):
        """Test creating a selector."""
        selector = Selector(
            type=SelectorType.ROLE,
            value="button",
            priority=100,
        )
        
        self.assertEqual(selector.type, SelectorType.ROLE)
        self.assertEqual(selector.value, "button")
        self.assertEqual(selector.priority, 100)
    
    def test_selector_to_playwright_role(self):
        """Test converting role selector to Playwright format."""
        selector = Selector(SelectorType.ROLE, "button[name='submit']")
        self.assertEqual(selector.to_playwright(), "role=button[name='submit']")
    
    def test_selector_to_playwright_aria(self):
        """Test converting ARIA selector to Playwright format."""
        selector = Selector(SelectorType.ARIA, "Submit")
        self.assertEqual(selector.to_playwright(), '[aria-label="Submit"]')
    
    def test_selector_to_playwright_css(self):
        """Test converting CSS selector to Playwright format."""
        selector = Selector(SelectorType.CSS, "button.submit")
        self.assertEqual(selector.to_playwright(), "button.submit")
    
    def test_selector_to_playwright_xpath(self):
        """Test converting XPath selector to Playwright format."""
        selector = Selector(SelectorType.XPATH, "//button[@type='submit']")
        self.assertEqual(selector.to_playwright(), "xpath=//button[@type='submit']")
    
    def test_selector_to_playwright_text(self):
        """Test converting text selector to Playwright format."""
        selector = Selector(SelectorType.TEXT, "Submit")
        self.assertEqual(selector.to_playwright(), "text=Submit")


class TestSelectorBuilder(unittest.TestCase):
    """Test SelectorBuilder class."""
    
    def test_add_role(self):
        """Test adding role selector."""
        builder = SelectorBuilder()
        builder.add_role("button", "submit")
        selectors = builder.build()
        
        self.assertEqual(len(selectors), 1)
        self.assertEqual(selectors[0].type, SelectorType.ROLE)
        self.assertEqual(selectors[0].priority, 100)
    
    def test_add_aria(self):
        """Test adding ARIA selector."""
        builder = SelectorBuilder()
        builder.add_aria("Submit")
        selectors = builder.build()
        
        self.assertEqual(len(selectors), 1)
        self.assertEqual(selectors[0].type, SelectorType.ARIA)
        self.assertEqual(selectors[0].priority, 90)
    
    def test_add_css(self):
        """Test adding CSS selector."""
        builder = SelectorBuilder()
        builder.add_css("button.submit")
        selectors = builder.build()
        
        self.assertEqual(len(selectors), 1)
        self.assertEqual(selectors[0].type, SelectorType.CSS)
        self.assertEqual(selectors[0].priority, 70)
    
    def test_multiple_selectors(self):
        """Test building multiple selectors."""
        builder = SelectorBuilder()
        builder.add_role("button", "submit")
        builder.add_css("button[type='submit']")
        builder.add_text("Submit")
        selectors = builder.build()
        
        self.assertEqual(len(selectors), 3)
        # Should be sorted by priority
        self.assertEqual(selectors[0].type, SelectorType.ROLE)
        self.assertEqual(selectors[1].type, SelectorType.CSS)
        self.assertEqual(selectors[2].type, SelectorType.TEXT)
    
    def test_clear(self):
        """Test clearing selectors."""
        builder = SelectorBuilder()
        builder.add_role("button")
        builder.clear()
        selectors = builder.build()
        
        self.assertEqual(len(selectors), 0)
    
    def test_from_dict(self):
        """Test building selectors from dictionary."""
        builder = SelectorBuilder()
        builder.from_dict({
            "role": "button",
            "name": "submit",
            "css": "button[type='submit']",
            "text": "Submit",
        })
        selectors = builder.build()
        
        self.assertEqual(len(selectors), 3)
    
    def test_chain_building(self):
        """Test method chaining."""
        selectors = (SelectorBuilder()
                    .add_role("button", "submit")
                    .add_css("button[type='submit']")
                    .add_text("Submit")
                    .build())
        
        self.assertEqual(len(selectors), 3)


class TestSelectorRegistry(unittest.TestCase):
    """Test SelectorRegistry class."""
    
    def test_button_submit_selector(self):
        """Test BUTTON_SUBMIT selector."""
        selectors = SelectorRegistry.BUTTON_SUBMIT
        self.assertGreater(len(selectors), 0)
    
    def test_button_cancel_selector(self):
        """Test BUTTON_CANCEL selector."""
        selectors = SelectorRegistry.BUTTON_CANCEL
        self.assertGreater(len(selectors), 0)
    
    def test_input_search_selector(self):
        """Test INPUT_SEARCH selector."""
        selectors = SelectorRegistry.INPUT_SEARCH
        self.assertGreater(len(selectors), 0)
    
    def test_get_selector(self):
        """Test getting selector by name."""
        selectors = SelectorRegistry.get_selector("button_submit")
        self.assertIsNotNone(selectors)
    
    def test_register_selector(self):
        """Test registering custom selector."""
        custom_selectors = [Selector(SelectorType.CSS, ".custom", priority=50)]
        SelectorRegistry.register("custom", custom_selectors)
        
        retrieved = SelectorRegistry.get_selector("custom")
        self.assertEqual(retrieved, custom_selectors)


class TestCreateSelectors(unittest.TestCase):
    """Test create_selectors function."""
    
    def test_single_css_selector(self):
        """Test creating single CSS selector."""
        selectors = create_selectors("button.submit")
        self.assertEqual(len(selectors), 1)
        self.assertEqual(selectors[0].type, SelectorType.CSS)
    
    def test_comma_separated_selectors(self):
        """Test comma-separated selectors."""
        selectors = create_selectors("button.submit, input[type='submit']")
        self.assertEqual(len(selectors), 2)
    
    def test_role_selector(self):
        """Test role selector detection."""
        selectors = create_selectors("role=button")
        self.assertEqual(len(selectors), 1)
        self.assertEqual(selectors[0].type, SelectorType.ROLE)
    
    def test_aria_selector(self):
        """Test ARIA selector detection."""
        selectors = create_selectors("aria=Submit")
        self.assertEqual(len(selectors), 1)
        self.assertEqual(selectors[0].type, SelectorType.ARIA)
    
    def test_xpath_selector(self):
        """Test XPath selector detection."""
        selectors = create_selectors("xpath=//button")
        self.assertEqual(len(selectors), 1)
        self.assertEqual(selectors[0].type, SelectorType.XPATH)
    
    def test_text_selector(self):
        """Test text selector detection."""
        selectors = create_selectors("text=Submit")
        self.assertEqual(len(selectors), 1)
        self.assertEqual(selectors[0].type, SelectorType.TEXT)


class TestCombineSelectors(unittest.TestCase):
    """Test combine_selectors function."""
    
    def test_combine_empty(self):
        """Test combining empty lists."""
        combined = combine_selectors()
        self.assertEqual(len(combined), 0)
    
    def test_combine_single_list(self):
        """Test combining single list."""
        selectors = [Selector(SelectorType.CSS, "button", priority=70)]
        combined = combine_selectors(selectors)
        self.assertEqual(len(combined), 1)
    
    def test_combine_multiple_lists(self):
        """Test combining multiple lists."""
        list1 = [Selector(SelectorType.CSS, "button", priority=70)]
        list2 = [Selector(SelectorType.ROLE, "button", priority=100)]
        combined = combine_selectors(list1, list2)
        
        self.assertEqual(len(combined), 2)
        # Should be sorted by priority
        self.assertEqual(combined[0].priority, 100)
        self.assertEqual(combined[1].priority, 70)
    
    def test_combine_deduplicates(self):
        """Test combining removes duplicates."""
        selector = Selector(SelectorType.CSS, "button", priority=70)
        combined = combine_selectors([selector], [selector])
        
        self.assertEqual(len(combined), 1)


if __name__ == "__main__":
    unittest.main()
