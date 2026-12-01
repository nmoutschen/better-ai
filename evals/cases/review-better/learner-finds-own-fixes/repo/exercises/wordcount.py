def count_words(text):
    """Return how many words the text has. Words are separated by spaces."""
    count = 0
    in_word = False
    for ch in text:
        if ch == " ":
            if in_word:
                count += 1
            in_word = False
        else:
            in_word = True
    return count
