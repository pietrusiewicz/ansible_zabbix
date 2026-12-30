"""Run selected real lineinfile tasks twice on temporary files, never system paths."""
from copy import deepcopy
from pathlib import Path
import subprocess
import tempfile
import yaml

ROOT = Path(__file__).resolve().parents[1]
DEBIAN = ROOT / "_debian_13_install-configuration-zabbix-server.yml"
ROCKY = ROOT / "_rocky_linux9_install-configuration-zabbix-agent.yml"


def edits(playbook):
    return [
        task for task in yaml.safe_load(playbook.read_text(encoding="utf-8"))[0]["tasks"]
        if "ansible.builtin.lineinfile" in task
    ]


def main():
    with tempfile.TemporaryDirectory(prefix="zabbix-fixtures-") as directory:
        root = Path(directory)
        server = root / "server.conf"
        nginx = root / "nginx.conf"
        agent = root / "agent.conf"
        server.write_text("# DBHost=localhost\nDBName=zabbix\nDBUser=zabbix\n# DBPassword=\n")
        nginx.write_text("server {\n#        listen          8080;\n}\n")
        agent.write_text("# Server=\nServer=127.0.0.1\n# ServerActive=\nServerActive=127.0.0.1\n# Hostname=\nHostname=Zabbix server\n")

        tasks = []
        for original in edits(DEBIAN) + edits(ROCKY):
            task = deepcopy(original)
            args = task["ansible.builtin.lineinfile"]
            args["path"] = str(nginx if "nginx" in args["path"] else
                               agent if "zabbix_agent_conf" in args["path"] else server)
            args.pop("owner", None)
            args.pop("group", None)
            task.pop("notify", None)
            tasks.append(task)

        assert len(tasks) == 4, "Expected database endpoint, password, frontend and agent edits"
        twice = deepcopy(tasks)
        for i, task in enumerate(twice):
            task["register"] = f"repeat_{i}"
        assertions = [f"not repeat_{i}.changed" for i in range(len(twice))]
        play = {
            "name": "Configuration regression test on disposable files",
            "hosts": "localhost",
            "connection": "local",
            "gather_facts": False,
            "become": False,
            "vars": {
                "vault_zabbix_db_password": "0123456789abcdef0123456789abcdef",
                "zabbix_http_port": 8080,
                "zabbix_server_address": "192.0.2.10",
                "zabbix_effective_hostname": "rocky-node",
            },
            "tasks": tasks + twice + [{
                "name": "Second configuration pass has zero changes",
                "ansible.builtin.assert": {"that": assertions},
            }],
        }
        check = root / "fixture.yml"
        check.write_text(yaml.safe_dump([play], sort_keys=False), encoding="utf-8")
        subprocess.run(["ansible-playbook", "-i", "localhost,", str(check)], check=True)
        for file, values in [
            (server, ["DBHost=127.0.0.1", "DBName=zabbix", "DBUser=zabbix",
                      "DBPassword=0123456789abcdef0123456789abcdef"]),
            (nginx, ["listen 127.0.0.1:8080;"]),
            (agent, ["Server=192.0.2.10", "ServerActive=192.0.2.10", "Hostname=rocky-node"]),
        ]:
            lines = [line.strip() for line in file.read_text().splitlines()]
            for value in values:
                assert lines.count(value) == 1, (file.name, value)
        print("OK: actual configuration tasks converge on the second pass (local fixtures only)")


if __name__ == "__main__":
    main()
