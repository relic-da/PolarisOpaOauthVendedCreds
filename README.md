# Polaris OPA OAuth Vended Credentials

A small local stack showing how Keycloak (OAuth/OIDC), Apache Polaris (Iceberg REST catalog), Open Policy Agent (authorization) and Rustfs (S3-compatible storage with STS) fit together to serve a table through vended credentials.

## Components

- **Keycloak** – default dev configuration (`start-dev`, in-memory DB) with a single root admin user `keycloak_admin`. No extra realm/client setup; everything uses the built-in `admin-cli` client.
- **Rustfs** – root user for admin operations, a `polaris_storage` IAM user, and the `myproject` bucket. The `polaris_storage` user's policy grants access only to that bucket plus `sts:AssumeRole`, which is what lets Polaris vend temporary credentials to clients. See [init_rustfs_iam.sh](/home/anand/VSCodeRepos/PolarisOpaOauthVendedCreds/composers/rustfs/init_rustfs_iam.sh) for the exact policy.
- **Polaris** – authenticates via Keycloak (OAuth) and calls Rustfs as the `polaris_storage` user. Because the `keycloak_admin` token has no user-specific claims, Polaris maps the `azp` claim (value `admin-cli`) to both the principal name (via the principal/name mapper, `polaris.oidc.principal-mapper.name-claim-path`) and the role (via the roles mapper, `quarkus.oidc.roles.role-claim-path`). 
- **OPA** – a single simple policy: allow everything if the criteria matches. It also prints some information, so you can test policies by changing the condition and see if it works.

`src/main.py` fetches a token, creates a catalog in Polaris, then uses PyIceberg to create a namespace and table, inserts rows and reads them back.

## How it works

```mermaid
flowchart LR
    Py["src/main.py (PyIceberg)"] -- OIDC password grant --> KC[Keycloak]
    Py -- "REST + token" --> Po[Polaris]
    Po -- "authorize (actor)" --> OPA[OPA]
    Po -- "STS AssumeRole" --> RS[Rustfs]
    Py -- "table read/write (vended creds)" --> RS
```

- **Keycloak** – issues the OAuth2 access token used for both Polaris management and catalog requests.
- **OPA** – decides whether a principal is allowed to act in Polaris (`opa/policies/polaris-authz.rego`).
- **Polaris** – external authentication via Keycloak, external authorization via OPA, creates the catalog/namespace/table and vends temporary S3 credentials from Rustfs.
- **Rustfs** – S3-compatible storage; `rustfs-iam-init` creates the `polaris_storage` IAM user, policy and STS AssumeRole permission, and `rustfs-init` creates the `myproject` bucket.

## Service Endpoints

| Service | Endpoint | Purpose |
| --- | --- | --- |
| Keycloak | `http://localhost:8500` | Admin console; token endpoint `/realms/master/protocol/openid-connect/token` |
| OPA | `http://localhost:8510` | Policy API; Polaris queries `/v1/data/polaris/authz` |
| Rustfs (S3 API) | `http://localhost:8530` | S3/STS API used by Polaris and vended-cred clients |
| Rustfs Console | `http://localhost:8531` | Web console |
| Polaris (Catalog API) | `http://localhost:8520/api/catalog` | Iceberg REST catalog |
| Polaris (Management API) | `http://localhost:8520/api/management/v1` | Catalog/principal administration |
| Polaris (Management health) | `http://localhost:8521/q/health/ready` | Readiness probe |

Within the compose network services also reach each other by container name (`keycloak.localhost`, `opa`, `rustfs`, `polaris`); ports are configurable in `.env`.

## Setup

1. Copy the env file and adjust if needed:
   ```bash
   cp .env.example .env
   ```
2. Start the stack (Podman + podman-compose):
   ```bash
   podman-compose -f composers/compose.yaml up -d
   ```
3. Install Python dependencies and run the demo:
   ```bash
   uv sync
   uv run python src/main.py
   ```

## Vended Credentials

The Keycloak root user (`keycloak_admin`) has **no rights in Rustfs** and does not pass any Rustfs credentials when talking to Polaris. It only gets authorization from OPA; because of that, Polaris allows it to interact with Rustfs on its behalf, using the `polaris_storage` identity and `sts:AssumeRole` to issue short-lived credentials. That is what "vended credentials" means: the client never holds storage keys — Polaris authenticates and authorizes the user, then hands back temporary S3 credentials scoped to the `myproject` bucket.

## Demo Setup Only — Not for Production

This setup is deliberately bare minimum and exists only to demo how these connections work together — how Keycloak, OPA, Polaris and Rustfs talk to each other end to end. It is **NOT AT ALL** a production-hardened configuration.
