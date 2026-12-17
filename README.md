# Opsdesk

Opsdesk is a local CRM assistant prototype built with Streamlit. It can browse sample CRM records, search company policies, prepare CRM and email proposals, and put those proposals in a human review queue.

> **Prototype only:** The default CRM data is sample data. Do not connect this app to a live CRM or add real customer records or email credentials. Approval, storage, authentication, and audit controls are not ready for production.

## Features

- Search and browse local CRM records.
- Create CRM update proposals and email drafts manually or with the optional Gemini assistant.
- Review, approve, or reject proposals in the Streamlit console.
- Search policy files with local keyword matching by default, or opt into Gemini embeddings and PostgreSQL with pgvector.
- Keep CRM changes, proposals, review history, and email drafts in local files. Approved email drafts go to a local outbox; the app does not send email.

## Requirements

- Python 3.10 or later.
- PostgreSQL with the pgvector extension for semantic policy search (optional; keyword search works without it).
- A Gemini API key for the assistant and for indexing/querying policies with pgvector.

## Install and run on Linux

From the repository directory:

```bash
sudo apt update
sudo apt install python3-full
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -e ".[app,agent]"
streamlit run app.py
```

This starts Opsdesk with local keyword policy search. Manual CRM browsing and drafting work without a Gemini key. To enable the assistant, set `GEMINI_API_KEY` and `GEMINI_MODEL` in `.env` (see [Configuration](#configuration)).

For a new terminal, activate the environment again:

```bash
cd ~/App/AI/opsdesk
source .venv/bin/activate
streamlit run app.py
```

## Enable PostgreSQL and pgvector policy search

The pgvector backend indexes paragraphs from policy files under `data/knowledge`. Gemini creates embeddings; PostgreSQL stores and ranks them. CRM/customer records are not embedded.

### 1. Install PostgreSQL and pgvector

On Ubuntu or Debian, install PostgreSQL and the pgvector package that matches its major version. For PostgreSQL 16, for example:

```bash
sudo apt update
sudo apt install postgresql postgresql-client postgresql-16-pgvector
psql --version
```

Package availability depends on your distribution and configured repositories. For other systems or if the package is unavailable, see the [pgvector installation instructions](https://github.com/pgvector/pgvector#installation) and [PostgreSQL Linux downloads](https://www.postgresql.org/download/linux/).

### 2. Create a local database and application user

```bash
sudo -u postgres psql
```

In the PostgreSQL prompt, create a user and database (replace the example password):

```sql
CREATE USER opsdesk WITH PASSWORD 'choose-a-local-password';
CREATE DATABASE opsdesk OWNER opsdesk;
\q
```

Enable pgvector once as the PostgreSQL administrator:

```bash
sudo -u postgres psql -d opsdesk -c "CREATE EXTENSION IF NOT EXISTS vector;"
```

### 3. Install the search dependencies and configure `.env`

```bash
source .venv/bin/activate
python -m pip install -e ".[app,agent,search]"
```

Create a `.env` file in the repository root (or add these values to the existing one):

```dotenv
GEMINI_API_KEY=your-gemini-api-key
GEMINI_MODEL=your-supported-gemini-model
DATABASE_URL=postgresql://opsdesk:choose-a-local-password@localhost:5432/opsdesk
OPSDESK_KNOWLEDGE_BACKEND=pgvector
```

Replace the placeholders with your own values. Keep `.env` private and out of source control. The local environment loader preserves values already set in the shell.

### 4. Apply the schema and index policies

```bash
python scripts/index_knowledge.py --apply-schema
```

The script applies `migrations/001_policy_vectors.sql` and synchronizes policy paragraphs from `data/knowledge`. The `vector` extension must already be enabled as above. If you later edit policy files, rerun the indexer without `--apply-schema`:

```bash
python scripts/index_knowledge.py
```

Start or restart the app to use semantic policy search:

```bash
streamlit run app.py
```

## Using the app

1. Open **Customers** and select a customer.
2. Use **Propose CRM update** or **Draft an email** to prepare a proposal. This step does not modify the CRM or send email.
3. Open **Drafts & approvals**, enter a reviewer name, and inspect the proposed action and policy references.
4. Approve or reject the proposal.

An approved CRM proposal updates the configured local CRM JSON file. A rejected proposal makes no CRM change. An approved email proposal is recorded in the local outbox only; no email provider is connected.

## Configuration

Create `.env` in the repository root as needed. Supported settings include:

| Setting | Purpose | Default |
| --- | --- | --- |
| `GEMINI_API_KEY` | Gemini access for the assistant and embeddings | Unset |
| `GEMINI_MODEL` | Model used by the assistant | Unset |
| `DATABASE_URL` | PostgreSQL connection used by pgvector search | Unset |
| `DATABASE_URL_UNPOOLED` | Optional connection for applying schema changes | Falls back to `DATABASE_URL` |
| `OPSDESK_KNOWLEDGE_BACKEND` | `keyword` or `pgvector` | `keyword` |
| `OPSDESK_CRM_PATH` | Local CRM JSON file | `data/crm.json` |
| `OPSDESK_KNOWLEDGE_PATH` | Policy directory | `data/knowledge` |
| `OPSDESK_STATE_DIR` | Local proposal, audit, and outbox directory | `data/runtime` |
| `OPSDESK_REVIEWER` | Optional prefilled reviewer name | Unset |

The `.env` loader reads simple `KEY=value` lines and does not override existing shell environment values.

## Local data files

- `data/crm.json`: CRM records, including approved updates.
- `data/runtime/proposals.json`: proposal queue and review status.
- `data/runtime/audit.jsonl`: approval and rejection history.
- `data/runtime/outbox.jsonl`: approved email proposals; no messages are sent.
- PostgreSQL table `opsdesk_policy_chunks`: indexed policy paragraphs and embeddings when pgvector is enabled.

These local files and the PostgreSQL policy index do not provide transactional multi-user guarantees. Back up local data before making changes. `data/crm_injected.json` is an adversarial test fixture and must not be used as the default CRM.

## Development checks

Run the focused test suite from the repository root with the development extra installed:

```bash
python -m pip install -e ".[dev]"
python -m pytest
```

Passing local checks or running the app does not mean Opsdesk is production-ready. See [AGENTS.md](AGENTS.md) for the current readiness tracker and launch blockers.
