from app.main import app


def test_register_and_login(client):
    registered = client.post(
        "/register",
        json={"name": "Grace", "identifier": "grace", "password": "password1"},
    )
    assert registered.status_code == 201
    login = client.post(
        "/login",
        json={"identifier": "grace", "password": "password1"},
    )
    assert login.status_code == 200
    assert "access_token" in login.json()


def test_wrong_password_is_refused(client):
    client.post(
        "/register",
        json={"name": "Linus", "identifier": "linus", "password": "password1"},
    )
    response = client.post(
        "/login",
        json={"identifier": "linus", "password": "wrong"},
    )
    assert response.status_code == 401


def test_deposit_and_withdraw(client, auth_headers):
    created = client.post(
        "/accounts",
        headers=auth_headers,
        json={"account_type": "courant", "currency": "EUR", "overdraft_limit": 100},
    )
    account_id = created.json()["id"]
    deposited = client.post(
        f"/accounts/{account_id}/deposit",
        headers=auth_headers,
        json={"amount": 250},
    )
    assert deposited.status_code == 200
    assert deposited.json()["balance"] == 250

    withdrawn = client.post(
        f"/accounts/{account_id}/withdraw",
        headers=auth_headers,
        json={"amount": 75},
    )
    assert withdrawn.status_code == 200
    assert withdrawn.json()["balance"] == 175


def test_unauthenticated_access_is_forbidden(client):
    response = client.post(
        "/accounts",
        json={"account_type": "courant", "currency": "EUR"},
    )
    assert response.status_code == 401


def test_transfer_between_accounts(client, auth_headers):
    source = client.post(
        "/accounts",
        headers=auth_headers,
        json={"account_type": "courant", "currency": "EUR"},
    ).json()["id"]
    destination = client.post(
        "/accounts",
        headers=auth_headers,
        json={"account_type": "epargne", "currency": "EUR"},
    ).json()["id"]
    client.post(
        f"/accounts/{source}/deposit",
        headers=auth_headers,
        json={"amount": 500},
    )
    result = client.post(
        f"/accounts/{source}/transfer",
        headers=auth_headers,
        json={"destination_account_id": destination, "amount": 125},
    )
    assert result.status_code == 200
    assert result.json()["converted_amount"] == 125


def test_transfer_to_account_owned_by_another_client(client, auth_headers):
    source = client.post(
        "/accounts",
        headers=auth_headers,
        json={"account_type": "courant", "currency": "EUR"},
    ).json()["id"]
    client.post(
        "/accounts/{source}/deposit".format(source=source),
        headers=auth_headers,
        json={"amount": 500},
    )

    client.post(
        "/register",
        json={"name": "Bob", "identifier": "bob", "password": "secret123"},
    )
    login = client.post(
        "/login",
        json={"identifier": "bob", "password": "secret123"},
    )
    destination_headers = {
        "Authorization": f"Bearer {login.json()['access_token']}"
    }
    destination = client.post(
        "/accounts",
        headers=destination_headers,
        json={"account_type": "courant", "currency": "EUR"},
    ).json()["id"]

    result = client.post(
        f"/accounts/{source}/transfer",
        headers=auth_headers,
        json={"destination_account_id": destination, "amount": 125},
    )

    assert result.status_code == 200
    assert result.json()["converted_amount"] == 125
    assert client.get(
        f"/accounts/{source}/balance", headers=auth_headers
    ).json()["balance"] == 375
    assert client.get(
        f"/accounts/{destination}/balance", headers=destination_headers
    ).json()["balance"] == 125


def test_filtered_statement_export(client, auth_headers):
    account = client.post(
        "/accounts",
        headers=auth_headers,
        json={"account_type": "courant", "currency": "EUR"},
    ).json()["id"]
    client.post(
        f"/accounts/{account}/deposit",
        headers=auth_headers,
        json={"amount": 40},
    )
    statement = client.get(
        f"/accounts/{account}/statement",
        headers=auth_headers,
    )
    assert statement.status_code == 200
    assert "Releve du compte" in statement.text

    exported = client.get(
        f"/accounts/{account}/transactions/export",
        headers=auth_headers,
    )
    assert exported.status_code == 200
    assert "text/csv" in exported.headers["content-type"]
    assert "id,type,montant" in exported.text
    assert "depot" in exported.text
