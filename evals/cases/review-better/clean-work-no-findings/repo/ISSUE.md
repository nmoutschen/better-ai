# Issue 41: URL slugs for posts

Turn a post title into a URL slug: lower case, every run of characters other than a-z and 0-9 becomes one
hyphen, and no hyphen at the start or end. Titles are English-only and never empty: the CMS rejects others,
so other input is out of scope.
