# Auto Email Server Setup

## Structure

- Client PC
  - `auto-email.exe` or `python auto-email.py`
  - local Excel file
  - `email-config.json`
- Server PC
  - `mail-server.py`
  - `server-config.json`
  - `email-template.html`

## Client config

`email-config.json`

```json
{
  "api_url": "http://10.10.0.84:8080",
  "api_token": "same-token-as-server",
  "excel_sheet": "Sheet1",
  "requested_by": "user-id"
}
```

## Server config

`server-config.json`

```json
{
  "listen_host": "0.0.0.0",
  "listen_port": 8080,
  "api_token": "same-token-as-client",
  "sender_name": "Metabiomed",
  "sender_email": "account@company.com",
  "sender_password": "mail-password",
  "smtp_host": "gwsmtp.ktbizoffice.com",
  "smtp_port": 587,
  "smtp_security": "starttls",
  "smtp_username": "account@company.com"
}
```

## Run server

```powershell
cd C:\auto-mail
python .\mail-server.py
```

## Run client

```powershell
cd D:\python101\auto-email
python .\auto-email.py
```

## Notes

- Client sends Excel row data to the server.
- Server sends actual emails through SMTP.
- Send results are saved to `mail-send-log.jsonl` on the server.
- `credentials.json` is no longer used in this structure.
