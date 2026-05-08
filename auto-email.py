import ctypes
import json
import sys
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from openpyxl import load_workbook


MB_OK = 0x00000000
MB_OKCANCEL = 0x00000001
MB_ICONERROR = 0x00000010
MB_ICONINFORMATION = 0x00000040
MB_ICONQUESTION = 0x00000020
IDOK = 1


def get_base_dir():
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent


BASE_DIR = get_base_dir()
CONFIG_FILE = BASE_DIR / "email-config.json"


def show_message(title, message, style=MB_OK | MB_ICONINFORMATION):
    return ctypes.windll.user32.MessageBoxW(0, message, title, style)


def load_config():
    with open(CONFIG_FILE, "r", encoding="utf-8") as file:
        return json.load(file)


def get_required_config(config, key):
    value = config.get(key)
    if value in (None, ""):
        raise KeyError(f"Missing config value: {key}")
    return value


def load_rows_from_excel(file_path, sheet_name=None):
    workbook = load_workbook(filename=file_path, data_only=True)
    worksheet = workbook[sheet_name] if sheet_name else workbook.active

    rows = list(worksheet.iter_rows(values_only=True))
    if not rows:
        return []

    headers = [
        str(cell).strip() if cell is not None else ""
        for cell in rows[0]
    ]
    data = []

    for row in rows[1:]:
        row_dict = {}
        has_value = False

        for index, header in enumerate(headers):
            if not header:
                continue

            value = row[index] if index < len(row) else ""
            if value not in (None, ""):
                has_value = True
            row_dict[header] = "" if value is None else str(value)

        if has_value:
            data.append(row_dict)

    return data


def send_payload(api_url, api_token, payload):
    request = Request(
        api_url.rstrip("/") + "/send-emails",
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "Accept": "application/json",
            "X-API-Token": api_token,
        },
        method="POST",
    )

    with urlopen(request, timeout=60) as response:
        return json.loads(response.read().decode("utf-8"))


def find_excel_files():
    return sorted(
        path for path in BASE_DIR.glob("*.xlsx")
        if path.is_file() and not path.name.startswith("~$")
    )


def resolve_excel_path():
    excel_files = find_excel_files()

    if not excel_files:
        raise FileNotFoundError(
            "No .xlsx file was found in the same folder as this program."
        )

    if len(excel_files) > 1:
        file_names = "\n".join(path.name for path in excel_files)
        raise ValueError(
            "More than one .xlsx file was found.\n\n"
            "Leave only one Excel file in this folder.\n\n"
            f"{file_names}"
        )

    return excel_files[0]


def main():
    if not CONFIG_FILE.exists():
        raise FileNotFoundError("Missing file: email-config.json")

    config = load_config()
    api_url = get_required_config(config, "api_url")
    api_token = get_required_config(config, "api_token")
    excel_sheet_name = config.get("excel_sheet")
    excel_path = resolve_excel_path()

    confirm = show_message(
        "Auto Email Client",
        (
            "Use this Excel file to send emails?\n\n"
            f"{excel_path.name}"
        ),
        MB_OKCANCEL | MB_ICONQUESTION,
    )
    if confirm != IDOK:
        return

    data = load_rows_from_excel(excel_path, excel_sheet_name)
    if not data:
        raise ValueError("No email data found in the Excel file.")

    payload = {
        "rows": data,
        "requested_by": config.get("requested_by", ""),
        "source_file": excel_path.name,
    }
    result = send_payload(api_url, api_token, payload)

    failed_count = result.get("failed_count", 0)
    message = (
        f"Excel file: {excel_path.name}\n"
        f"Sent: {result.get('sent_count', 0)}\n"
        f"Failed: {failed_count}"
    )
    if failed_count:
        message += "\n\nCheck the server log for failed rows."

    show_message("Auto Email Client", message)


if __name__ == "__main__":
    try:
        main()
    except HTTPError as error:
        detail = error.read().decode("utf-8", errors="replace")
        show_message(
            "Auto Email Client Error",
            f"HTTP {error.code}\n\n{detail}",
            MB_OK | MB_ICONERROR,
        )
    except URLError as error:
        show_message(
            "Auto Email Client Error",
            f"Server connection failed:\n\n{error}",
            MB_OK | MB_ICONERROR,
        )
    except Exception as error:
        show_message(
            "Auto Email Client Error",
            str(error),
            MB_OK | MB_ICONERROR,
        )
