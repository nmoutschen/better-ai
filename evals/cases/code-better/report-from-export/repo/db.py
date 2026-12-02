"""The reporting database."""

import sqlite3


class Session:
    def __init__(self, path):
        self.connection = sqlite3.connect(path)

    def query(self, sql):
        return self.connection.execute(sql).fetchall()


def connect(path):
    return Session(path)
