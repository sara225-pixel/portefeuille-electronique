from decimal import Decimal


class InsufficientFundsError(ValueError):
    pass


class InvalidAmountError(ValueError):
    pass


class Client:
    def __init__(self, client_id: int, name: str, identifier: str):
        self.id = client_id
        self.name = name
        self.identifier = identifier
        self.accounts: list["Compte"] = []

    def add_account(self, account: "Compte") -> None:
        self.accounts.append(account)


class Compte:
    def __init__(self, account_id: int, balance: float = 0, currency: str = "EUR"):
        self.id = account_id
        self.currency = currency
        self._balance = Decimal(str(balance))

    @property
    def solde(self) -> Decimal:
        return self._balance

    def deposit(self, amount: float) -> None:
        value = Decimal(str(amount))
        if value <= 0:
            raise InvalidAmountError("Le montant doit etre positif.")
        self._balance += value

    def withdraw(self, amount: float) -> None:
        value = Decimal(str(amount))
        if value <= 0:
            raise InvalidAmountError("Le montant doit etre positif.")
        if value > self._balance:
            raise InsufficientFundsError("Solde insuffisant.")
        self._balance -= value


class CompteCourant(Compte):
    def __init__(self, account_id: int, balance: float = 0, currency: str = "EUR", overdraft_limit: float = 0):
        super().__init__(account_id, balance, currency)
        self.overdraft_limit = Decimal(str(overdraft_limit))

    def withdraw(self, amount: float) -> None:
        value = Decimal(str(amount))
        if value <= 0:
            raise InvalidAmountError("Le montant doit etre positif.")
        if value > self._balance + self.overdraft_limit:
            raise InsufficientFundsError("Decouvert depasse.")
        self._balance -= value


class CompteEpargne(Compte):
    def __init__(self, account_id: int, balance: float = 0, currency: str = "EUR", interest_rate: float = 0.02):
        super().__init__(account_id, balance, currency)
        self.interest_rate = Decimal(str(interest_rate))

    def apply_monthly_interest(self) -> Decimal:
        interest = self._balance * self.interest_rate / Decimal("12")
        self._balance += interest
        return interest
