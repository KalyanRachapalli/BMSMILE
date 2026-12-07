import pytest

from core.institutional_id import normalize_identity, valid_identity, valid_usn


@pytest.mark.parametrize("value", [
    "1BY24CS121", "1TD24CS324", "1teai25cs135", "1TE25AI135", "1by23me001",
    "1td24cv000", "1BY25CB999", "1TE26EC045", "1By22Is078", "1TD19EE010",
    "1BY24CS000", "1BY24CS999", "  1Td24Cs324  ",
])
def test_supported_usn_formats(value):
    assert valid_usn(value)
    assert valid_identity(value, "student")


@pytest.mark.parametrize("value", [
    "", "2BY24CS121", "1AB24CS121", "1BY2024CS121", "1BY2ACS121", "1BY24C121",
    "1BY24C1121", "1BY24CS12", "1BY24CS1000", "1BY24CSABC", "1BY 24CS121",
    "1BY24CS121@", "1BY24Cß121",
])
def test_invalid_student_ids(value):
    assert not valid_usn(value)
    assert not valid_identity(value, "student")


def test_normalization_and_employee_compatibility():
    assert normalize_identity("  1by24cs001  ") == "1BY24CS001"
    assert valid_identity("emp_0042", "staff")
    assert valid_identity("emp_0042", None)
    assert valid_identity("1td25me000", "faculty")
    assert not valid_identity("emp_0042", "student")
    assert not valid_identity("2BY24CS121", "staff")


def test_synthetic_roster_ids_are_confined_to_synthetic_data():
    assert valid_identity("synthetic2", "student", synthetic=True)
    assert not valid_identity("synthetic2", "student", synthetic=False)
