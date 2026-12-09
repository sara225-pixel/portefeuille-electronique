import pytest

from app.models import (
    CompteCourant,
    CompteEpargne,
    InsufficientFundsError,
)


def test_savings_interest():
    account = CompteEpargne(1, 1200, "EUR", 0.12)
    interest = account.apply_monthly_interest()
    assert interest == 12
    assert account.solde == 1212


def test_negative_deposit_is_refused():
    account = CompteCourant(1)
    with pytest.raises(ValueError):
        account.deposit(-10)


def test_overdraft_limit_is_respected():
    account = CompteCourant(1, 50, "EUR", 100)
    account.withdraw(120)
    assert account.solde == -70
    with pytest.raises(InsufficientFundsError):
        account.withdraw(31)
