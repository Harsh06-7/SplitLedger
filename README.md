# SplitLedger

A Django-based web application for managing shared expenses, tracking ledgers, and generating financial reports.

## Features

- **User Accounts (`accounts`):** User registration, authentication, and profile management.
- **Expense & Ledger Tracking (`ledger`):** Record transactions, split expenses among participants, and track balances.
- **Financial Reports (`reports`):** Generate summaries and insights on spending and settlements.
- **Responsive Interface (`templates`):** Clean, server-rendered HTML templates for managing ledgers and reports.

## Tech Stack

- **Backend:** Python, Django
- **Frontend:** HTML, CSS, Django Templates
- **Database:** SQLite (default Django setup — *update if using PostgreSQL/MySQL*)

## Project Structure

```text
SplitLedger/
├── accounts/         # User authentication and profile management
├── config/           # Project settings, URLs, and WSGI/ASGI configuration
├── ledger/           # Core logic for expense splitting and ledger entries
├── reports/          # Reporting and summary views
├── templates/        # HTML templates
├── manage.py         # Django management script
└── requirements.txt  # Python dependencies
```

## Getting Started

Follow these steps to run the project locally.

### 1. Clone the repository

```bash
git clone https://github.com/Harsh06-7/SplitLedger.git
cd SplitLedger
```

### 2. Create and activate a virtual environment

```bash
# On macOS/Linux
python3 -m venv venv
source venv/bin/activate

# On Windows
python -m venv venv
venv\Scripts\activate
```

### 3. Install dependencies

```bash
pip install -r requirements.txt
```

### 4. Configure environment variables *(if applicable)*

Create a `.env` file in the root directory and add any required configuration keys:

```env
SECRET_KEY=your-secret-key
DEBUG=True
```

### 5. Run database migrations

```bash
python manage.py migrate
```

### 6. Start the development server

```bash
python manage.py runserver
```

Visit `http://127.0.0` in your browser to view the application.

## Contributing

Contributions are welcome! Feel free to open an issue or submit a pull request.

## Website

The Website Access Link : https://harsh06.pythonanywhere.com/accounts/login/

## License

This project is open-source and available under the [MIT License](LICENSE).
