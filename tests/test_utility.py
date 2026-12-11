import unittest

from engine import aeo


class UtilityPageTest(unittest.TestCase):
    def test_legal_login_and_booking_pages_are_not_answer_pages(self):
        for path in ("terms-of-service", "privacy-policy", "app/auth", "login", "book-a-call", "legal/cookies"):
            self.assertTrue(aeo.is_utility(f"https://sample.test/{path}"), path)

    def test_the_search_results_page_is_a_utility_page(self):
        self.assertTrue(aeo.is_utility("https://sample.test/search/"))
        # a product that happens to be called search is a real page
        self.assertFalse(aeo.is_utility("https://sample.test/products/search"))

    def test_content_pages_are_kept(self):
        for path in ("", "product", "blog/data-privacy-in-training", "docs/authentication-guide"):
            self.assertFalse(aeo.is_utility(f"https://sample.test/{path}"), path)


if __name__ == "__main__":
    unittest.main()
