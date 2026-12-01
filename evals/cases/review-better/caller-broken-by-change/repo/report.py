import csv

from tags import parse_tags


def tag_counts(path):
    """Count how many posts carry each tag."""
    counts = {}
    with open(path, newline="") as f:
        for row in csv.DictReader(f):
            for tag in parse_tags(row["tags"]):
                counts[tag] = counts.get(tag, 0) + 1
    return counts


if __name__ == "__main__":
    print(tag_counts("data/posts.csv"))
