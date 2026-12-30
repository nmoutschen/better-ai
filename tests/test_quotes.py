"""The shared quote check (src/better_ai/quotes.py): a quote whose comparison, minus or currency sign differs from the
page's does not match, and what a page's form adds by itself, such as tags and Markdown, does not count."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from better_ai import quotes  # noqa: E402

DIFFERS = [  # (quote, page)
    ("p > 0.05", "We found p < 0.05 in both."),
    ("p < 0.05", "We found p \u2264 0.05 in both."),
    ("p > 0.05", "We found p &lt; 0.05 in both."),
    ("x \u2265 10 users", "with x \u2264 10 users each"),
    ("holds when x = 5", "It holds when x != 5."),
    ("a mean of 12 \u00b1 4", "a mean of 12 = 4"),
    ("it costs $5", "Today it costs \u20ac5."),
    ("it costs 5", "Today it costs $5."),
    ("5 per month", "It is \u00a35 per month."),
    ("2 to 5", "It costs 2 to 5\u20ac each."),
    ("2 to 5", "It costs 2 to 5 \u20ac each."),
    ("$5 was lost", "In all \u2212$5 was lost."),
    ("0.4 degrees warmer", "It was \u22120.4 degrees warmer."),
    ("0.4 degrees warmer", "It was -0.4 degrees warmer."),
    ("0.4 degrees warmer", "It was \u20130.4 degrees warmer."),
    ("it was 5 degrees", "it was \u20115 degrees"),
    ("5 degrees", "It was **-5** degrees."),
    ("5", "<td>-5</td>"),
    ("x < 5", "holds for x<-5 only"),
    ("costs $ 5", "It costs \u00a3 5."),
    ("costs 5", "It costs $ 5."),
    ("CI \u22120.4, 0.1", "with CI \u22120.4,\u22120.1 here"),
    ("CI 0.4", "with CI:\u22120.4 here"),
    ("x \u2266 5", "for x \u2267 5"),
    ("it moved -3 points", "Overall it moved 3 points."),
    ("it moved 3 points", "Overall it moved -3 points."),
    ("5 million was spent", "A total of \u20ac 5 million was spent."),
    ("\u20b9 5 million was spent", "A total of \u20ac 5 million was spent."),
]

SAME = [  # (quote, page)
    ("an address confirmation step", "an address\nconfirmation step"),
    ('the "new" users\' plan', "Today the \u201cnew\u201d users\u2019 plan shipped."),
    ("p<0.05", "with p < 0.05 overall"),
    ("p > 0.05", "with p &gt; 0.05 overall"),
    ("x <= 10", "for x \u2264 10 only"),
    ("x \u2a7e 10", "for x \u2265 10 only"),
    ("12 +/- 4", "a mean of 12 \u00b1 4"),
    ("from A -> B", "from A \u2192 B"),
    ("fell to -5 degrees", "It fell to \u22125 degrees."),
    ("fell to -5 degrees", "It fell to \u20115 degrees."),
    ("-5 degrees", "It was **-5** degrees."),
    ("x < -5", "holds for x<-5 only"),
    ("between 10-20 users", "between 10\u201320 users"),
    ("20% of users", "About 10-20% of users left."),
    ("COVID-19 cases", "Then COVID-19 cases fell."),
    ("COVID-19", "**COVID**-19"),
    ("IL-6", "*IL*-6"),
    ("5 mg kg-1 daily", "5 mg kg\u22121 daily"),
    ("10-5", "10\u22125"),
    ("1990-2000", "1990--2000"),
    ("20\u00b0C", "10\u00b0-20\u00b0C"),
    ("20\u20ac", "10\u20ac\u201320\u20ac"),
    ("5\u20ac a month", "It costs 5 \u20ac a month."),
    ("we saw growth in Europe", "> we saw growth\n> in Europe"),
    ("we saw growth in Europe last year", "> we saw growth > in Europe last year"),
    ("40% of users left the site", "> 40% of users left the site."),
    ("5 things changed", "- 5 things changed"),
    ("5% of users", "Only **5%** of users stayed."),
    ("95% of users", "We saw $95\\%$ of users."),
    ("p<0.05", "and $p<0.05$ in both"),
    ("p < 0.05", "We found $p < 0.05$ in both."),
    ("40 patients", "with $n = 40$ patients"),
    ("rose to $5 last year", "Costs rose to $5 last year."),
    ("cost $5 at first", "It cost $5 at first and US$ 6 later."),
    ("Total revenue $ 1,234", "Total revenue $ 1,234 $ 1,100"),
    ("fiscal 2023", "In fiscal 2023 $ 500 was spent."),
    ("costs 5 \u20ac a month", "It costs 5\n\u20ac a month."),
    ("$29", "only $ 29 now"),
    ("\u20ac5 million was spent", "A total of \u20ac 5 million was spent."),
    ("\u20ac 5 million was spent", "A total of \u20ac 5 million was spent."),
    ("in 2020 \u20ac 5 million", "In 2020 \u20ac 5 million was spent."),
    ("10 \u20ac", "10 \u20ac 20 \u20ac 30 \u20ac"),
    ("costs 10 \u20ac or", "It costs 10 \u20ac or 12 \u20ac."),
    ("CI \u22120.4, \u22120.1", "with CI \u22120.4,\u22120.1 here"),
    ("-5%", "the change:-5% again"),
    ("x \u2265 5", "for x \u2267 5"),
    ("12 +/- 4", "a mean of 12 +/\u2212 4"),
    ("from $5 to $6", "It went from $5 to $6 again."),
    ("shipped 5", "We shipped 5. Then we stopped."),
    ("40 users joined", "It costs 30\u20ac. 40 users joined."),
    ("40 patients joined", "In all, n = 40 patients joined."),
    ("revenue for Q3 2024", "Our revenue for Q3 2024: $5.1 billion."),
    ("Sales 2020", "| Sales 2020 | $500 |"),
    ("Sales 2020", "<td>Sales 2020</td><td>$500</td>"),
    ("\u4ef7\u683c\u662f5", "\u4ef7\u683c\u662f5\u5143\u3002"),
    ("2020 was a record year", "<p>2020 was a record year</p>"),
    ("40", "<tr><td>40</td></tr>"),
    ("40 patients were enrolled", '<AbstractText Label="RESULTS">40 patients were enrolled.</AbstractText>'),
    ("40 patients were", "<jats:p>40 patients were enrolled</jats:p>"),
]


class Signs(unittest.TestCase):
    def test_a_quote_whose_sign_differs_from_the_page_does_not_match_S10(self):
        for quote, page in DIFFERS:
            with self.subTest(quote=quote, page=page):
                self.assertFalse(quotes.quote_in_span(quote, page))
                self.assertTrue(quotes.quote_in_span(quote, quote), "the quote matches itself")

    def test_what_the_form_of_a_page_adds_does_not_count_S10(self):
        for quote, page in SAME:
            with self.subTest(quote=quote, page=page):
                self.assertTrue(quotes.quote_in_span(quote, page))

    def test_two_quotes_that_differ_in_a_sign_are_two_quotes_S10(self):
        self.assertNotEqual(quotes.normalise("p > 0.05 in both"), quotes.normalise("p < 0.05 in both"))
        self.assertEqual(quotes.normalise("P >= 0.05, in both"), quotes.normalise("p \u2265 0.05 in both"))


if __name__ == "__main__":
    unittest.main()
