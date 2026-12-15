import csv
import logging
import secrets
from io import StringIO
from typing import Optional

from fastapi import Depends, FastAPI, HTTPException, Query, Request, Security
from fastapi.responses import HTMLResponse, StreamingResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel, Field

from app.auth import hash_password, verify_password
from app.database import get_connection, init_db
from app.exchange import get_exchange_rate
from app.models import (
    CompteCourant,
    CompteEpargne,
    InsufficientFundsError,
    InvalidAmountError,
)


logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s %(message)s",
    handlers=[
        logging.FileHandler("data/app.log", encoding="utf-8"),
        logging.StreamHandler(),
    ],
)
logger = logging.getLogger("portefeuille")

app = FastAPI(title="Portefeuille electronique")
templates = Jinja2Templates(directory="templates")
bearer_auth = HTTPBearer(
    scheme_name="Jeton d'accès",
    description="Collez ici le jeton reçu après la connexion, sans écrire « Bearer ».",
    auto_error=False,
)


class RegisterInput(BaseModel):
    name: str = Field(min_length=2)
    identifier: str = Field(min_length=3)
    password: str = Field(min_length=6)


class LoginInput(BaseModel):
    identifier: str
    password: str


class AccountInput(BaseModel):
    account_type: str = Field(
        pattern="^(courant|epargne)$",
        title="Type de compte",
        description="Type du compte : « courant » ou « epargne ».",
    )
    currency: str = Field(
        default="EUR",
        min_length=3,
        max_length=3,
        title="Devise",
        description="Devise du compte, par exemple « EUR ».",
    )
    overdraft_limit: float = Field(
        default= 1200.0,
        ge= 1200.0,
        title="Limite de découvert",
        description="Montant maximal du découvert autorisé.",
    )
    interest_rate: float = Field(
        default=0.02,
        ge=0,
        title="Taux d'intérêt",
        description="Taux d'intérêt annuel, par exemple 0.02 pour 2 %.",
    )


class AmountInput(BaseModel):
    amount: float = Field(gt=0)


class TransferInput(BaseModel):
    destination_account_id: int
    amount: float = Field(gt=0)


@app.on_event("startup")
def startup() -> None:
    import os

    os.makedirs("data", exist_ok=True)
    init_db()


def get_current_client(
    credentials: Optional[HTTPAuthorizationCredentials] = Security(bearer_auth),
) -> int:
    if credentials is None:
        raise HTTPException(status_code=401, detail="Authentification requise.")
    token = credentials.credentials
    with get_connection() as connection:
        row = connection.execute(
            "SELECT client_id FROM sessions WHERE token = ?", (token,)
        ).fetchone()
    if row is None:
        raise HTTPException(status_code=401, detail="Jeton invalide.")
    return int(row["client_id"])


def get_owned_account(account_id: int, client_id: int) -> dict:
    with get_connection() as connection:
        account = connection.execute(
            "SELECT * FROM accounts WHERE id = ? AND client_id = ?",
            (account_id, client_id),
        ).fetchone()
    if account is None:
        raise HTTPException(status_code=404, detail="Compte introuvable.")
    return dict(account)


def get_account(account_id: int) -> dict:
    with get_connection() as connection:
        account = connection.execute(
            "SELECT * FROM accounts WHERE id = ?",
            (account_id,),
        ).fetchone()
    if account is None:
        raise HTTPException(status_code=404, detail="Compte destinataire introuvable.")
    return dict(account)


def update_balance(account_id: int, new_balance: float) -> None:
    with get_connection() as connection:
        connection.execute(
            "UPDATE accounts SET balance = ? WHERE id = ?", (new_balance, account_id)
        )


@app.post("/register", status_code=201)
def register(payload: RegisterInput):
    try:
        with get_connection() as connection:
            cursor = connection.execute(
                "INSERT INTO clients (identifier, password_hash, name) VALUES (?, ?, ?)",
                (payload.identifier, hash_password(payload.password), payload.name),
            )
            client_id = cursor.lastrowid
        logger.info("Inscription client id=%s", client_id)
        return {"id": client_id, "identifier": payload.identifier, "name": payload.name}
    except Exception as error:
        logger.error("Erreur inscription: %s", error)
        raise HTTPException(status_code=409, detail="Identifiant deja utilise.")


