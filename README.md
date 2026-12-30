# Ansible Zabbix lab

Personal infrastructure project for reproducible Zabbix installation and configuration with Ansible. Intended for dedicated test VMs, not a production deployment.

## Scope

| Playbook | Target | Status |
| --- | --- | --- |
| [Server](./_debian_13_install-configuration-zabbix-server.yml) | Debian 13 | Zabbix 7.4, PostgreSQL, Nginx, PHP-FPM, local Agent 2 |
| [Agent](./_rocky_linux9_install-configuration-zabbix-agent.yml) | Rocky Linux 9 | Agent or Agent 2, configurable server and host name |
| [Rocky Server](./_rocky_linux_96_install-configuration-zabbix-server.yml) | Rocky Linux 9 | Experimental; deliberately stops without modifying a host |

The topology is a Debian monitoring server and a separate Rocky host. The server communicates with the agent on TCP 10050 for passive checks; the agent connects to the server on TCP 10051 for active checks. Keep these ports on a trusted lab network and allow only the necessary source addresses. The frontend is bound to the server's loopback interface on TCP 8080 by default.

## Prerequisites

- An Ansible control node with Python 3.11+ and SSH access to the hosts.
- Clean Debian 13 and Rocky Linux 9 lab VMs with Python 3, sudo privileges and internet access to official package repositories.
- Ansible Core 2.18 or 2.19, plus the PostgreSQL collection (4.2.1 pinned in requirements.yml).
- Snapshot or backup before changing a VM. These playbooks are not a migration or upgrade procedure for an existing Zabbix database.

Install control-node dependencies:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install 'ansible-core>=2.18,<2.20'
ansible-galaxy collection install -r requirements.yml
cp inventory.example.yml inventory.yml
```

Replace the example addresses, SSH user and Zabbix server address in your local inventory. The addresses in the sample are reserved for documentation; replace them with the addresses of your test VMs.

Create the database secret in Ansible Vault:

```bash
ansible-vault create vault.yml
```

Set `vault_zabbix_db_password` to a unique random hex password of 32-128 characters (for example, generate one locally with `openssl rand -hex 24`). Do not commit the plaintext password or Vault password. Local inventory and Vault files are ignored by Git.

## Run

First verify which hosts will be targeted and check SSH:

```bash
ansible-inventory -i inventory.yml --graph
ansible zabbix_servers -i inventory.yml -m ping
ansible zabbix_agents -i inventory.yml -m ping
```

Install the server, then the agent. Add `--ask-become-pass` if sudo requires a password.

```bash
ansible-playbook -i inventory.yml _debian_13_install-configuration-zabbix-server.yml -e @vault.yml --ask-vault-pass
ansible-playbook -i inventory.yml _rocky_linux9_install-configuration-zabbix-agent.yml
```

Agent 2 is the example default. Set `zabbix_agent_variant: agent` for the classic agent on a fresh VM. Do not switch variants on an already configured host without stopping the previous service first. The playbook does not configure a firewall or TLS PSK; use it only in an isolated lab. For a hardened deployment, use separate service identities or a separate host for the server and its agent, restrict network access, and enable TLS.

Open the frontend via an SSH tunnel to your actual Debian VM, using your real SSH account:

```bash
ssh -N -L 8080:127.0.0.1:8080 ansible@YOUR_SERVER
```

Browse to `http://127.0.0.1:8080`, complete the frontend installer using database host `127.0.0.1`, database name/user `zabbix` and your Vault password. Change the initial frontend administrator password. In Zabbix, create the Rocky host with its exact configured host name and a suitable Linux agent template.

## Validation

Automated CI parses the example inventory, syntax-checks all playbooks without connecting to any managed host, and runs the actual configuration edits twice on disposable local fixture files:

```bash
ansible-inventory -i inventory.example.yml --list
for playbook in _*.yml; do
  ansible-playbook -i inventory.example.yml --syntax-check "$playbook"
done
python tests/test_config_idempotency.py
```

The playbooks avoid full OS upgrades and unconditional service restarts. Database creation is declarative, SQL is imported only if the schema is absent, configuration changes trigger handlers, and PostgreSQL authentication is not weakened. These are designed-for-idempotency choices, not a claim that convergence has already been tested on virtual machines.

Suggested integration test on disposable VMs:

1. Run each supported playbook twice; inspect the second run for unexpected changes.
2. On Debian, check `systemctl status postgresql zabbix-server zabbix-agent2 nginx php8.4-fpm`, then `journalctl -u zabbix-server --since today`.
3. On Rocky, check the selected agent service and its journal; verify the host and incoming data in Zabbix.
4. Save the outcome of both runs, including any unexpected changes, as lab evidence.

**Verification status:** syntax and inventory validation plus second-pass configuration convergence on temporary files are automated. Full VM installation, second-run convergence of the entire playbook and end-to-end monitoring are not yet verified.

## Roadmap: MongoDB monitoring

**Status: planned lab extension (not implemented or tested yet).** PostgreSQL remains the Zabbix Server database. MongoDB Community Edition will be a separate monitored workload, not a replacement for PostgreSQL.

```mermaid
flowchart LR
    M["MongoDB Community<br/>Rocky Linux lab"] <-->|"Read-only monitoring queries"| A["Zabbix Agent 2<br/>MongoDB plugin"]
    A -->|"Metrics and availability"| Z["Zabbix Server<br/>Debian 13"]
    Z -->|"Stores monitoring data"| P[("PostgreSQL")]
    Z -->|"Triggers and graphs"| D["Zabbix dashboard"]
```

Planned work:

- Add an optional MongoDB lab inventory group and Ansible role, with a persistent data volume and authentication.
- Configure the official Zabbix Agent 2 MongoDB plugin and a least-privilege monitoring account; keep credentials in Ansible Vault.
- Link the official MongoDB node template and verify availability, connections, operation rates and resource usage.
- Test a controlled service outage and recovery, then document the alert, diagnostic checks, and recovery in a lab incident report.
- Verify a second Ansible run on disposable VMs and record the results before declaring the integration complete.

Keep all database and monitoring endpoints on the trusted lab network. See the [official MongoDB integration for Zabbix](https://www.zabbix.com/integrations/mongodb) and [Zabbix 7.4 Agent 2 plugin documentation](https://www.zabbix.com/documentation/7.4/en/manual/appendix/config/zabbix_agent2_plugins/mongodb_plugin).

## Documentation

- [Official Zabbix 7.4 package installation](https://www.zabbix.com/documentation/7.4/en/manual/installation/install_from_packages)
- [Ansible PostgreSQL collection](https://docs.ansible.com/projects/ansible/latest/collections/community/postgresql/)
- [Ansible Vault](https://docs.ansible.com/projects/ansible/latest/vault_guide/index.html)
