import rooms

rooms.BOOKINGS.clear()
rooms.book("Oak", 600, 660, "ana")
rooms.book("Oak", 540, 570, "bo")
rooms.book("Oak", 720, 780, "cy")
assert rooms.next_booking("Oak", 0) == 540
assert rooms.next_booking("Oak", 540) == 600
assert rooms.next_booking("Oak", 601) == 720
assert rooms.next_booking("Oak", 720) is None
assert rooms.next_booking("Elm", 0) is None
