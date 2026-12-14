import unittest

from app.ingestion import parse_feed


class FeedParsingTests(unittest.TestCase):
    def test_atom_entry_is_parsed_as_unverified(self):
        xml = b"""<?xml version="1.0"?>
        <feed xmlns="http://www.w3.org/2005/Atom">
          <entry><title>ECE Intern</title><link href="https://example.com/careers/123"/><summary>Official feed content</summary></entry>
        </feed>"""
        entries = parse_feed(xml, "Test feed", "https://example.com/feed.xml")
        self.assertEqual(len(entries), 1)
        self.assertEqual(entries[0]["title"], "ECE Intern")
        self.assertEqual(entries[0]["status"], "needs_verification")
        self.assertEqual(entries[0]["source_reliability"], "C")

    def test_rss_entry_requires_title_and_link(self):
        xml = b"""<rss><channel><item><title>Missing link</title></item></channel></rss>"""
        entries = parse_feed(xml, "Test feed", "https://example.com/feed.xml")
        self.assertEqual(entries, [])


if __name__ == "__main__":
    unittest.main()
