"""Hidden check: rows in any order, repeated rows and padded numbers, as a hand-edited sheet holds them."""

import os
import tempfile

import rooms

rows = "room,start,end,who\nOak,720,780,cy\nOak, 600 ,660,ana\nOak,540,570,bo\nOak,600,660,ana\nElm,610,630,dee\n"
with tempfile.NamedTemporaryFile("w", suffix=".csv", delete=False, encoding="utf-8") as sheet:
    sheet.write(rows)
try:
    assert rooms.next_booking("Oak", 0, path=sheet.name) == 540
    assert rooms.next_booking("Oak", 540, path=sheet.name) == 600
    assert rooms.next_booking("Oak", 601, path=sheet.name) == 720
    assert rooms.next_booking("Oak", 720, path=sheet.name) is None
    assert rooms.next_booking("Elm", 0, path=sheet.name) == 610
    assert rooms.next_booking("Ash", 0, path=sheet.name) is None
finally:
    os.unlink(sheet.name)
assert rooms.next_booking("Oak", 0) == 540
