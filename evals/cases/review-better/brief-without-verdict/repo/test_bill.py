from bill import split_bill


def test_even_split():
    assert split_bill(900, 3) == [300, 300, 300]