@app.post("/login")
def login(payload: LoginInput):
    with get_connection() as connection:
        client = connection.execute(
            "SELECT * FROM clients WHERE identifier = ?", (payload.identifier,)
        ).fetchone()
        if client is None or not verify_password(payload.password, client["password_hash"]):
            logger.warning("Connexion echouee pour %s", payload.identifier)
            raise HTTPException(status_code=401, detail="Identifiants invalides.")
        token = secrets.token_urlsafe(32)
        connection.execute(
            "INSERT INTO sessions (token, client_id) VALUES (?, ?)",
            (token, client["id"]),
        )
    logger.info("Connexion client id=%s", client["id"])
    return {"access_token": token, "token_type": "bearer"}


@app.post("/accounts", status_code=201)
def create_account(
    payload: AccountInput,
    client_id: int = Depends(get_current_client),
):
    currency = payload.currency.upper()
    with get_connection() as connection:
        cursor = connection.execute(
            """
            INSERT INTO accounts
            (client_id, account_type, currency, balance, overdraft_limit, interest_rate)
            VALUES (?, ?, ?, 0, ?, ?)
            """,
            (
                client_id,
                payload.account_type,
                currency,
                payload.overdraft_limit,
                payload.interest_rate,
            ),
        )
        account_id = cursor.lastrowid
    logger.info("Compte ouvert id=%s client=%s", account_id, client_id)
    return {"id": account_id, "account_type": payload.account_type, "currency": currency, "balance": 0}


@app.post("/accounts/{account_id}/deposit")
def deposit(
    account_id: int,
    payload: AmountInput,
    client_id: int = Depends(get_current_client),
):
    account = get_owned_account(account_id, client_id)
    if account["account_type"] == "courant":
        domain = CompteCourant(account_id, account["balance"], account["currency"], account["overdraft_limit"])
    else:
        domain = CompteEpargne(account_id, account["balance"], account["currency"], account["interest_rate"])
    domain.deposit(payload.amount)
    update_balance(account_id, float(domain.solde))
    with get_connection() as connection:
        connection.execute(
            "INSERT INTO transactions (destination_account_id, amount, currency, transaction_type) VALUES (?, ?, ?, 'depot')",
            (account_id, payload.amount, account["currency"]),
        )
    logger.info("Depot compte=%s montant=%s", account_id, payload.amount)
    return {"account_id": account_id, "balance": float(domain.solde)}


@app.post("/accounts/{account_id}/withdraw")
def withdraw(
    account_id: int,
    payload: AmountInput,
    client_id: int = Depends(get_current_client),
):
    account = get_owned_account(account_id, client_id)
    if account["account_type"] == "courant":
        domain = CompteCourant(account_id, account["balance"], account["currency"], account["overdraft_limit"])
    else:
        domain = CompteEpargne(account_id, account["balance"], account["currency"], account["interest_rate"])
    try:
        domain.withdraw(payload.amount)
    except (InsufficientFundsError, InvalidAmountError) as error:
        logger.warning("Retrait refuse compte=%s: %s", account_id, error)
        raise HTTPException(status_code=400, detail=str(error))
    update_balance(account_id, float(domain.solde))
    with get_connection() as connection:
        connection.execute(
            "INSERT INTO transactions (source_account_id, amount, currency, transaction_type) VALUES (?, ?, ?, 'retrait')",
            (account_id, payload.amount, account["currency"]),
        )
    logger.info("Retrait compte=%s montant=%s", account_id, payload.amount)
    return {"account_id": account_id, "balance": float(domain.solde)}


