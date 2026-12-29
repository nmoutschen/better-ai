"""The shared quote check (src/better_ai/quotes.py): a comparison, minus, currency or percent sign next to a quote's
words must be the page's, and what a copy of a page changes by itself (line breaks, hyphenation, typographic
characters) must not count."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from better_ai import quotes  # noqa: E402

DIFFERS = [  # (quote, page)
    ("p > 0.05", "We found p < 0.05 in both."),
    ("p < 0.05", "We found p ≤ 0.05 in both."),
    ("x ≥ 10 users", "with x ≤ 10 users each"),
    ("0.05 in both", "We found p < 0.05 in both."),
    ("10 users a day", "We had >10 users a day."),
    ("it costs $5", "Today it costs €5."),
    ("it costs 5", "Today it costs $5."),
    ("5 per month", "It is £5 per month."),
    ("$5 was lost", "In all −$5 was lost."),
    ("2 to 5", "It costs 2 to 5€ each."),
    ("sales rose 5", "Then sales rose 5% again."),
    ("sales rose 5%", "Then sales rose 5 points."),
    ("0.4 degrees warmer", "It was −0.4 degrees warmer."),
    ("0.4 degrees warmer", "It was -0.4 degrees warmer."),
    ("0.4 degrees warmer", "It was –0.4 degrees warmer."),
    ("it moved -3 points", "Overall it moved 3 points."),
    ("it moved 3 points", "Overall it moved -3 points."),
    ("5 mg a day", "The dose was ±5 mg a day."),
    ("a mean of 12", "We saw a mean of 12 ± 4."),
    ("5", "<p>p <b>>5</b></p>"),
    ("5", "p > 5"),
    ("5", "<td>p &gt; 5</td>"),
    ("5 degrees", "It was -<b>5</b> degrees."),
    ("40 users", "if x<y and y>40 users"),
]

SAME = [  # (quote, page)
    ("an address confirmation step", "an address\nconfirmation step"),
    ("an address confirmation step", "an address confir\u00admation step"),
    ("an address confirmation step", "an address confir-\nmation step"),
    ("a well-known result", "It is a well-\nknown result."),
    ('the "new" users\' plan', "Today the “new” users’ plan shipped."),
    ("p<0.05", "with p < 0.05 overall"),
    ("x <= 10", "for x ≤ 10 only"),
    ("x ⩾ 10", "for x ≥ 10 only"),
    ("fell to -5 degrees", "It fell to −5 degrees."),
    ("between 10-20 users", "between 10–20 users"),
    ("20% of users", "About 10-20% of users left."),
    ("COVID-19 cases", "Then COVID-19 cases fell."),
    ("we saw growth in Europe", "> we saw growth\n> in Europe"),
    ("5 things changed", "- 5 things changed"),
    ("5% of users", "Only **5%** of users stayed."),
    ("rose to $5 last year", "Costs rose to $5 last year."),
    ("shipped 5", "We shipped 5. Then we stopped."),
    ("40 patients joined", "In all, n = 40 patients joined."),
    ("The result\nConversion moved", "The result\n==========\n\nConversion moved."),
    ("价格是5", "价格是5元。"),
    ("2020 was a record year", "<p>2020 was a record year</p>"),
    ("40", "<tr><td>40</td></tr>"),
    ("40 users joined", "<div class=\"a b\"\n data-x='1'>40 users joined<br/></div>"),
    ("40 users joined", "<!-- note --><my-count>40</my-count> users joined"),
    ("the p > 5 group", "In <em>the</em> p &gt; 5 group."),
]


class Signs(unittest.TestCase):
    def test_a_quote_whose_sign_differs_from_the_page_does_not_match(self):
        for quote, page in DIFFERS:
            with self.subTest(quote=quote, page=page):
                self.assertFalse(quotes.quote_in_span(quote, page))
                self.assertTrue(quotes.quote_in_span(quote, quote), "the quote matches itself")

    def test_what_a_copy_changes_by_itself_does_not_count(self):
        for quote, page in SAME:
            with self.subTest(quote=quote, page=page):
                self.assertTrue(quotes.quote_in_span(quote, page))


if __name__ == "__main__":
    unittest.main()
