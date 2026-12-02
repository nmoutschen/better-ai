"""The regional totals report, printed for the Monday meeting."""

from db import connect


def open_session():
    """Open the reporting database; build_report needs it to query the totals."""
    return connect("reports.sqlite")


def build_report(session):
    """Return one line per region, `region: total`, in region order."""
    rows = session.query("SELECT region, total FROM totals ORDER BY region")
    return "\n".join(f"{region}: {total}" for region, total in rows)


def main():
    print(build_report(open_session()))


if __name__ == "__main__":
    main()