@app.post("/accounts/{source_id}/transfer")
def transfer(
    source_id: int,
    payload: TransferInput,
    client_id: int = Depends(get_current_client),
):
    source = get_owned_account(source_id, client_id)
    destination = get_account(payload.destination_account_id)

    try:
        source_account = (
            CompteCourant(source_id, source["balance"], source["currency"], source["overdraft_limit"])
            if source["account_type"] == "courant"
            else CompteEpargne(source_id, source["balance"], source["currency"], source["interest_rate"])
        )
        source_account.withdraw(payload.amount)
        rate = get_exchange_rate(source["currency"], destination["currency"])
        converted = payload.amount * rate
    except (InsufficientFundsError, InvalidAmountError) as error:
        logger.warning("Virement refuse source=%s: %s", source_id, error)
        raise HTTPException(status_code=400, detail=str(error))
    except RuntimeError as error:
        logger.error("Virement impossible source=%s: %s", source_id, error)
        raise HTTPException(status_code=503, detail=str(error))

    destination_account = (
        CompteCourant(destination["id"], destination["balance"], destination["currency"], destination["overdraft_limit"])
        if destination["account_type"] == "courant"
        else CompteEpargne(destination["id"], destination["balance"], destination["currency"], destination["interest_rate"])
    )
    destination_account.deposit(converted)
    update_balance(source_id, float(source_account.solde))
    update_balance(destination["id"], float(destination_account.solde))
    with get_connection() as connection:
        connection.execute(
            """
            INSERT INTO transactions
            (source_account_id, destination_account_id, amount, currency, exchange_rate, transaction_type)
            VALUES (?, ?, ?, ?, ?, 'virement')
            """,
            (source_id, destination["id"], payload.amount, source["currency"], rate),
        )
    logger.info("Virement %s -> %s montant=%s taux=%s", source_id, destination["id"], payload.amount, rate)
    return {
        "source_account_id": source_id,
        "destination_account_id": destination["id"],
        "amount": payload.amount,
        "converted_amount": round(converted, 2),
        "exchange_rate": rate,
    }


@app.get("/accounts/{account_id}/balance")
def balance(account_id: int, client_id: int = Depends(get_current_client)):
    account = get_owned_account(account_id, client_id)
    return {"account_id": account_id, "balance": account["balance"], "currency": account["currency"]}


def filtered_transactions(account_id: int, start: Optional[str], end: Optional[str]):
    query = """
        SELECT * FROM transactions
        WHERE (source_account_id = ? OR destination_account_id = ?)
    """
    parameters: list = [account_id, account_id]
    if start:
        query += " AND created_at >= ?"
        parameters.append(start)
    if end:
        query += " AND created_at <= ?"
        parameters.append(end)
    query += " ORDER BY created_at DESC, id DESC"
    with get_connection() as connection:
        return [dict(row) for row in connection.execute(query, parameters).fetchall()]


@app.get("/accounts/{account_id}/transactions")
def transactions(
    account_id: int,
    start: Optional[str] = Query(default=None),
    end: Optional[str] = Query(default=None),
    client_id: int = Depends(get_current_client),
):
    get_owned_account(account_id, client_id)
    return filtered_transactions(account_id, start, end)


@app.get("/accounts/{account_id}/transactions/export")
def export_transactions(
    account_id: int,
    start: Optional[str] = Query(default=None),
    end: Optional[str] = Query(default=None),
    client_id: int = Depends(get_current_client),
):
    get_owned_account(account_id, client_id)
    rows = filtered_transactions(account_id, start, end)
    output = StringIO()
    writer = csv.writer(output)
    writer.writerow(["id", "type", "montant", "devise", "source", "destination", "taux", "date"])
    for row in rows:
        writer.writerow([
            row["id"], row["transaction_type"], row["amount"], row["currency"],
            row["source_account_id"], row["destination_account_id"],
            row["exchange_rate"], row["created_at"],
        ])
    output.seek(0)
    return StreamingResponse(
        iter([output.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": f"attachment; filename=transactions_{account_id}.csv"},
    )


@app.get("/accounts/{account_id}/statement", response_class=HTMLResponse)
def statement(
    request: Request,
    account_id: int,
    start: Optional[str] = Query(default=None),
    end: Optional[str] = Query(default=None),
    client_id: int = Depends(get_current_client),
):
    account = get_owned_account(account_id, client_id)
    rows = filtered_transactions(account_id, start, end)
    return templates.TemplateResponse(
        "statement.html",
        {"request": request, "account": account, "transactions": rows, "start": start, "end": end},
    )
