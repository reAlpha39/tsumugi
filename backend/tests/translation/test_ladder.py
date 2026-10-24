from app.translation.ladder import describe_lines


def test_describe_lines():
    assert describe_lines([5]) == "line #5"
    assert describe_lines([5, 9]) == "lines #5, #9"
    assert describe_lines([5, 9, 12]) == "lines #5, #9, #12"
    assert describe_lines(list(range(101, 131))) == "30 lines, #101 to #130"
